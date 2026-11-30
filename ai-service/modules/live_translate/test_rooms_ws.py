"""
Tests cho /api/v1/ws/live-translate theo phiên: phát phụ đề cho người xem cùng phiên,
tách biệt giữa các phiên, người xem không đẩy được âm thanh.

Dùng app tối thiểu + SpeechEngine/dịch giả lập, nên KHÔNG nạp Whisper/NLLB thật.
"""

from __future__ import annotations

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
