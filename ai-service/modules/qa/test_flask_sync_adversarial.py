"""
Kiểm thử đối kháng cho core/flask_sync.py + router Q&A: ẩn danh, hàng đợi (đầy / chậm / đóng ứng dụng / dữ liệu độc),
mã lỗi 4xx/5xx, hydrate (không ghi đè RAM, dữ liệu hỏng, đồng thời).
"""

from __future__ import annotations

import asyncio
import time
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from conftest import TEST_SECRET_KEY, _real_httpx, make_token
from core.flask_sync import FlaskSync, is_uuid
from modules.qa.test_persistence import ROOM, OTHER, SNAPSHOT, answer, authed, flush, make_app, question  # noqa: F401


@pytest.fixture()
def env(make_sync, internal_flask, stub_model_module):
    sync = make_sync()
    with TestClient(make_app(sync)) as client:
        yield client, sync, internal_flask


# ---------------------------------------------------------------- ẩn danh

def test_rest_and_ws_never_expose_author_identity(env):
    client, sync, flask = env
    r = client.post(f"/api/v1/questions?session={ROOM}", json=question(), headers=authed("sinh_vien"))
    assert set(r.json()) == {"id", "text", "timestamp"}
    listing = client.get(f"/api/v1/questions?session={ROOM}", headers=authed("giang_vien"))
    assert set(listing.json()["questions"][0]) == {"id", "text", "timestamp"}
    client.post(f"/api/v1/answers?session={ROOM}", json=answer(), headers=authed("giang_vien"))
    blobs = [r.text, listing.text, client.get(f"/api/v1/answers?session={ROOM}", headers=authed()).text]
    with client.websocket_connect(
        f"/api/v1/ws/qa?session={ROOM}",
        subprotocols=["classbridge.qa.v1", f"classbridge.bearer.{make_token('giang_vien')}"],
    ) as ws:
        blobs.append(str(ws.receive_json()))
    for blob in blobs:
        assert "sv@example.com" not in blob and "author" not in blob.lower() and "email" not in blob.lower()


def test_hydrated_snapshot_has_only_content_fields(env):
    client, sync, flask = env
    flask.responses[("GET", "/qa")] = (200, {**SNAPSHOT, "questions": [
        {**SNAPSHOT["questions"][0], "author_email": "leak@example.com", "student_id": "1"}]})
    body = client.get(f"/api/v1/questions?session={ROOM}", headers=authed()).json()
    assert set(body["questions"][0]) == {"id", "text", "timestamp"}


# ---------------------------------------------------------------- hàng đợi

def test_submitting_thousands_of_ops_is_instant_and_bounded(make_sync):
    sync = make_sync(queue_size=50)
    sync._queue = asyncio.Queue(maxsize=50)  # chưa có worker
    started = time.perf_counter()
    results = [sync.save_question(ROOM, f"q{i}", "t", "ts", "e", "student") for i in range(5000)]
    assert time.perf_counter() - started < 1.0
    assert results.count(True) == 50 and sync.dropped == 4950


def test_submit_before_start_and_after_stop_never_raises(make_sync):
    sync = make_sync()
    assert sync.save_question(ROOM, "a", "t", "ts", "e", "student") is False  # chưa start: không có hàng đợi

    async def cycle():
        await sync.start()
        await sync.stop()
        sync.save_transcript(ROOM, {"chunk_index": 1})  # sau stop: không ném lỗi
        await sync.stop()  # stop lần hai vô hại

    asyncio.run(cycle())


def test_stop_returns_quickly_even_if_flask_hangs(make_sync, internal_flask):
    async def scenario():
        async def hang(request):
            await asyncio.sleep(60)

        sync = make_sync()
        sync.transport = _real_httpx.MockTransport(hang)
        await sync.start()
        for i in range(5):
            sync.save_question(ROOM, f"q{i}", "t", "ts", "e", "student")
        await asyncio.sleep(0.05)
        started = time.perf_counter()
        await sync.stop(drain_timeout=0.3)
        return time.perf_counter() - started

    assert asyncio.run(scenario()) < 3.0


def test_worker_survives_unserializable_payload_and_keeps_order(make_sync, internal_flask):
    async def scenario():
        sync = make_sync()
        await sync.start()
        sync.save_question(ROOM, "bad", "lone surrogate \ud800 text", "ts", "e", "student")  # json/utf-8 không mã hoá được
        sync.save_question(ROOM, "good", "fine", "ts", "e", "student")
        await sync.flush()
        await sync.stop()
        return sync

    sync = asyncio.run(scenario())
    assert sync.failed == 1 and sync.sent == 1
    assert [c["json"]["client_id"] for c in internal_flask.writes()] == ["good"]


@pytest.mark.parametrize("status", [400, 401, 403, 404, 409, 413, 422, 429])
def test_4xx_is_never_retried_and_queue_continues(env, status):
    client, sync, flask = env
    flask.responses[("POST", "/questions")] = (status, {"code": "x"})
    client.post(f"/api/v1/questions?session={ROOM}", json=question("a"), headers=authed())
    flask.responses.clear()
    client.post(f"/api/v1/questions?session={ROOM}", json=question("b"), headers=authed())
    flush(client, sync)
    assert [c["json"]["client_id"] for c in flask.writes()] == ["a", "b"]
    assert sync.failed == 1 and sync.sent == 1


@pytest.mark.parametrize("status", [500, 502, 503, 504])
def test_5xx_retries_exactly_max_attempts_then_drops(env, status):
    client, sync, flask = env
    flask.responses[("POST", "/questions")] = (status, {"code": "x"})
    client.post(f"/api/v1/questions?session={ROOM}", json=question("a"), headers=authed())
    flush(client, sync)
    assert len(flask.writes()) == 3 and sync.failed == 1


def test_ids_with_slashes_and_dots_are_percent_encoded_in_path(make_sync):
    sync = make_sync()
    sync._queue = asyncio.Queue(maxsize=10)
    weird = "q/../x?y=1 #z"
    sync.delete_question(ROOM, weird)
    sync.save_answer(ROOM, weird, "t", 1, "a")
    sync.delete_answer(ROOM, weird)
    while not sync._queue.empty():
        path = sync._queue.get_nowait().path
        tail = path.split(f"/internal/sessions/{ROOM}/")[1]
        assert tail.count("/") == 1 and "?" not in path and "#" not in path and " " not in path, path


def test_service_token_survives_clock_and_is_not_reused_after_expiry(make_sync):
    sync = make_sync()
    import jwt as pyjwt
    token = sync.service_token()
    claims = pyjwt.decode(token, TEST_SECRET_KEY, algorithms=["HS256"])
    assert claims["nbf"] <= time.time() and claims["exp"] - time.time() <= 300
    sync._token_exp = time.time() - 1  # đã hết hạn
    assert sync.service_token() != token


def test_session_ids_that_are_not_uuid_are_never_sent(make_sync):
    sync = make_sync()
    sync._queue = asyncio.Queue(maxsize=5)
    for bad in ("", "x", "../etc/passwd", ROOM + "/x", ROOM.replace("-", "")[:-1]):
        assert sync.save_transcript(bad, {"chunk_index": 1}) is False
    assert sync._queue.empty()
    assert is_uuid(ROOM) and not is_uuid("abc")


# ---------------------------------------------------------------- hydrate

def test_hydrate_skips_malformed_items_and_keeps_good_ones(env):
    client, sync, flask = env
    flask.responses[("GET", "/qa")] = (200, {
        "questions": [None, 5, "str", {"id": "a"}, {"text": "no id"},
                      {"id": "ok", "text": "fine", "timestamp": "2026-01-01T00:00:00+00:00"}],
        "answers": [None, {"representative_id": "x"}, {"representative_id": "r", "representative_text": "t",
                    "total_count": "nan", "answer_text": "a", "answered_at": "z"},
                    {"representative_id": "ok", "representative_text": "t", "total_count": 2, "answer_text": "A",
                     "answered_at": "2026-01-01T00:00:00+00:00"}],
    })
    r = client.get(f"/api/v1/questions?session={ROOM}", headers=authed())
    assert r.status_code == 200 and [q["id"] for q in r.json()["questions"]] == ["ok"]
    a = client.get(f"/api/v1/answers?session={ROOM}", headers=authed())
    assert a.status_code == 200 and [x["representative_id"] for x in a.json()["answers"]] == ["ok"]


@pytest.mark.parametrize("payload", [
    [], "oops", 12, None, {"questions": {"a": 1}},
    {"questions": "abc", "answers": 5},
])
def test_hydrate_with_garbage_body_does_not_break_requests(env, payload):
    client, sync, flask = env
    flask.responses[("GET", "/qa")] = (200, payload)
    assert client.get(f"/api/v1/questions?session={ROOM}", headers=authed()).status_code == 200
    assert client.get(f"/api/v1/answers?session={ROOM}", headers=authed()).status_code == 200


@pytest.mark.parametrize("status", [401, 403, 500, 503])
def test_hydrate_http_error_falls_back_to_ram_only_and_does_not_retry_immediately(env, status):
    client, sync, flask = env
    flask.responses[("GET", "/qa")] = (status, {"code": "x"})
    assert client.post(f"/api/v1/questions?session={ROOM}", json=question(), headers=authed()).status_code == 200
    client.get(f"/api/v1/questions?session={ROOM}", headers=authed())
    assert len(flask.reads()) == 1  # nghỉ 30s, không dồn dập hỏi Flask


def test_hydrate_never_overwrites_newer_ram_state(env):
    client, sync, flask = env
    # RAM có câu hỏi old-1 sửa nội dung TRƯỚC khi nạp xong (nạp lỗi lần đầu) -> lần nạp sau không đè
    flask.responses[("GET", "/qa")] = (503, {})
    client.post(f"/api/v1/questions?session={ROOM}", json=question("old-1", "NEW local text"), headers=authed())
    client.post(f"/api/v1/answers?session={ROOM}", json=answer("old-1", "NEW local answer"), headers=authed("giang_vien"))
    flask.responses[("GET", "/qa")] = (200, SNAPSHOT)
    sync._hydrate_failed_at[("qa", ROOM)] -= 60
    qs = {q["id"]: q["text"] for q in client.get(f"/api/v1/questions?session={ROOM}", headers=authed()).json()["questions"]}
    assert qs == {"old-1": "NEW local text", "old-2": "Why heaps?"}
    answers = client.get(f"/api/v1/answers?session={ROOM}", headers=authed()).json()["answers"]
    assert [a["answer_text"] for a in answers] == ["NEW local answer"]


def test_locally_deleted_question_is_not_resurrected_by_hydrate(env):
    client, sync, flask = env
    flask.responses[("GET", "/qa")] = (200, SNAPSHOT)
    assert client.delete(f"/api/v1/questions/old-1?session={ROOM}", headers=authed("giang_vien")).status_code == 200
    ids = [q["id"] for q in client.get(f"/api/v1/questions?session={ROOM}", headers=authed()).json()["questions"]]
    assert ids == ["old-2"] and len(flask.reads()) == 1
    flush(client, sync)
    assert ("DELETE", f"/internal/sessions/{ROOM}/questions/old-1") in [(c["method"], c["path"]) for c in flask.writes()]


def test_concurrent_first_requests_hydrate_once(env):
    client, sync, flask = env
    flask.responses[("GET", "/qa")] = (200, SNAPSHOT)
    with ThreadPoolExecutor(8) as pool:
        results = list(pool.map(
            lambda _: client.get(f"/api/v1/questions?session={ROOM}", headers=authed()).json()["questions"], range(8)))
    assert all([q["id"] for q in r] == ["old-1", "old-2"] for r in results)
    assert len(flask.reads()) == 1


def test_hydrate_is_isolated_per_session(env):
    client, sync, flask = env
    flask.responses[("GET", "/qa")] = (200, SNAPSHOT)
    client.get(f"/api/v1/questions?session={ROOM}", headers=authed())
    flask.responses[("GET", "/qa")] = (404, {})
    assert client.get(f"/api/v1/questions?session={OTHER}", headers=authed()).json()["questions"] == []
    assert len(client.get(f"/api/v1/questions?session={ROOM}", headers=authed()).json()["questions"]) == 2


def test_hydrate_room_does_not_lower_seq_or_override_ram(make_sync, internal_flask):
    from modules.live_translate.rooms import Room

    async def scenario():
        sync = make_sync()
        room = Room(ROOM)
        room.seq, room.t0 = 12, 5.0
        room.history.append({"type": "result", "segment_id": 12, "original_text": "live"})
        internal_flask.responses[("GET", "/transcripts")] = (200, {
            "max_chunk_index": 7, "session_started_at": 100.0,
            "items": [{"chunk_index": 7, "original_text": "old", "source_lang": "en", "target_lang": "vi"},
                      {"bad": 1}, None]})
        await sync.hydrate_room(room, 50)
        return room

    room = asyncio.run(scenario())
    assert room.seq == 12 and room.t0 == 5.0 and room.hydrated
    assert [h["original_text"] for h in room.history] == ["live"]


def test_hydrate_room_orders_history_and_skips_bad_items(make_sync, internal_flask):
    from modules.live_translate.rooms import Room

    async def scenario():
        sync = make_sync()
        room = Room(ROOM)
        internal_flask.responses[("GET", "/transcripts")] = (200, {
            "max_chunk_index": 3, "session_started_at": "not-a-number",
            "items": [{"chunk_index": 1, "original_text": "one", "source_lang": "en", "target_lang": "vi"},
                      {"original_text": "missing chunk"},
                      {"chunk_index": 3, "original_text": "three", "source_lang": "vi", "target_lang": "en",
                       "translated_text": "ba", "created_at": "2026-01-01T08:03:04+00:00"}]})
        await sync.hydrate_room(room, 50)
        return room

    room = asyncio.run(scenario())
    assert room.seq == 3 and room.t0 is None  # giờ bắt đầu hỏng -> bỏ qua
    assert [h["segment_id"] for h in room.history] == [1, 3]
    assert room.history[1]["timestamp"] == "08:03:04"
