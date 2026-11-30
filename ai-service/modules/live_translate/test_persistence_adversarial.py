"""
Kiểm thử đối kháng cho lưu phụ đề qua Flask: đánh số chunk_index sau khi khởi động lại khi Flask lỗi.
"""

from __future__ import annotations

import pytest

from modules.live_translate.test_persistence_ws import (  # noqa: F401
    HISTORY, ROOM, URL, env, lecturer_says_one_sentence, lt_router,
)

pytestmark = pytest.mark.usefixtures("auth_off")  # kiểm hành vi lưu phụ đề; xác thực WS có test riêng


def test_chunk_index_must_not_restart_when_hydrate_failed(env):
    client, app, sync, flask = env
    flask.responses[("GET", "/transcripts")] = (503, {"code": "boom"})  # Flask lỗi đúng lúc vào phòng
    lecturer_says_one_sentence(client)
    client.portal.call(sync.flush)
    sent = [c["json"]["chunk_index"] for c in flask.writes()]
    # DB đã có chunk 1..7 (HISTORY.max_chunk_index): câu mới phải > 7 hoặc không được ghi
    assert all(c > HISTORY["max_chunk_index"] for c in sent)


def test_hydrate_retries_after_failure_and_numbering_recovers(env):
    client, app, sync, flask = env
    flask.responses[("GET", "/transcripts")] = (503, {})
    with client.websocket_connect(f"{URL}?session={ROOM}&progressive=1"):
        pass
    assert len(flask.reads()) == 1 and app.state.live_rooms.room(ROOM).hydrated is False
    flask.responses[("GET", "/transcripts")] = (200, HISTORY)
    sync._hydrate_failed_at[("room", ROOM)] -= 60
    lecturer_says_one_sentence(client)
    client.portal.call(sync.flush)
    assert [c["json"]["chunk_index"] for c in flask.writes()] == [8]


def test_two_rooms_have_independent_numbering(env):
    client, app, sync, flask = env
    other = "11111111-2222-3333-4444-555555555555"
    lecturer_says_one_sentence(client)
    lecturer_says_one_sentence(client, session=other)
    client.portal.call(sync.flush)
    by_room = {c["path"].split("/")[3]: c["json"]["chunk_index"] for c in flask.writes()}
    assert by_room == {ROOM: 1, other: 1}


def test_transcript_payload_has_no_identity_and_sane_numbers(env):
    client, app, sync, flask = env
    lecturer_says_one_sentence(client)
    client.portal.call(sync.flush)
    body = flask.writes()[0]["json"]
    assert set(body) <= {"chunk_index", "original_text", "source_lang", "target_lang", "translated_text",
                         "start_seconds", "end_seconds", "processing_time_ms"}
    assert 0 <= body["start_seconds"] <= body["end_seconds"] and body["processing_time_ms"] >= 0
