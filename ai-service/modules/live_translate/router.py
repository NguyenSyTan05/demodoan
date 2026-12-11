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

lang=vi|en: giữ đúng ngôn ngữ đầu vào đã chọn và dịch sang ngôn ngữ còn lại. lang=auto: tự nhận VI/EN.

Điều khiển từ giảng viên (khung text JSON): {"action":"set_language","language":"vi|en|auto"},
{"action":"end"}, {"action":"ping"}.

Câu tiếng Việt được chuẩn hoá từ địa phương (dialect.py) TRƯỚC khi dịch; phụ đề gốc giữ nguyên lời nói.

Kết nối được xác thực bằng JWT và quyền tham gia phiên học qua Flask.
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
from modules.live_translate.tools.ai_service import TranslationUnavailable
from core import flask_sync as flask_sync_module
from core.flask_sync import is_uuid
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
from modules.live_translate.segmenter import UtteranceSegmenter, iter_utterances
from modules.live_translate.dialect import normalize_dialect
from modules.live_translate.speech_engine import SpeechEngine
from modules.live_translate.text_filters import (
    decide_language,
    forced_language_mismatch,
    remove_repeated_phrases,
    verify_and_clean_stt,
)

logger = logging.getLogger("classbridge.live_translate")

router = APIRouter()

MAX_FRAME_BYTES = 8 * 1024 * 1024
MAX_QUEUE = 20  # số mệnh đề chờ nhận dạng; đủ rộng cho các câu ngắn liên tiếp
MAX_PENDING_TRANSLATIONS = 20
PERSIST_RETRY_MIN_S = 1.0  # khoảng chờ tối thiểu giữa hai lần tự thử ghi bù
PERSIST_RETRY_MAX_S = 1800.0  # tự thử ghi bù tối đa 30 phút sau câu đầu tiên bị treo
OVERLOAD_NOTICE_SECONDS = 10.0  # báo giảng viên tối đa 1 lần / 10 s khi phải bỏ câu vì quá tải
LANGS = {"auto", "vi", "en"}
_recording_slots = asyncio.Semaphore(2)


def _enqueue_utterance(
    queue: asyncio.Queue,
    rooms: RoomRegistry,
    audio: numpy.ndarray,
    language: str,
    ended_at: float | None = None,
) -> bool:
    """Keep a WS audio queue bounded and make overload loss observable.
    `ended_at` (epoch giây): lúc câu nói kết thúc, đi kèm câu qua hàng đợi để mốc thời gian lưu DB không bị trễ
    theo độ dài hàng đợi.
    Hàng đợi đầy: GỘP hai câu liền kề cùng ngôn ngữ (tổng <= MERGE_MAX_S) để giữ lời giảng; không gộp được mới bỏ
    câu cũ nhất. Trả True chỉ khi thật sự phải bỏ một câu."""
    item = (audio, language, time.time() if ended_at is None else ended_at)
    dropped = False
    if queue.full():
        items: list[Any] = []
        while True:  # rút hết rồi xếp lại: đồng bộ, không await nên không xen với worker
            try:
                items.append(queue.get_nowait())
            except asyncio.QueueEmpty:
                break
        items.append(item)
        if not _merge_adjacent_utterances(items):
            items.pop(0)
            dropped = True
            rooms.record_audio_queue_drop()
        for queued in items:
            queue.put_nowait(queued)
        return dropped
    queue.put_nowait(item)
    return dropped


MERGE_MAX_S = 12.0  # câu gộp vẫn nằm gọn trong một cửa sổ 30 s của Whisper, NLLB vẫn dịch tốt
_MERGE_GAP = numpy.zeros(int(0.2 * TARGET_SAMPLE_RATE), dtype=numpy.float32)  # giữ ranh giới từ giữa hai câu


def _merge_adjacent_utterances(items: list[Any]) -> bool:
    """Gộp cặp câu liền kề đầu tiên cùng ngôn ngữ và đủ ngắn (cũ nhất trước: các câu đó chờ lâu nhất).
    Phần tử None (tín hiệu dừng worker) không bao giờ bị gộp."""
    max_samples = int(MERGE_MAX_S * TARGET_SAMPLE_RATE)
    for i in range(len(items) - 1):
        a, b = items[i], items[i + 1]
        if a is None or b is None or a[1] != b[1]:
            continue
        if a[0].size + _MERGE_GAP.size + b[0].size > max_samples:
            continue
        items[i : i + 2] = [(numpy.concatenate([a[0], _MERGE_GAP, b[0]]), a[1], b[2])]
        return True
    return False


def _utterance_ended_at(segmenter: UtteranceSegmenter, span: tuple[int, int] | None, received_at: float) -> float:
    """Giờ (epoch) lúc câu kết thúc: lúc nhận gói trừ phần âm thanh đã nhận SAU cuối câu.
    Một gói lớn có thể chứa nhiều câu; câu trước kết thúc sớm hơn câu sau."""
    if span is None:
        return received_at
    after = max(0, segmenter.stream_samples - span[1])
    return received_at - after / TARGET_SAMPLE_RATE


def _clean_verified_stt_text(
    result: Any,
    audio: numpy.ndarray,
    *,
    forced_lang: str | None = None,
    recent_texts: list[str] | tuple[str, ...] = (),
) -> str:
    """Chuẩn hoá và chặn toàn bộ ảo giác dùng chung cho Mic Sinh Viên và Mic Giảng Viên."""
    rms = float(numpy.sqrt(numpy.mean(numpy.square(audio)))) if getattr(audio, "size", 0) else 0.0
    return verify_and_clean_stt(
        result,
        rms=rms,
        forced_lang=forced_lang,
        recent_texts=recent_texts,
        min_filler_rms=_filler_min_rms(),
    )


def _transcribe_student_recording_sync(engine: SpeechEngine, audio: numpy.ndarray) -> str:
    """Nhận dạng bản ghi âm Mic Sinh Viên: tách câu nếu ghi dài và lọc sạch 100% câu mẫu ảo giác khi không nói."""
    chunks = iter_utterances(audio) if audio.size > TARGET_SAMPLE_RATE * 4 else (audio,)

    kept_parts: list[str] = []
    for chunk in chunks:
        res = engine.transcribe(chunk)
        cleaned = _clean_verified_stt_text(res, chunk, recent_texts=kept_parts[-3:])
        if cleaned:
            kept_parts.append(cleaned)
    return " ".join(kept_parts).strip()


@router.post("/api/v1/transcribe", dependencies=[Depends(require_user)])
async def transcribe_recording(request: Request):
    """Transcribe a short recording for a private notes draft or student Q&A."""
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
        cleaned_text = await asyncio.to_thread(_transcribe_student_recording_sync, engine, audio)
    return {"text": cleaned_text}

# Ghi âm giọng giảng viên để đối chiếu/đo WER: MẶC ĐỊNH TẮT (quyền riêng tư + dung lượng đĩa).
# Bật bằng STT_SAVE_AUDIO=1. Mỗi câu một file WAV tên duy nhất, và một file PCM16 thô nối đuôi cho cả buổi
# (ghi nối đuôi nên chi phí tuyến tính; mở bằng Audacity: Import > Raw, signed 16-bit, 16000 Hz, mono).
_seg_counter = itertools.count(1)  # time_ns trên Windows có độ phân giải thô -> có thể trùng tên
_RECORDINGS_DIR = Path(__file__).resolve().parents[2] / "transcripts" / "recordings"


def _filler_min_rms() -> float:
    """Ngưỡng RMS (0..1, đo trên âm thanh GỐC chưa khuếch đại) dưới đó một cụm xã giao bị coi là ảo giác.
    0.01: micro laptop nói bình thường thường đạt 0.01-0.03, mức 0.02 cũ làm mất lời chào thật.
    Chỉnh bằng STT_FILLER_MIN_RMS."""
    try:
        return max(0.0, float(os.getenv("STT_FILLER_MIN_RMS", "0.01")))
    except ValueError:
        return 0.01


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


def _transcript_payload(
    room: Any, segment_id: int, text: str, source: str, target: str, translated: str,
    *, audio_seconds: float, wall_end: float, processing_ms: int,
) -> dict:
    start_wall = wall_end - audio_seconds
    if room.t0 is None:
        room.t0 = start_wall
    start = max(0.0, start_wall - room.t0)
    return {
        "chunk_index": segment_id, "original_text": text, "source_lang": source, "target_lang": target,
        "translated_text": translated or None, "start_seconds": round(start, 3),
        "end_seconds": round(start + audio_seconds, 3), "processing_time_ms": processing_ms,
    }


def _flush_pending_persist(app_state: Any, room: Any) -> None:
    """Ghi bù phụ đề phát ra lúc Flask chưa nạp được phòng, theo đúng thứ tự nói. Gọi NGAY sau khi hydrate thành công,
    trước khi cấp segment_id mới: mỗi câu nhận chunk_index = room.next_segment_id() (sau số lớn nhất đã lưu) nên
    vừa không đụng UNIQUE, vừa nhỏ hơn mọi câu nói sau, và câu mới vẫn giữ chunk_index = segment_id."""
    sync = getattr(app_state, "flask_sync", None)
    if sync is None or not sync.enabled or not room.hydrated or not room.pending_persist:
        return
    while room.pending_persist:
        args, kwargs = room.pending_persist.popleft()
        try:
            sync.save_transcript(room.session, _transcript_payload(room, room.next_segment_id(), *args, **kwargs))
        except Exception:
            logger.exception("Không xếp hàng được phụ đề ghi bù")


async def _retry_pending_persist(app_state: Any, room: Any) -> None:
    """Flask lỗi: tự thử nạp phòng và ghi bù định kỳ, kể cả khi giảng viên đã ngừng nói hoặc đã rời phòng
    (tác vụ giữ tham chiếu Room nên phòng bị dọn khỏi RAM vẫn ghi bù được)."""
    sync = getattr(app_state, "flask_sync", None)
    deadline = time.monotonic() + PERSIST_RETRY_MAX_S
    while room.pending_persist and sync is not None and sync.enabled and time.monotonic() < deadline:
        await asyncio.sleep(max(PERSIST_RETRY_MIN_S, flask_sync_module.HYDRATE_RETRY_AFTER_S))
        try:
            if not room.hydrated:
                await sync.hydrate_room(room, HISTORY_LIMIT)
            _flush_pending_persist(app_state, room)
        except Exception:
            logger.exception("Thử ghi bù phụ đề phòng '%s' thất bại", room.session)
    if room.pending_persist:
        logger.warning("Bỏ %d phụ đề chưa ghi được vào DB của phòng '%s' (Flask lỗi quá lâu)",
                       len(room.pending_persist), room.session)
        room.pending_persist.clear()


def _schedule_persist_retry(app_state: Any, room: Any) -> None:
    task = room.persist_retry
    if task is not None and not task.done():
        return
    try:
        room.persist_retry = asyncio.get_running_loop().create_task(_retry_pending_persist(app_state, room))
    except RuntimeError:  # không có event loop (gọi đồng bộ trong test): câu mới / kết nối mới sẽ ghi bù
        room.persist_retry = None


def _persist_transcript(
    app_state: Any, room: Any, segment_id: int, text: str, source: str, target: str, translated: str,
    *, audio_seconds: float, wall_end: float, processing_ms: int,
) -> None:
    """Xếp hàng ghi phụ đề (+ bản dịch) vào DB qua Flask — nền, không chặn, không bao giờ làm hỏng phụ đề.
    chunk_index = segment_id cho mọi câu phát sau khi hydrate (lịch sử nạp lại sau restart dùng
    segment_id = chunk_index, nên hai số phải trùng). Câu phát lúc Flask lỗi (segment_id < persist_floor) không
    dùng được số cũ (có thể đụng số đã lưu): chưa hydrate thì xếp hàng ghi bù, đã hydrate thì cấp số mới.
    Thời gian tính theo giây kể từ lúc bắt đầu phiên (hoặc câu đầu tiên của phòng nếu Flask không có giờ bắt đầu)."""
    sync = getattr(app_state, "flask_sync", None)
    if sync is None or not sync.enabled or not is_uuid(room.session):
        return  # phòng không gắn buổi học (vd phòng mặc định ''): không bao giờ ghi DB được, đừng xếp hàng
    args = (text, source, target, translated)
    kwargs = {"audio_seconds": audio_seconds, "wall_end": wall_end, "processing_ms": processing_ms}
    try:
        if not room.hydrated:
            # Chưa nạp được phòng (Flask lỗi): chưa biết chunk_index/giờ bắt đầu thật -> ghi bù sau.
            room.queue_pending_persist((args, kwargs))
            _schedule_persist_retry(app_state, room)
            return
        _flush_pending_persist(app_state, room)
        floor = room.persist_floor
        chunk_index = segment_id if floor is not None and segment_id >= floor else room.next_segment_id()
        sync.save_transcript(room.session, _transcript_payload(room, chunk_index, *args, **kwargs))
    except Exception:
        logger.exception("Không xếp hàng được phụ đề để lưu DB")


async def _process_utterance(
    app_state: Any, scope: str, audio: numpy.ndarray, language: str, translations: set[asyncio.Task],
    ended_at: float | None = None,
) -> None:
    # Chờ bất đồng bộ khi dịch quá chậm; không tạo task vô hạn cho mỗi câu.
    if len(translations) >= MAX_PENDING_TRANSLATIONS:
        await asyncio.wait(tuple(translations), return_when=asyncio.FIRST_COMPLETED)
    engine: SpeechEngine = app_state.speech_engine
    rooms: RoomRegistry = app_state.live_rooms
    started = time.perf_counter()
    # Lúc câu nói kết thúc (đo khi segmenter cắt câu), không phải lúc worker lấy câu ra: hàng đợi dồn thì
    # start_seconds/end_seconds lưu DB không bị trễ dần.
    wall_end = time.time() if ended_at is None else ended_at

    wav_path = await asyncio.to_thread(_save_utterance_wav, scope, audio) if _save_audio_enabled() else None

    forced_lang = None if language == "auto" else language
    # One Whisper model is shared by all rooms. Queue asynchronously before
    # entering the executor so requests cannot exhaust worker threads behind
    # the engine's own model lock.
    stt_started = time.perf_counter()
    try:
        async with rooms.transcription_slots:
            result = await asyncio.to_thread(engine.transcribe, audio, forced_lang)
    except Exception:
        rooms.record_stt_attempt((time.perf_counter() - stt_started) * 1000.0, accepted=False)
        raise
    if result is None:
        rooms.record_stt_attempt((time.perf_counter() - stt_started) * 1000.0, accepted=False)
        return
    room_recent = rooms.room(scope).history
    text = _clean_verified_stt_text(
        result,
        audio,
        forced_lang=forced_lang,
        recent_texts=[item.get("original_text", "") for item in list(room_recent)[-4:]],
    )
    rooms.record_stt_attempt((time.perf_counter() - stt_started) * 1000.0, accepted=bool(text))
    if not text:
        return

    # Giảng viên đã chọn VI/EN: giữ đúng ngôn ngữ đầu vào đó (không nhảy sang ngôn ngữ kia), đầu ra là ngôn ngữ còn lại.
    source = forced_lang or decide_language(text, result.language, result.language_prob)
    # Câu RÕ RÀNG là ngôn ngữ còn lại (quên đổi nút): vẫn giữ lựa chọn, nhưng gắn cờ để giao diện giảng viên nhắc đổi nút.
    mismatch = forced_language_mismatch(text, forced_lang)
    target = "vi" if source == "en" else "en"
    room = rooms.room(scope)
    sync = getattr(app_state, "flask_sync", None)
    if sync is not None and sync.enabled and not room.hydrated:
        await sync.hydrate_room(room, HISTORY_LIMIT)
        _flush_pending_persist(app_state, room)  # câu cũ nhận số trước câu sắp phát
    # Flask lỗi: vẫn xếp hàng chờ ghi bù (pending_persist) thay vì bỏ hẳn phụ đề khỏi DB.
    persist = sync is not None and sync.enabled
    segment_id = room.next_segment_id()
    stamp = time.strftime("%H:%M:%S")
    stt_seconds = round(time.perf_counter() - started, 3)
    # Không ghi nội dung lời nói ở mức INFO (riêng tư); chỉ ghi độ trễ. Nội dung xem ở mức DEBUG.
    logger.info("STT [%s] %.0fms (audio %.2fs, %d ký tự)", source, stt_seconds * 1000.0, len(audio) / 16_000, len(text))
    logger.debug("STT text [%s]: %s", source, text)

    # 1) Lời gốc hiện ngay cho người xem 'progressive'
    await rooms.publish_final(
        scope,
        {
            "type": "final", "segment_id": segment_id, "original_text": text,
            "source_lang": source, "target_lang": target, "timestamp": stamp,
            **({"language_mismatch": mismatch} if mismatch else {}),
        },
    )

    # 2) Mỗi phòng dịch theo thứ tự. Chỉ một tác vụ dịch dùng thread tại một thời điểm
    # vì NLLB vốn có model_lock; các câu còn lại chờ async, để thread trống cho STT.
    async def translate() -> None:
        async with room.order_lock:
            failed = False
            # Từ địa phương -> phổ thông chỉ cho bản đưa vào máy dịch; phụ đề gốc vẫn là lời giảng viên nói.
            mt_input = normalize_dialect(text) if source == "vi" else text
            try:
                async with rooms.translation_slots:
                    translated = await asyncio.to_thread(ai_service.transcript_text, mt_input, source, target)
            except TranslationUnavailable:
                translated, failed = "", True  # chế độ chỉ STT: đã báo một lần lúc khởi động, không log mỗi câu
            except Exception:
                logger.exception("Dịch thất bại")
                translated, failed = "", True
            translated = remove_repeated_phrases(translated)
            # Dịch xong mà rỗng cũng là lỗi: giao diện phải hiện "không dịch được", không treo "…" mãi.
            failed = failed or not translated
            error = {"translation_error": True} if failed else {}
            if persist:
                _persist_transcript(
                    app_state, room, segment_id, text, source, target, translated,
                    audio_seconds=len(audio) / 16_000, wall_end=wall_end,
                    processing_ms=int((time.perf_counter() - started) * 1000),
                )
            await rooms.publish_translation(
                scope,
                {"type": "translation", "segment_id": segment_id,
                 "translated_text": translated, "target_lang": target, **error},
                {"type": "result", "segment_id": segment_id, "original_text": text,
                 "translated_text": translated, "source_lang": source, "target_lang": target,
                 "stt_sec": stt_seconds, "duration_sec": round(time.perf_counter() - started, 3),
                 "audio_file": wav_path, "timestamp": stamp, **error},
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
    state = request.app.state
    rooms: RoomRegistry = state.live_rooms
    try:
        source = ai_service.detect_language(text)
        target = "vi" if source == "en" else "en"
        mt_input = normalize_dialect(text) if source == "vi" else text
        async with rooms.translation_slots:
            translated = await asyncio.to_thread(ai_service.transcript_text, mt_input, source, target)
    except TranslationUnavailable:
        translated = ""  # chế độ chỉ STT (AI_REQUIRE_NLLB=0): vẫn phát phụ đề gốc
    except Exception as exc:
        logger.exception("Could not translate a manual caption")
        raise HTTPException(503, "Translation is unavailable") from exc
    room = rooms.room(scope)
    sync = getattr(state, "flask_sync", None)
    if sync and sync.enabled and not room.hydrated:
        await sync.hydrate_room(room, HISTORY_LIMIT)
        _flush_pending_persist(state, room)
    segment_id = room.next_segment_id()
    timestamp = time.strftime("%H:%M:%S")
    result = {"segment_id": segment_id, "original_text": text, "translated_text": translated,
              "source_lang": source, "target_lang": target, "timestamp": timestamp}
    await rooms.publish_final(scope, {"type": "final", **result})
    await rooms.publish_translation(scope, {"type": "translation", **result}, {"type": "result", **result})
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
            _flush_pending_persist(app_state, room)
        except Exception:
            logger.exception("Nạp lại phòng '%s' thất bại", scope)
    logger.info("🟢 WS %s vào phòng '%s' (%s)", "giảng viên" if is_lecturer else "người xem", scope or "mặc định", websocket.client)
    if progressive and room.history:
        # epoch: máy khách thấy đời phòng đổi (ai-service khởi động lại) thì thay phụ đề cũ bằng lịch sử này
        await rooms.send_to(scope, websocket, {"type": "history", "epoch": room.epoch, "items": list(room.history)}, strict=True)

    segmenter = UtteranceSegmenter()
    queue: asyncio.Queue = asyncio.Queue(maxsize=MAX_QUEUE)
    translations: set[asyncio.Task] = set()

    async def worker() -> None:
        while True:
            item = await queue.get()
            if item is None:
                return
            audio, utterance_language, ended_at = item
            try:
                await _process_utterance(app_state, scope, audio, utterance_language, translations, ended_at)
            except Exception:
                logger.exception("Lỗi xử lý câu nói, duy trì kết nối")

    dropped_unreported = 0
    last_overload_notice = 0.0
    background_sends: set[asyncio.Task] = set()

    async def enqueue(audio: numpy.ndarray, ended_at: float) -> None:
        """Xếp câu vào hàng đợi; nếu phải bỏ câu cũ vì quá tải thì báo giảng viên (giới hạn tần suất)."""
        nonlocal dropped_unreported, last_overload_notice
        if not _enqueue_utterance(queue, rooms, audio, language, ended_at):
            return
        dropped_unreported += 1
        now = time.monotonic()
        if now - last_overload_notice < OVERLOAD_NOTICE_SECONDS:
            return
        last_overload_notice = now
        count, dropped_unreported = dropped_unreported, 0
        # Gửi qua RoomRegistry (có giới hạn thời gian) trong tác vụ riêng: mạng giảng viên chậm không chặn nhận audio.
        notice = asyncio.create_task(rooms.send_to(scope, websocket, {"type": "overload", "dropped": count}))
        background_sends.add(notice)
        notice.add_done_callback(background_sends.discard)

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
                if not isinstance(data, dict):
                    continue
                action = data.get("action") or data.get("type")
                if action == "ping":
                    await rooms.send_to(scope, websocket, {"type": "pong"}, strict=True)
                elif action == "set_language" and is_lecturer:
                    new_lang = str(data.get("language", "auto")).lower()
                    tail = segmenter.flush()
                    if tail is not None:
                        await enqueue(tail, time.time())  # câu dở kết thúc ngay lúc đổi ngôn ngữ
                    language = new_lang if new_lang in LANGS else "auto"
                    await rooms.send_to(scope, websocket, {"type": "language_changed", "language": language}, strict=True)
                elif action == "end" and is_lecturer:
                    tail = segmenter.flush()
                    if tail is not None:
                        await enqueue(tail, time.time())
                continue

            raw = message.get("bytes")
            if raw and is_lecturer:  # người xem không được phép đẩy âm thanh
                received_at = time.time()  # trước khi giải mã: decode webm chạy trong thread có thể mất vài chục ms
                if len(raw) > MAX_FRAME_BYTES:
                    logger.warning("Đã bỏ qua gói audio vượt giới hạn kích thước")
                    continue
                try:
                    pcm = decode_pcm32(raw) if fmt == "pcm32" else (
                        decode_pcm16(raw) if fmt == "pcm16" else await asyncio.to_thread(xuly_am_thanh, raw)
                    )
                except ValueError as exc:
                    logger.warning("Đã bỏ qua gói audio lỗi: %s", exc)
                    continue
                utterances = segmenter.feed(pcm)
                for utterance, span in zip(utterances, segmenter.last_spans):
                    await enqueue(utterance, _utterance_ended_at(segmenter, span, received_at))
    except WebSocketDisconnect:
        pass
    finally:
        rooms.leave(scope, websocket)
        if worker_task is not None:
            async def drain() -> None:
                tail = segmenter.flush()
                if tail is not None:
                    await queue.put((tail, language, time.time()))
                await queue.put(None)
                await worker_task
                if translations:
                    await asyncio.wait(tuple(translations), timeout=30)

            try:
                await asyncio.wait_for(drain(), timeout=30)
            except Exception:
                worker_task.cancel()
        logger.info("🔴 WS đã rời phòng '%s' (%s)", scope or "mặc định", websocket.client)
