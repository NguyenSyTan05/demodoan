"""
Tests cho /api/v1/ws/live-translate theo phiên: phát phụ đề cho người xem cùng phiên,
tách biệt giữa các phiên, người xem không đẩy được âm thanh.

Dùng app tối thiểu + SpeechEngine/dịch giả lập, nên KHÔNG nạp Whisper/NLLB thật.
"""

from __future__ import annotations

import asyncio
import threading
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import numpy as np
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from modules.live_translate import router as lt_router
from modules.live_translate.rooms import RoomRegistry
from modules.live_translate.speech_engine import SpeechResult

SR = 16_000
RNG = np.random.default_rng(1)


class FakeEngine:
    name = "fake"

    def __init__(self) -> None:
        self.calls = 0
        self.languages: list = []

    def load(self) -> None: ...

    def transcribe(self, audio, language=None):
        self.calls += 1
        self.languages.append(language)
        return SpeechResult(
            text="hello everyone welcome to the class",
            language="en", language_prob=0.99, no_speech_prob=0.01, avg_logprob=-0.2, duration=1.0,
        )


def pcm16(seconds: float, amp: float) -> bytes:
    samples = (RNG.normal(size=int(SR * seconds)) * amp).clip(-1, 1)
    return (samples * 32767).astype(np.int16).tobytes()


def say_one_sentence(ws) -> None:
    """Gửi 1 câu nói (nhiễu mạnh) rồi 1 giây lặng, theo gói 100 ms."""
    for _ in range(12):
        ws.send_bytes(pcm16(0.1, 0.25))
    for _ in range(10):
        ws.send_bytes(pcm16(0.1, 0.0))


@pytest.fixture()
def env(monkeypatch):
    monkeypatch.setattr(
        lt_router.ai_service, "transcript_text", lambda text, src, tgt: "xin chào cả lớp"
    )
    app = FastAPI()
    app.include_router(lt_router.router)
    app.state.speech_engine = FakeEngine()
    app.state.live_rooms = RoomRegistry()
    with TestClient(app) as client:  # một event loop duy nhất cho mọi kết nối
        yield client, app


pytestmark = pytest.mark.usefixtures("auth_off")  # kiểm hành vi phòng/phụ đề; xác thực WS có test riêng (modules/test_websocket_auth.py)

URL = "/api/v1/ws/live-translate"


def test_lecturer_broadcasts_to_viewers_of_same_session_only(env):
    client, app = env
    s = "11111111-aaaa"
    with client.websocket_connect(f"{URL}?session={s}&role=lecturer&fmt=pcm16") as lecturer, \
         client.websocket_connect(f"{URL}?session={s}") as legacy_viewer, \
         client.websocket_connect(f"{URL}?session={s}&progressive=1") as live_viewer, \
         client.websocket_connect(f"{URL}?session=other-session") as other_viewer:

        say_one_sentence(lecturer)

        # người xem kiểu cũ: MỘT tin gộp đã có bản dịch
        msg = legacy_viewer.receive_json()
        assert msg["original_text"].lower().startswith("hello everyone")
        assert msg["translated_text"] == "xin chào cả lớp"
        assert msg["source_lang"] == "en" and msg["target_lang"] == "vi"

        # người xem progressive: lời gốc trước, bản dịch sau, cùng segment_id
        first = live_viewer.receive_json()
        second = live_viewer.receive_json()
        assert first["type"] == "final" and second["type"] == "translation"
        assert first["segment_id"] == second["segment_id"]
        assert second["translated_text"] == "xin chào cả lớp"

        # phiên khác không nhận gì: tin đầu tiên nhận được phải là pong của chính nó
        other_viewer.send_json({"action": "ping"})
        assert other_viewer.receive_json() == {"type": "pong"}

    assert app.state.speech_engine.calls == 1


def test_viewer_cannot_push_audio(env):
    client, app = env
    with client.websocket_connect(f"{URL}?session=s1") as viewer:
        say_one_sentence(viewer)
        viewer.send_json({"action": "ping"})
        assert viewer.receive_json() == {"type": "pong"}
    assert app.state.speech_engine.calls == 0


def test_late_joiner_gets_history(env):
    client, _ = env
    s = "history-room"
    with client.websocket_connect(f"{URL}?session={s}&role=lecturer&fmt=pcm16&progressive=1") as lecturer:
        say_one_sentence(lecturer)
        lecturer.receive_json()  # final
        lecturer.receive_json()  # translation
        with client.websocket_connect(f"{URL}?session={s}&progressive=1") as late:
            hist = late.receive_json()
            assert hist["type"] == "history"
            assert len(hist["items"]) == 1
            assert hist["items"][0]["translated_text"] == "xin chào cả lớp"


def test_forced_language_reaches_engine(env):
    client, app = env
    with client.websocket_connect(f"{URL}?session=lang-room&role=lecturer&fmt=pcm16&lang=en&progressive=1") as lecturer:
        say_one_sentence(lecturer)
        lecturer.receive_json()
        lecturer.receive_json()
        lecturer.send_json({"action": "set_language", "language": "vi"})
        assert lecturer.receive_json() == {"type": "language_changed", "language": "vi"}
        say_one_sentence(lecturer)
        lecturer.receive_json()
        lecturer.receive_json()
    assert app.state.speech_engine.languages == ["en", "vi"]


def test_invalid_session_rejected(env):
    client, _ = env
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect(f"{URL}?session=../../etc"):
            pass


def test_invalid_format_rejected(env):
    client, _ = env
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect(f"{URL}?session=ok&fmt=mp3"):
            pass


def test_utterance_end_time_comes_from_stream_position_not_processing_time():
    """Mốc kết thúc câu = lúc nhận gói trừ phần âm thanh nhận sau cuối câu; một gói chứa hai câu
    thì câu đầu kết thúc sớm hơn. Không phụ thuộc lúc worker xử lý (hàng đợi dồn không làm trễ mốc)."""
    from modules.live_translate.segmenter import UtteranceSegmenter

    sr = 16_000
    t = np.arange(sr) / sr
    voice = (0.2 * np.sin(2 * np.pi * 220 * t)).astype(np.float32)
    gap = np.zeros(sr, dtype=np.float32)
    packet = np.concatenate([gap, voice, gap, voice, gap])  # 5 s: lặng, câu 1, lặng, câu 2, lặng
    seg = UtteranceSegmenter()
    utterances = seg.feed(packet)
    assert len(utterances) == 2 and len(seg.last_spans) == 2

    received_at = 1_000.0
    ends = [lt_router._utterance_ended_at(seg, span, received_at) for span in seg.last_spans]
    # câu 1 kết thúc ~ giây 2 của gói (cộng đuôi lặng segmenter gom), tức ~3 s trước lúc nhận xong gói 5 s
    assert received_at - 3.2 <= ends[0] <= received_at - 2.5
    assert received_at - 1.2 <= ends[1] <= received_at - 0.5
    assert ends[0] < ends[1] <= received_at
    assert lt_router._utterance_ended_at(seg, None, received_at) == received_at


def test_audio_queue_overflow_merges_same_language_utterances_instead_of_dropping():
    rooms = RoomRegistry()
    queue = asyncio.Queue(maxsize=2)
    sr = 16_000
    a = np.full(sr, 0.1, dtype=np.float32)
    b = np.full(sr, 0.2, dtype=np.float32)
    c = np.full(sr, 0.3, dtype=np.float32)

    assert not lt_router._enqueue_utterance(queue, rooms, a, "vi", 1.0)
    assert not lt_router._enqueue_utterance(queue, rooms, b, "vi", 2.0)
    assert not lt_router._enqueue_utterance(queue, rooms, c, "vi", 3.0)  # đầy: gộp a+b, không bỏ câu nào

    merged, lang, ended = queue.get_nowait()
    assert lang == "vi" and ended == 2.0  # mốc kết thúc của câu sau trong cặp
    gap = lt_router._MERGE_GAP.size
    assert merged.size == 2 * sr + gap
    assert np.all(merged[:sr] == 0.1) and np.all(merged[sr : sr + gap] == 0) and np.all(merged[sr + gap :] == 0.2)
    assert queue.get_nowait()[0] is c
    assert rooms.metrics_snapshot()["audio_queue_dropped_total"] == 0


def test_audio_queue_overflow_drops_oldest_when_merge_would_be_too_long():
    rooms = RoomRegistry()
    queue = asyncio.Queue(maxsize=2)
    long_audio = np.zeros(int(lt_router.MERGE_MAX_S * 16_000), dtype=np.float32)
    first, second, third = long_audio.copy(), long_audio.copy(), long_audio.copy()

    lt_router._enqueue_utterance(queue, rooms, first, "vi", 1.0)
    lt_router._enqueue_utterance(queue, rooms, second, "vi", 2.0)
    assert lt_router._enqueue_utterance(queue, rooms, third, "vi", 3.0)

    kept = [queue.get_nowait()[0] for _ in range(2)]
    assert kept[0] is second and kept[1] is third  # câu cũ nhất bị bỏ, thứ tự giữ nguyên
    assert rooms.metrics_snapshot()["audio_queue_dropped_total"] == 1


def test_audio_queue_overflow_is_counted_and_keeps_newest_utterance():
    rooms = RoomRegistry()
    queue = asyncio.Queue(maxsize=1)
    old_audio = np.zeros(800, dtype=np.float32)
    new_audio = np.ones(800, dtype=np.float32)

    assert not lt_router._enqueue_utterance(queue, rooms, old_audio, "vi", 100.0)
    assert lt_router._enqueue_utterance(queue, rooms, new_audio, "en", 105.5)
    audio, language, ended_at = queue.get_nowait()

    assert audio is new_audio and language == "en" and ended_at == 105.5
    assert rooms.metrics_snapshot() == {
        "active_rooms": 0,
        "connected_websockets": 0,
        "audio_queue_dropped_total": 1,
        "stt_attempts_total": 0,
        "stt_accepted_total": 0,
        "stt_latency_ms": {"p50": 0.0, "p95": 0.0, "p99": 0.0},
    }
    rooms.record_stt_attempt(12.5, accepted=True)
    rooms.record_stt_attempt(100.0, accepted=False)
    metrics = rooms.metrics_snapshot()
    assert metrics["stt_attempts_total"] == 2
    assert metrics["stt_accepted_total"] == 1
    assert metrics["stt_latency_ms"] == {"p50": 12.5, "p95": 100.0, "p99": 100.0}


def test_runtime_metrics_exposes_live_stt_observability():
    from main import runtime_metrics

    rooms = RoomRegistry()
    rooms.record_audio_queue_drop()
    rooms.record_stt_attempt(80.0, accepted=True)
    request = SimpleNamespace(
        app=SimpleNamespace(
            state=SimpleNamespace(embedding_batcher=None, live_rooms=rooms),
        ),
    )

    payload = asyncio.run(runtime_metrics(request))

    assert payload["live_translate"]["audio_queue_dropped_total"] == 1
    assert payload["live_translate"]["stt_attempts_total"] == 1
    assert payload["live_translate"]["stt_accepted_total"] == 1
    assert payload["live_translate"]["stt_latency_ms"]["p95"] == 80.0


@pytest.mark.parametrize("payload", [[], None, "hello", 123])
def test_non_object_control_message_does_not_disconnect(env, payload):
    client, _ = env
    with client.websocket_connect(f"{URL}?session=control-room") as viewer:
        viewer.send_json(payload)
        viewer.send_json({"action": "ping"})
        assert viewer.receive_json() == {"type": "pong"}


def test_queued_audio_keeps_language_selected_when_recorded(env):
    client, app = env
    started = threading.Event()
    release = threading.Event()

    class BlockingEngine(FakeEngine):
        def transcribe(self, audio, language=None):
            if not self.calls:
                started.set()
                if not release.wait(timeout=5):
                    raise TimeoutError("test did not release STT")
            return super().transcribe(audio, language)

    engine = BlockingEngine()
    app.state.speech_engine = engine
    with client.websocket_connect(
        f"{URL}?session=queued-language&role=lecturer&fmt=pcm16&lang=en&progressive=1",
    ) as lecturer:
        try:
            say_one_sentence(lecturer)
            assert started.wait(timeout=2)
            say_one_sentence(lecturer)
            lecturer.send_json({"action": "set_language", "language": "vi"})
            assert lecturer.receive_json() == {"type": "language_changed", "language": "vi"}
        finally:
            release.set()
        received = [lecturer.receive_json() for _ in range(4)]
        assert sum(message["type"] == "final" for message in received) == 2
    assert engine.languages == ["en", "en"]


def test_slow_translation_is_bounded_ordered_and_leaves_threads_for_stt(monkeypatch):
    """A blocked translator must not take every executor thread or create unlimited tasks."""
    release = threading.Event()
    translating = threading.Event()

    def slow_translate(text, source, target):
        translating.set()
        if not release.wait(timeout=5):
            raise TimeoutError("test did not release translation")
        return "xin chào cả lớp"

    monkeypatch.setattr(lt_router.ai_service, "transcript_text", slow_translate)

    async def scenario():
        loop = asyncio.get_running_loop()
        loop.set_default_executor(ThreadPoolExecutor(max_workers=2))
        state = SimpleNamespace(speech_engine=FakeEngine(), live_rooms=RoomRegistry())
        audio = np.full(SR, 0.1, dtype=np.float32)
        pending: set[asyncio.Task] = set()
        other_pending: set[asyncio.Task] = set()
        overflow = None
        try:
            await lt_router._process_utterance(state, "room", audio, "auto", pending)
            assert await asyncio.to_thread(translating.wait, 1)
            for _ in range(lt_router.MAX_PENDING_TRANSLATIONS - 1):
                await asyncio.wait_for(
                    lt_router._process_utterance(state, "room", audio, "auto", pending), timeout=1,
                )
            assert len(pending) == lt_router.MAX_PENDING_TRANSLATIONS
            overflow = asyncio.create_task(
                lt_router._process_utterance(state, "room", audio, "auto", pending),
            )
            await asyncio.sleep(0)
            assert not overflow.done()
            # Another room still transcribes while this room waits for translation capacity.
            await asyncio.wait_for(
                lt_router._process_utterance(state, "other", audio, "auto", other_pending), timeout=1,
            )
            assert state.speech_engine.calls == lt_router.MAX_PENDING_TRANSLATIONS + 1
        finally:
            release.set()
            if overflow is not None:
                await overflow
            await asyncio.gather(*tuple(pending), *tuple(other_pending))
        history = state.live_rooms.room("room").history
        assert [item["segment_id"] for item in history] == list(
            range(1, lt_router.MAX_PENDING_TRANSLATIONS + 2),
        )

    asyncio.run(scenario())


def test_shared_stt_backpressure_waits_outside_executor(monkeypatch):
    """Other rooms wait asynchronously instead of occupying the thread pool behind the shared model."""
    first_started = threading.Event()
    second_started = threading.Event()
    release = threading.Event()
    active_lock = threading.Lock()
    active = 0
    peak_active = 0
    started_calls = 0

    class BlockingEngine(FakeEngine):
        def transcribe(self, audio, language=None):
            nonlocal active, peak_active, started_calls
            with active_lock:
                started_calls += 1
                call = started_calls
                active += 1
                peak_active = max(peak_active, active)
            (first_started if call == 1 else second_started).set()
            if not release.wait(timeout=5):
                raise TimeoutError("test did not release STT")
            with active_lock:
                active -= 1
            return super().transcribe(audio, language)

    async def scenario():
        loop = asyncio.get_running_loop()
        loop.set_default_executor(ThreadPoolExecutor(max_workers=2))
        state = SimpleNamespace(speech_engine=BlockingEngine(), live_rooms=RoomRegistry())
        audio = np.full(SR, 0.1, dtype=np.float32)
        pending_a: set[asyncio.Task] = set()
        pending_b: set[asyncio.Task] = set()
        first = asyncio.create_task(lt_router._process_utterance(state, "room-a", audio, "en", pending_a))
        try:
            assert await asyncio.wait_for(asyncio.to_thread(first_started.wait, 1), timeout=2)
            second = asyncio.create_task(lt_router._process_utterance(state, "room-b", audio, "en", pending_b))
            await asyncio.sleep(0.05)
            # This unrelated task still gets an executor thread while room-b waits.
            assert await asyncio.wait_for(asyncio.to_thread(lambda: "executor-free"), timeout=1) == "executor-free"
            assert not second_started.is_set()
        finally:
            release.set()
        await asyncio.gather(first, second)
        await asyncio.gather(*tuple(pending_a), *tuple(pending_b))
        assert second_started.is_set()
        assert peak_active == 1

    monkeypatch.setattr(lt_router.ai_service, "transcript_text", lambda text, source, target: "xin chào cả lớp")
    asyncio.run(scenario())


@pytest.mark.parametrize("chosen", ["vi", "en"])
def test_chosen_language_is_kept_and_translated_to_the_other(env, monkeypatch, chosen):
    client, app = env
    translated_calls: list = []
    monkeypatch.setattr(lt_router.ai_service, "transcript_text", lambda *args: translated_calls.append(args) or "x")
    url = f"{URL}?session=22222222-mono&fmt=pcm16&progressive=1"
    with client.websocket_connect(url + "&role=viewer") as viewer,             client.websocket_connect(url + f"&role=lecturer&lang={chosen}") as lecturer:
        say_one_sentence(lecturer)
        final, second = viewer.receive_json(), viewer.receive_json()
    other = "vi" if chosen == "en" else "en"
    assert final["source_lang"] == chosen and final["target_lang"] == other
    assert second["type"] == "translation" and second["translated_text"] == "x" and second["target_lang"] == other
    assert [call[1:] for call in translated_calls] == [(chosen, other)]
