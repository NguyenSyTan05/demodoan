"""
Tests cho việc lưu phụ đề (+ bản dịch) qua Flask khi chạy phòng dịch trực tiếp, và nạp lại phòng
(seq / lịch sử) sau khi khởi động lại. Dùng FakeEngine + FakeInternalFlask, không nạp Whisper/NLLB, không có DB.
"""

from __future__ import annotations

from contextlib import asynccontextmanager

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from conftest import sid
from modules.live_translate import router as lt_router
from modules.live_translate.rooms import RoomRegistry
from modules.live_translate.test_rooms_ws import FakeEngine, say_one_sentence

pytestmark = pytest.mark.usefixtures("auth_off")  # kiểm hành vi phòng/phụ đề; xác thực WS có test riêng (modules/test_websocket_auth.py)

URL = "/api/v1/ws/live-translate"
ROOM = sid("live-persist-room")

HISTORY = {
    "status": "LIVE",
    "max_chunk_index": 7,
    "session_started_at": 1_700_000_000.0,
    "items": [{
        "chunk_index": 7, "original_text": "previous line", "source_lang": "en", "translated_text": "dòng trước",
        "target_lang": "vi", "created_at": "2026-01-01T08:03:04+00:00",
    }],
}


@pytest.fixture()
def env(monkeypatch, make_sync, internal_flask):
    monkeypatch.setattr(lt_router.ai_service, "transcript_text", lambda text, src, tgt: "xin chào cả lớp")
    sync = make_sync()

    @asynccontextmanager
    async def lifespan(app):
        await sync.start()
        yield
        await sync.stop()

    app = FastAPI(lifespan=lifespan)
    app.include_router(lt_router.router)
    app.state.speech_engine = FakeEngine()
    app.state.live_rooms = RoomRegistry()
    app.state.flask_sync = sync
    with TestClient(app) as client:
        yield client, app, sync, internal_flask


def lecturer_says_one_sentence(client, session=ROOM):
    with client.websocket_connect(f"{URL}?session={session}&role=lecturer&fmt=pcm16&progressive=1") as lecturer:
        say_one_sentence(lecturer)
        lecturer.receive_json()  # final
        lecturer.receive_json()  # translation


def test_transcript_with_translation_is_saved(env):
    client, app, sync, flask = env
    lecturer_says_one_sentence(client)
    client.portal.call(sync.flush)
    [call] = flask.writes()
    assert (call["method"], call["path"]) == ("POST", f"/internal/sessions/{ROOM}/transcripts")
    body = call["json"]
    assert body["chunk_index"] == 1
    assert body["original_text"].lower().startswith("hello everyone")
    assert body["translated_text"] == "xin chào cả lớp"
    assert (body["source_lang"], body["target_lang"]) == ("en", "vi")
    assert 0 <= body["start_seconds"] <= body["end_seconds"]
    assert body["processing_time_ms"] >= 0
    assert call["claims"]["role"] == "service"


def test_chunk_index_follows_room_seq(env):
    client, app, sync, flask = env
    lecturer_says_one_sentence(client)
    lecturer_says_one_sentence(client)
    client.portal.call(sync.flush)
    assert [c["json"]["chunk_index"] for c in flask.writes()] == [1, 2]


def test_room_hydrated_continues_numbering_and_history(env):
    client, app, sync, flask = env
    flask.responses[("GET", "/transcripts")] = (200, HISTORY)
    with client.websocket_connect(f"{URL}?session={ROOM}&progressive=1") as viewer:
        hist = viewer.receive_json()
    assert hist["type"] == "history" and hist["items"][0]["original_text"] == "previous line"
    assert hist["items"][0]["segment_id"] == 7 and hist["items"][0]["timestamp"] == "08:03:04"
    assert flask.reads()[0]["query"] == {"limit": "50"}

    lecturer_says_one_sentence(client)
    client.portal.call(sync.flush)
    assert [c["json"]["chunk_index"] for c in flask.writes()] == [8]  # không đụng UNIQUE (session, chunk_index)
    assert len(flask.reads()) == 1  # nạp một lần cho phòng
    # t0 lấy từ giờ bắt đầu phiên của Flask -> start_seconds là số giây kể từ đó (rất lớn vì mốc giả 2023)
    assert flask.writes()[0]["json"]["start_seconds"] > 1_000_000


def test_flask_down_does_not_block_live_subtitles(env):
    client, app, sync, flask = env
    flask.network_down = True
    lecturer_says_one_sentence(client)  # vẫn nhận được final + translation
    client.portal.call(sync.flush)
    # Flask sập -> hydrate phòng thất bại -> không đánh số lệch vào DB: không gửi lệnh ghi nào
    # (tránh trùng chunk_index làm lệch bản dịch); phụ đề realtime vẫn phát bình thường.
    assert sync.failed == 0 and sync.sent == 0
    assert flask.writes() == []


def test_non_uuid_session_is_not_persisted(env):
    client, app, sync, flask = env
    lecturer_says_one_sentence(client, session="history-room")
    client.portal.call(sync.flush)
    assert flask.calls == []


def test_closed_session_pauses_saving_that_session(env):
    client, app, sync, flask = env
    flask.responses[("POST", "/transcripts")] = (409, {"code": "session_closed"})
    lecturer_says_one_sentence(client)
    client.portal.call(sync.flush)
    lecturer_says_one_sentence(client)
    client.portal.call(sync.flush)
    assert len(flask.writes()) == 1  # Flask báo phiên đóng -> ngừng gửi tiếp (không retry, không spam)
