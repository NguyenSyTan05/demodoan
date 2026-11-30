"""
router.py (modules/live_translate)
====================================
Live Audio Translation (WebSocket) THEO PHIÊN HỌC.

  /api/v1/ws/live-translate?session=<id>&role=lecturer|viewer&lang=auto|vi|en
                           &fmt=webm|pcm16|pcm32&progressive=0|1

- role=lecturer: gửi âm thanh. Luồng PCM được cắt thành câu nói theo khoảng lặng
  (segmenter.py), nhận dạng bằng SpeechEngine, dịch bằng NLLB-200, rồi phát cho MỌI người
  trong phòng `session` (rooms.py).
- role=viewer (mặc định khi có `session`): chỉ nhận phụ đề, mọi dữ liệu gửi lên bị bỏ qua.
- Không có `session`: phòng mặc định dùng chung, và kết nối được coi là giảng viên
  (tương thích /room và /student cũ).
- fmt=webm (mặc định): gói WebM/Opus từ MediaRecorder như bản cũ; pcm16/pcm32: PCM 16 kHz thô
  (AudioWorklet) — độ trễ thấp hơn, nên dùng cho giảng viên.
- progressive=1: nhận "final" (lời gốc) ngay, "translation" sau; mặc định gửi MỘT tin gộp
  {original_text, translated_text, source_lang, ...} như bản cũ.

Điều khiển từ giảng viên (khung text JSON): {"action":"set_language","language":"vi|en|auto"},
{"action":"end"}, {"action":"ping"}.

Chưa xác thực: ai biết session_id đều vào được (xem README).
"""

from __future__ import annotations

import asyncio
import json
import itertools
import logging
import os
import re
import time
import wave
from pathlib import Path
from typing import Any

import numpy
from fastapi import APIRouter, Depends, HTTPException, Query, Request, WebSocket, WebSocketDisconnect

from core.ai import ai_service
from core.auth import ANY_MEMBER, LECTURER_ONLY, authenticate_ws, require_room_access, require_user, ws_accept_protocol
from core.session_scope import normalize_session, session_param
from pydantic import BaseModel, Field
from modules.live_translate.audio_utils import (
    TARGET_SAMPLE_RATE,
    decode_pcm16,
    decode_pcm32,
    preprocess_audio_for_stt,
    xuly_am_thanh,
)
from modules.live_translate.rooms import HISTORY_LIMIT, RoomRegistry
from modules.live_translate.segmenter import UtteranceSegmenter
from modules.live_translate.speech_engine import SpeechEngine
from modules.live_translate.text_filters import (
    apply_vi_tone_correction,
    decide_language,
    finalize_text,
    is_decoder_loop,
    is_hallucination,
    should_drop_filler,
    remove_repeated_phrases,
)

logger = logging.getLogger("classbridge.live_translate")

router = APIRouter()

MAX_FRAME_BYTES = 8 * 1024 * 1024
MAX_QUEUE = 8  # số câu chờ nhận dạng; đầy thì bỏ câu cũ nhất để không trễ dần
LANGS = {"auto", "vi", "en"}
_recording_slots = asyncio.Semaphore(2)


@router.post("/api/v1/transcribe", dependencies=[Depends(require_user)])
async def transcribe_recording(request: Request):
    """Transcribe a short recording for a private notes draft."""
    # Giữ chỗ trước khi đọc body: nếu không, nhiều request song song cùng nằm trong RAM khi xếp hàng chờ 2 slot.
    async with _recording_slots:
        audio_bytes = bytearray()
        async for chunk in request.stream():
            if len(audio_bytes) + len(chunk) > MAX_FRAME_BYTES:
                raise HTTPException(413, "Recording is too large")
            audio_bytes.extend(chunk)
        try:
            audio = await asyncio.to_thread(xuly_am_thanh, bytes(audio_bytes))
        except ValueError as exc:
            raise HTTPException(422, "Recording is invalid or exceeds 15 seconds") from exc
        if not audio.size:
            raise HTTPException(422, "Recording is empty")
        engine: SpeechEngine = request.app.state.speech_engine
        result = await asyncio.to_thread(engine.transcribe, audio)
    return {"text": result.text if result else ""}

# Ghi âm giọng giảng viên để đối chiếu/đo WER: MẶC ĐỊNH TẮT (quyền riêng tư + dung lượng đĩa).
# Bật bằng STT_SAVE_AUDIO=1. Mỗi câu một file WAV tên duy nhất, và một file PCM16 thô nối đuôi cho cả buổi
# (ghi nối đuôi nên chi phí tuyến tính; mở bằng Audacity: Import > Raw, signed 16-bit, 16000 Hz, mono).
_seg_counter = itertools.count(1)  # time_ns trên Windows có độ phân giải thô -> có thể trùng tên
_RECORDINGS_DIR = Path(__file__).resolve().parents[2] / "transcripts" / "recordings"


def _filler_min_rms() -> float:
    """Ngưỡng RMS (0..1) dưới đó một cụm xã giao bị coi là ảo giác. Chỉnh bằng STT_FILLER_MIN_RMS."""
    try:
        return max(0.0, float(os.getenv("STT_FILLER_MIN_RMS", "0.02")))
    except ValueError:
        return 0.02


def _save_audio_enabled() -> bool:
    return os.getenv("STT_SAVE_AUDIO") == "1"


def _safe_session_name(session: str | None) -> str:
    return re.sub(r"[^a-zA-Z0-9_\-]", "_", session or "default")[:80] or "default"


def _save_utterance_wav(session: str, audio: numpy.ndarray) -> str | None:
    """Lưu WAV 16 kHz mono của một câu nói (tên theo thời gian, không bao giờ ghi đè câu khác)
    và nối thêm PCM thô vào file cả buổi. Không bao giờ ném lỗi."""
    try:
        safe = _safe_session_name(session)
        sess_dir = _RECORDINGS_DIR / safe
        sess_dir.mkdir(parents=True, exist_ok=True)
        seg_path = sess_dir / f"seg_{int(time.time())}_{next(_seg_counter):06d}.wav"
        norm = preprocess_audio_for_stt(audio)
        pcm16 = numpy.clip(norm * 32767.0, -32768, 32767).astype(numpy.int16).tobytes()
        with wave.open(str(seg_path), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(TARGET_SAMPLE_RATE)
            wf.writeframes(pcm16)
        with open(_RECORDINGS_DIR / f"{safe}_full_lecture.pcm16", "ab") as full:
            full.write(pcm16)
        return str(seg_path)
    except Exception:
        logger.debug("Không lưu được WAV cho phiên '%s'", session, exc_info=True)
        return None


def decode_frame(data: bytes, fmt: str) -> numpy.ndarray:
    """Giải mã một gói nhị phân thành PCM float32 16 kHz mono."""
    if not data or len(data) > MAX_FRAME_BYTES:
        return numpy.empty(0, dtype=numpy.float32)
    if fmt == "pcm16":
        return decode_pcm16(data)
    if fmt == "pcm32":
        return decode_pcm32(data)
    return xuly_am_thanh(data)  # webm/opus (bản cũ)


def _persist_transcript(
    app_state: Any, room: Any, segment_id: int, text: str, source: str, target: str, translated: str,
    *, audio_seconds: float, wall_end: float, processing_ms: int,
) -> None:
    """Xếp hàng ghi phụ đề (+ bản dịch) vào DB qua Flask — nền, không chặn, không bao giờ làm hỏng phụ đề.
    chunk_index = segment_id (Room.seq, tiếp tục sau số đã lưu nhờ hydrate_room); thời gian tính theo giây
    kể từ lúc bắt đầu phiên (hoặc câu đầu tiên của phòng nếu Flask không có giờ bắt đầu)."""
    sync = getattr(app_state, "flask_sync", None)
    if sync is None or not sync.enabled:
        return
    try:
        start_wall = wall_end - audio_seconds
        if room.t0 is None:
            room.t0 = start_wall
        start = max(0.0, start_wall - room.t0)
        sync.save_transcript(room.session, {
            "chunk_index": segment_id, "original_text": text, "source_lang": source, "target_lang": target,
            "translated_text": translated or None, "start_seconds": round(start, 3),
            "end_seconds": round(start + audio_seconds, 3), "processing_time_ms": processing_ms,
        })
    except Exception:
        logger.exception("Không xếp hàng được phụ đề để lưu DB")


async def _process_utterance(
    app_state: Any, scope: str, audio: numpy.ndarray, language: str, translations: set[asyncio.Task]
) -> None:
    engine: SpeechEngine = app_state.speech_engine
    rooms: RoomRegistry = app_state.live_rooms
    started = time.perf_counter()
    wall_end = time.time()  # lúc câu nói kết thúc (xấp xỉ: ngay khi nhận dạng bắt đầu)

    wav_path = await asyncio.to_thread(_save_utterance_wav, scope, audio) if _save_audio_enabled() else None

    forced_lang = None if language == "auto" else language
    result = await asyncio.to_thread(engine.transcribe, audio, forced_lang)
    if result is None:
        return
    if is_decoder_loop(result.text):
        return
    text = finalize_text(result.text)
    if not text or is_hallucination(
        text,
        no_speech_prob=result.no_speech_prob,
        avg_logprob=result.avg_logprob,
        forced_lang=forced_lang,
        detected_lang=result.language,
    ):
        return
    # "thank you"/"cảm ơn" nhảy liên tục trên nền ồn: chặn khi âm thanh quá nhỏ hoặc vừa lặp lại gần đây.
    room_recent = rooms.room(scope).history
    if should_drop_filler(
        text,
        rms=float(numpy.sqrt(numpy.mean(numpy.square(audio)))) if getattr(audio, "size", 0) else 0.0,
        recent_texts=[item.get("original_text", "") for item in list(room_recent)[-4:]],
        min_rms=_filler_min_rms(),
    ):
        logger.info("Bỏ cụm xã giao nghi ảo giác trên nền ồn: %r", text)
        return

    # Sửa dấu thanh tiếng Việt (underthesea nếu đã cài; chạy ngoài event loop)
    lang_hint = forced_lang or result.language
    if lang_hint == "vi" or (lang_hint is None and result.language_prob < 0.7):
        text = await asyncio.to_thread(apply_vi_tone_correction, text)

    source = decide_language(text, result.language, result.language_prob)
    target = "vi" if source == "en" else "en"
    room = rooms.room(scope)
    sync = getattr(app_state, "flask_sync", None)
    if sync is not None and sync.enabled and not room.hydrated:
        await sync.hydrate_room(room, HISTORY_LIMIT)  # lúc vào phòng Flask lỗi -> thử lại trước khi đánh số câu
    # Chưa nạp được số câu đã lưu (Flask lỗi) -> vẫn phát phụ đề realtime nhưng KHÔNG ghi DB câu này,
    # vì chunk_index đánh lại từ 1 sẽ đụng phụ đề đã lưu.
    persist = sync is not None and sync.enabled and room.hydrated
    segment_id = room.next_segment_id()
    stamp = time.strftime("%H:%M:%S")
    stt_seconds = round(time.perf_counter() - started, 3)

    # 1) Lời gốc hiện ngay cho người xem 'progressive'
    await rooms.publish_final(
        scope,
        {
            "type": "final", "segment_id": segment_id, "original_text": text,
            "source_lang": source, "target_lang": target, "timestamp": stamp,
        },
    )

    # 2) Dịch chạy nền để không chặn câu kế tiếp
    async def translate() -> None:
        try:
            translated = await asyncio.to_thread(ai_service.transcript_text, text, source, target)
        except Exception:
            logger.exception("Dịch thất bại")
            translated = ""
        translated = remove_repeated_phrases(translated)
        if persist:
            _persist_transcript(
                app_state, room, segment_id, text, source, target, translated,
                audio_seconds=len(audio) / 16_000, wall_end=wall_end,
                processing_ms=int((time.perf_counter() - started) * 1000),
            )
        await rooms.publish_translation(
            scope,
            {"type": "translation", "segment_id": segment_id,
             "translated_text": translated, "target_lang": target},
            {"type": "result", "segment_id": segment_id, "original_text": text,
             "translated_text": translated, "source_lang": source, "target_lang": target,
             "stt_sec": stt_seconds, "duration_sec": round(time.perf_counter() - started, 3),
             "audio_file": wav_path, "timestamp": stamp},
        )

    task = asyncio.create_task(translate())
    translations.add(task)
    task.add_done_callback(translations.discard)


class ManualCaption(BaseModel):
    text: str = Field(min_length=1, max_length=1000)


@router.post("/api/v1/live-captions", dependencies=[Depends(require_room_access(LECTURER_ONLY))])
async def publish_manual_caption(payload: ManualCaption, request: Request, scope: str = Depends(session_param)):
    text = payload.text.strip()
    if not text:
        raise HTTPException(422, "Caption text is required")
    started = time.perf_counter()
    try:
        source = await asyncio.to_thread(ai_service.detect_language, text)
        target = "vi" if source == "en" else "en"
        translated = await asyncio.to_thread(ai_service.transcript_text, text, source, target)
    except Exception as exc:
        logger.exception("Could not translate a manual caption")
        raise HTTPException(503, "Translation is unavailable") from exc
    state = request.app.state
    rooms: RoomRegistry = state.live_rooms
    room = rooms.room(scope)
    sync = getattr(state, "flask_sync", None)
    if sync and sync.enabled and not room.hydrated:
        await sync.hydrate_room(room, HISTORY_LIMIT)
    segment_id = room.next_segment_id()
    timestamp = time.strftime("%H:%M:%S")
    result = {"segment_id": segment_id, "original_text": text, "translated_text": translated,
              "source_lang": source, "target_lang": target, "timestamp": timestamp}
    await rooms.publish_final(scope, {"type": "final", **result})
    await rooms.publish_translation(scope, {"type": "translation", **result}, {"type": "result", **result})
    if room.hydrated:
        _persist_transcript(state, room, segment_id, text, source, target, translated,
                            audio_seconds=0, wall_end=time.time(), processing_ms=int((time.perf_counter() - started) * 1000))
    return result


@router.websocket("/api/v1/ws/live-translate")
async def live_translate(
    websocket: WebSocket,
    session: str | None = Query(None),
    role: str | None = Query(None),
    lang: str = Query("auto"),
    fmt: str = Query("webm"),
    progressive: bool = Query(False),
) -> None:
    scope = normalize_session(session)
    if scope is None or fmt not in {"webm", "pcm16", "pcm32"}:
        await websocket.close(code=1008)  # tham số sai định dạng
        return

    # Vai trò giảng viên chỉ được cấp khi token + quyền phòng (Flask) xác nhận; `?role=` chỉ là yêu cầu.
    access = await authenticate_ws(websocket, scope, ANY_MEMBER)
    if access is None:
        await websocket.close(code=1008)
        return
    wants_lecturer = role == "lecturer" or (role is None and not session)
    if access == "off":  # AI_AUTH_MODE=off: giữ hành vi cũ khi chạy local
        is_lecturer = wants_lecturer
    elif wants_lecturer and access != "lecturer":
        await websocket.close(code=1008)  # sinh viên/admin không được đẩy âm thanh
        return
    else:
        is_lecturer = wants_lecturer
    language = lang if lang in LANGS else "auto"
    rooms: RoomRegistry = websocket.app.state.live_rooms
    app_state = websocket.app.state

    await websocket.accept(subprotocol=ws_accept_protocol(websocket))
    room = rooms.join(scope, websocket, progressive)
    sync = getattr(app_state, "flask_sync", None)
    if sync is not None and sync.enabled:
        try:  # nạp seq + lịch sử đã lưu (sau khi khởi động lại); lỗi Flask không cản kết nối
            await sync.hydrate_room(room, HISTORY_LIMIT)
        except Exception:
            logger.exception("Nạp lại phòng '%s' thất bại", scope)
    logger.info("🟢 WS %s vào phòng '%s' (%s)", "giảng viên" if is_lecturer else "người xem", scope or "mặc định", websocket.client)
    if progressive and room.history:
        await websocket.send_json({"type": "history", "items": list(room.history)})

    segmenter = UtteranceSegmenter()
    queue: asyncio.Queue = asyncio.Queue(maxsize=MAX_QUEUE)
    translations: set[asyncio.Task] = set()

    async def worker() -> None:
        while True:
            audio = await queue.get()
            if audio is None:
                return
            try:
                await _process_utterance(app_state, scope, audio, language, translations)
            except Exception:
                logger.exception("Lỗi xử lý câu nói, duy trì kết nối")

    def enqueue(audio: numpy.ndarray) -> None:
        if queue.full():
            try:
                queue.get_nowait()  # bỏ câu cũ nhất
            except asyncio.QueueEmpty:
                pass
        queue.put_nowait(audio)

    worker_task = asyncio.create_task(worker()) if is_lecturer else None

    try:
        while True:
            message = await websocket.receive()
            if message.get("type") == "websocket.disconnect":
                break

            if message.get("text") is not None:
                try:
                    data = json.loads(message["text"])
                except ValueError:
                    continue
                action = data.get("action") or data.get("type")
                if action == "ping":
                    await websocket.send_json({"type": "pong"})
                elif action == "set_language" and is_lecturer:
                    new_lang = str(data.get("language", "auto")).lower()
                    language = new_lang if new_lang in LANGS else "auto"
                    await websocket.send_json({"type": "language_changed", "language": language})
                elif action == "end" and is_lecturer:
                    tail = segmenter.flush()
                    if tail is not None:
                        enqueue(tail)
                continue

            raw = message.get("bytes")
            if raw and is_lecturer:  # người xem không được phép đẩy âm thanh
                try:
                    pcm = await asyncio.to_thread(decode_frame, raw, fmt)
                except ValueError as exc:
                    logger.warning("Đã bỏ qua gói audio lỗi: %s", exc)
                    continue
                for utterance in segmenter.feed(pcm):
                    enqueue(utterance)
    except WebSocketDisconnect:
        pass
    finally:
        rooms.leave(scope, websocket)
        if worker_task is not None:
            tail = segmenter.flush()
            if tail is not None:
                enqueue(tail)
            enqueue(None)  # type: ignore[arg-type]
            try:
                await asyncio.wait_for(worker_task, timeout=30)
                if translations:
                    await asyncio.wait(translations, timeout=30)
            except (asyncio.TimeoutError, Exception):
                worker_task.cancel()
        logger.info("🔴 WS đã rời phòng '%s' (%s)", scope or "mặc định", websocket.client)
