"""
Tests cho việc lưu bền câu hỏi/trả lời qua Flask (core/flask_sync.py + modules/qa/router.py).

App tối thiểu (chỉ router Q&A) + FakeInternalFlask (httpx MockTransport) — không nạp model thật, không có DB.
Kiểm: ghi nền đúng endpoint/nội dung/danh tính, retry, không làm hỏng realtime khi Flask lỗi,
hàng đợi đầy thì bỏ, nạp lại (hydrate) khi phòng được truy cập lần đầu, và token service.
"""

from __future__ import annotations

import asyncio
import time
from contextlib import asynccontextmanager
from datetime import datetime, timezone

import jwt
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from conftest import TEST_SECRET_KEY, bearer, make_token, sid
from core import auth
from core.flask_sync import FlaskSync
from core.session_scope import SessionScoped
from modules.qa.answer_store import AnswerStore, InMemoryAnswerStore
from modules.qa.qa_broadcast import QAConnectionManager
from modules.qa.question_store import InMemoryQuestionStore, QuestionStore
from modules.qa.router import router as qa_router
from modules.question_clustering.semantic_question_aggregator import CustomSemanticQuestionAggregator

ROOM = sid("persist-room")
OTHER = sid("persist-other")


def question(qid="q-1", text="What is a pointer?"):
    return {"id": qid, "text": text, "timestamp": datetime.now(timezone.utc).isoformat()}


def answer(rid="q-1", text="It holds an address."):
    return {"representative_id": rid, "representative_text": "What is a pointer?", "total_count": 3, "answer_text": text}


def make_app(sync: FlaskSync | None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app):
        if sync is not None:
            await sync.start()
        yield
        if sync is not None:
            await sync.stop()

    app = FastAPI(lifespan=lifespan)
    app.include_router(qa_router)
    app.state.aggregator = CustomSemanticQuestionAggregator()
    app.state.question_stores = SessionScoped[QuestionStore](InMemoryQuestionStore)
    app.state.answer_stores = SessionScoped[AnswerStore](InMemoryAnswerStore)
    app.state.qa_manager = QAConnectionManager()
    app.state.flask_sync = sync
    return app


def authed(role="sinh_vien", **kw):
    return bearer(role, **kw) if auth.settings.enabled else {}


@pytest.fixture()
def env(make_sync, internal_flask, stub_model_module):
    sync = make_sync()
    with TestClient(make_app(sync)) as client:
        yield client, sync, internal_flask


def flush(client, sync):
    client.portal.call(sync.flush)


# ---------------------------------------------------------------- ghi nền

def test_question_forwarded_with_author_identity(env):
    client, sync, flask = env
    r = client.post(f"/api/v1/questions?session={ROOM}", json=question(), headers=authed("sinh_vien"))
    assert r.status_code == 200 and r.json()["id"] == "q-1"  # hợp đồng REST giữ nguyên
    flush(client, sync)
    [call] = flask.writes()
    assert (call["method"], call["path"]) == ("POST", f"/internal/sessions/{ROOM}/questions")
    assert call["json"]["client_id"] == "q-1" and call["json"]["text"] == "What is a pointer?"
    if auth.settings.enabled:
        assert call["json"]["author_email"] == "sv@example.com" and call["json"]["author_role"] == "student"
    # token service: ký bằng SECRET_KEY, role service/type internal, sống ngắn
    claims = call["claims"]
    assert claims["role"] == "service" and claims["type"] == "internal" and claims["sub"] == "ai-service"
    assert 0 < claims["exp"] - claims["iat"] <= 300


def test_question_is_not_reported_as_sent_when_persistence_queue_rejects_it(make_sync, monkeypatch):
    sync = make_sync()
    monkeypatch.setattr(sync, "save_question", lambda *_args: False)

    with TestClient(make_app(sync)) as client:
        response = client.post(
            f"/api/v1/questions?session={ROOM}",
            json=question(),
            headers=authed("sinh_vien"),
        )
        assert response.status_code == 503
        assert client.get(
            f"/api/v1/questions?session={ROOM}",
            headers=authed("sinh_vien"),
        ).json()["questions"] == []


def test_lecturer_question_is_forwarded_with_lecturer_role(env):
    client, sync, flask = env
    client.post(f"/api/v1/questions?session={ROOM}", json=question(), headers=authed("giang_vien"))
    flush(client, sync)
    if auth.settings.enabled:
        assert flask.writes()[0]["json"]["author_role"] == "lecturer"


def test_delete_question_and_answer_ops(env):
    client, sync, flask = env
    client.post(f"/api/v1/questions?session={ROOM}", json=question(), headers=authed("sinh_vien"))
    assert client.post(f"/api/v1/answers?session={ROOM}", json=answer(), headers=authed("giang_vien")).status_code == 200
    assert client.delete(f"/api/v1/answers/q-1?session={ROOM}", headers=authed("giang_vien")).status_code == 200
    assert client.delete(f"/api/v1/questions/q-1?session={ROOM}", headers=authed("giang_vien")).status_code == 200
    flush(client, sync)
    ops = [(c["method"], c["path"].split(f"{ROOM}/")[1]) for c in flask.writes()]
    assert ops == [("POST", "questions"), ("PUT", "answers/q-1"), ("DELETE", "answers/q-1"), ("DELETE", "questions/q-1")]
    put = flask.writes()[1]["json"]
    assert put == {"representative_text": "What is a pointer?", "total_count": 3, "answer_text": "It holds an address."}


def test_answer_question_ids_are_forwarded_to_flask(env):
    client, sync, flask = env
    payload = {
        **answer(),
        "question_ids": ["q-1", "q-2"],
    }
    response = client.post(
        f"/api/v1/answers?session={ROOM}", json=payload, headers=authed("giang_vien")
    )
    assert response.status_code == 200
    flush(client, sync)
    [write] = flask.writes()
    assert write["method"] == "PUT"
    assert write["json"]["question_ids"] == ["q-1", "q-2"]


def test_failed_requests_and_404s_are_not_forwarded(env):
    client, sync, flask = env
    assert client.post(f"/api/v1/questions?session={ROOM}", json=question(text="  "), headers=authed()).status_code == 422
    assert client.delete(f"/api/v1/questions/nope?session={ROOM}", headers=authed("giang_vien")).status_code == 404
    assert client.delete(f"/api/v1/answers/nope?session={ROOM}", headers=authed("giang_vien")).status_code == 404
    flush(client, sync)
    assert flask.writes() == []


def test_retries_5xx_then_succeeds(env):
    client, sync, flask = env
    client.get(f"/api/v1/questions?session={ROOM}", headers=authed())  # nạp lại xong trước, để lỗi dồn vào lần ghi
    flask.fail_next = 2
    client.post(f"/api/v1/questions?session={ROOM}", json=question(), headers=authed())
    flush(client, sync)
    assert len(flask.writes()) == 3 and sync.sent == 1 and sync.failed == 0


def test_flask_down_does_not_break_realtime_and_gives_up(env):
    client, sync, flask = env
    flask.network_down = True
    r = client.post(f"/api/v1/questions?session={ROOM}", json=question(), headers=authed())
    assert r.status_code == 200
    assert [q["id"] for q in client.get(f"/api/v1/questions?session={ROOM}", headers=authed()).json()["questions"]] == ["q-1"]
    flush(client, sync)
    assert len(flask.writes()) == 3 and sync.failed == 1 and sync.sent == 0
    # Flask hồi phục -> ghi tiếp được, hàng đợi không kẹt
    flask.network_down = False
    client.post(f"/api/v1/questions?session={ROOM}", json=question("q-2"), headers=authed())
    flush(client, sync)
    assert sync.sent == 1


def test_4xx_is_not_retried(env):
    client, sync, flask = env
    flask.responses[("POST", "/questions")] = (422, {"code": "invalid_question"})
    client.post(f"/api/v1/questions?session={ROOM}", json=question(), headers=authed())
    flush(client, sync)
    assert len(flask.writes()) == 1 and sync.failed == 1


def test_queue_full_drops_without_raising(make_sync):
    sync = make_sync(queue_size=2)
    sync._queue = asyncio.Queue(maxsize=2)  # chưa chạy worker -> hàng đợi đầy
    assert sync.save_question(ROOM, "a", "t", "ts", "e", "student") is True
    assert sync.save_question(ROOM, "b", "t", "ts", "e", "student") is True
    assert sync.save_question(ROOM, "c", "t", "ts", "e", "student") is False
    assert sync.dropped == 1


def test_non_uuid_session_and_disabled_mode_do_nothing(make_sync, monkeypatch):
    sync = make_sync()
    sync._queue = asyncio.Queue(maxsize=5)
    assert sync.save_question("not-a-uuid", "a", "t", "ts", "e", "student") is False
    assert sync.save_question("", "a", "t", "ts", "e", "student") is False
    assert sync._queue.qsize() == 0

    monkeypatch.setenv("AI_PERSIST_MODE", "off")
    assert FlaskSync.from_env(secret=TEST_SECRET_KEY).enabled is False
    monkeypatch.setenv("AI_PERSIST_MODE", "on")
    assert FlaskSync.from_env(secret="short").enabled is False  # thiếu khoá -> tự tắt, không crash
    assert FlaskSync.from_env(secret=TEST_SECRET_KEY).enabled is True
    monkeypatch.setenv("AI_PERSIST_MODE", "maybe")
    with pytest.raises(RuntimeError):
        FlaskSync.from_env(secret=TEST_SECRET_KEY)


def test_app_without_sync_still_works(stub_model_module):
    with TestClient(make_app(None)) as client:
        assert client.post(f"/api/v1/questions?session={ROOM}", json=question(), headers=authed()).status_code == 200


def test_service_token_is_not_a_user_token(make_sync):
    token = make_sync().service_token()
    claims = jwt.decode(token, TEST_SECRET_KEY, algorithms=["HS256"])
    assert claims["role"] == "service"
    with pytest.raises(Exception) as excinfo:
        auth.verify_token(token)  # ai-service từ chối chính token service (type != access, role lạ)
    assert getattr(excinfo.value, "status_code", None) == 401


def test_service_token_is_cached_and_refreshed(make_sync):
    sync = make_sync()
    first = sync.service_token()
    assert sync.service_token() == first
    sync._token_exp = time.time() + 5  # sắp hết hạn
    assert sync.service_token() != first


# ---------------------------------------------------------------- nạp lại

SNAPSHOT = {
    "questions": [
        {"id": "old-1", "text": "Why stacks?", "timestamp": "2026-01-01T08:00:00+00:00"},
        {"id": "old-2", "text": "Why heaps?", "timestamp": "2026-01-01T08:01:00+00:00"},
    ],
    "answers": [{
        "representative_id": "old-1", "representative_text": "Why stacks?", "total_count": 2,
        "answer_text": "LIFO.", "answered_at": "2026-01-01T08:02:00+00:00",
    }],
}


def test_room_is_hydrated_once_on_first_access(env):
    client, sync, flask = env
    flask.responses[("GET", "/qa")] = (200, SNAPSHOT)
    qs = client.get(f"/api/v1/questions?session={ROOM}", headers=authed()).json()["questions"]
    assert [q["id"] for q in qs] == ["old-1", "old-2"]
    answers = client.get(f"/api/v1/answers?session={ROOM}", headers=authed()).json()["answers"]
    assert [(a["representative_id"], a["answer_text"], a["total_count"]) for a in answers] == [("old-1", "LIFO.", 2)]
    assert len(flask.reads()) == 1  # chỉ hỏi Flask một lần
    assert flask.reads()[0]["path"] == f"/internal/sessions/{ROOM}/qa"
    # phòng khác có snapshot riêng, không lẫn
    flask.responses[("GET", "/qa")] = (200, {"questions": [], "answers": []})
    assert client.get(f"/api/v1/questions?session={OTHER}", headers=authed()).json()["questions"] == []
    assert len(flask.reads()) == 2


def test_hydrate_does_not_overwrite_ram_and_ws_snapshot_includes_answers(env):
    client, sync, flask = env
    flask.responses[("GET", "/qa")] = (200, SNAPSHOT)
    with client.websocket_connect(
        f"/api/v1/ws/qa?session={ROOM}",
        subprotocols=["classbridge.qa.v1", f"classbridge.bearer.{make_token('giang_vien')}"],
    ) as ws:
        msg = ws.receive_json()
    assert msg["type"] == "snapshot" and [a["representative_id"] for a in msg["answers"]] == ["old-1"]
    # ghi đè trong RAM rồi gọi lại: không bị snapshot cũ đè và không nạp lần hai
    client.post(f"/api/v1/answers?session={ROOM}", json=answer("old-1", "Edited."), headers=authed("giang_vien"))
    answers = client.get(f"/api/v1/answers?session={ROOM}", headers=authed()).json()["answers"]
    assert [a["answer_text"] for a in answers] == ["Edited."]
    assert len(flask.reads()) == 1


def test_hydrate_failure_falls_back_to_empty_and_backs_off(env):
    client, sync, flask = env
    flask.network_down = True
    r = client.get(f"/api/v1/questions?session={ROOM}", headers=authed())
    assert r.status_code == 200 and r.json()["questions"] == []
    client.get(f"/api/v1/questions?session={ROOM}", headers=authed())
    assert len(flask.reads()) == 1  # trong thời gian nghỉ không hỏi lại
    # hết thời gian nghỉ + Flask sống lại -> nạp được
    flask.network_down = False
    flask.responses[("GET", "/qa")] = (200, SNAPSHOT)
    sync._hydrate_failed_at[("qa", ROOM)] -= 60
    assert len(client.get(f"/api/v1/questions?session={ROOM}", headers=authed()).json()["questions"]) == 2


def test_hydrate_404_means_nothing_to_load(env):
    client, sync, flask = env
    flask.responses[("GET", "/qa")] = (404, {"code": "session_not_found"})
    assert client.get(f"/api/v1/questions?session={ROOM}", headers=authed()).json()["questions"] == []
    client.get(f"/api/v1/questions?session={ROOM}", headers=authed())
    assert len(flask.reads()) == 1


# ---------------------------------------------------------------- tên người hỏi (chỉ giảng viên)

def test_lecturer_sees_question_authors_from_flask(env):
    client, sync, flask = env
    flask.responses[("GET", "/question-authors")] = (200, {"authors": {"q-1": {"name": "SV Test"}}})
    r = client.get(f"/api/v1/questions/authors?session={ROOM}", headers=authed("giang_vien"))
    assert r.status_code == 200 and r.json() == {"authors": {"q-1": {"name": "SV Test"}}}


def test_student_cannot_see_question_authors(env):
    client, sync, flask = env
    flask.responses[("GET", "/question-authors")] = (200, {"authors": {"q-1": {"name": "SV Test"}}})
    r = client.get(f"/api/v1/questions/authors?session={ROOM}", headers=authed("sinh_vien"))
    if auth.settings.enabled:
        assert r.status_code == 403 and "SV Test" not in r.text
        assert flask.reads() == []  # bị chặn trước khi hỏi Flask


def test_student_question_list_never_contains_author(env):
    client, sync, flask = env
    client.post(f"/api/v1/questions?session={ROOM}", json=question(), headers=authed("sinh_vien"))
    body = client.get(f"/api/v1/questions?session={ROOM}", headers=authed("sinh_vien")).json()
    assert set(body["questions"][0]) == {"id", "text", "timestamp"}


def test_question_authors_empty_when_flask_down(env):
    client, sync, flask = env
    flask.network_down = True
    r = client.get(f"/api/v1/questions/authors?session={ROOM}", headers=authed("giang_vien"))
    assert r.status_code == 200 and r.json() == {"authors": {}}


# ---------------------------------------------------------------- sinh viên xóa câu hỏi CỦA MÌNH

from modules.qa import router as _qa_router  # noqa: E402

SV_A = "sv-a@example.com"
SV_B = "sv-b@example.com"

needs_enforce = pytest.mark.skipif(not auth.settings.enabled, reason="cần AI_AUTH_MODE=enforce để phân biệt người dùng")


@pytest.fixture(autouse=True)
def _clear_owner_cache():
    _qa_router._question_owners.clear()
    yield
    _qa_router._question_owners.clear()


def _ids(client, who):
    return client.get(f"/api/v1/questions/mine?session={ROOM}", headers=authed("sinh_vien", sub=who)).json()["ids"]


def _listed(client):
    r = client.get(f"/api/v1/questions?session={ROOM}", headers=authed("sinh_vien", sub=SV_A))
    return [q["id"] for q in r.json()["questions"]]


@needs_enforce
def test_student_can_delete_own_question(env):
    client, sync, flask = env
    client.post(f"/api/v1/questions?session={ROOM}", json=question("q-own"), headers=authed("sinh_vien", sub=SV_A))
    assert _ids(client, SV_A) == ["q-own"]
    r = client.delete(f"/api/v1/questions/q-own?session={ROOM}", headers=authed("sinh_vien", sub=SV_A))
    assert r.status_code == 200
    assert _listed(client) == [] and _ids(client, SV_A) == []


@needs_enforce
def test_student_cannot_delete_someone_elses_question(env):
    client, sync, flask = env
    client.post(f"/api/v1/questions?session={ROOM}", json=question("q-a"), headers=authed("sinh_vien", sub=SV_A))
    r = client.delete(f"/api/v1/questions/q-a?session={ROOM}", headers=authed("sinh_vien", sub=SV_B))
    assert r.status_code == 403 and r.json()["detail"] == {"code": "not_question_owner"}
    assert _listed(client) == ["q-a"]
    assert _ids(client, SV_B) == []  # B không thấy câu của A là của mình


@needs_enforce
def test_student_cannot_delete_unknown_or_lecturer_question(env):
    client, sync, flask = env
    client.post(f"/api/v1/questions?session={ROOM}", json=question("q-gv"), headers=authed("giang_vien"))
    assert client.delete(f"/api/v1/questions/q-gv?session={ROOM}", headers=authed("sinh_vien", sub=SV_A)).status_code == 403
    assert client.delete(f"/api/v1/questions/nope?session={ROOM}", headers=authed("sinh_vien", sub=SV_A)).status_code == 403
    assert _listed(client) == ["q-gv"]


@needs_enforce
def test_lecturer_can_still_delete_any_question(env):
    client, sync, flask = env
    client.post(f"/api/v1/questions?session={ROOM}", json=question("q-a"), headers=authed("sinh_vien", sub=SV_A))
    assert client.delete(f"/api/v1/questions/q-a?session={ROOM}", headers=authed("giang_vien")).status_code == 200
    assert _listed(client) == []


@needs_enforce
def test_mine_lists_only_own_questions_and_lecturer_gets_none(env):
    client, sync, flask = env
    client.post(f"/api/v1/questions?session={ROOM}", json=question("q-a"), headers=authed("sinh_vien", sub=SV_A))
    client.post(f"/api/v1/questions?session={ROOM}", json=question("q-b"), headers=authed("sinh_vien", sub=SV_B))
    assert _ids(client, SV_A) == ["q-a"] and _ids(client, SV_B) == ["q-b"]
    r = client.get(f"/api/v1/questions/mine?session={ROOM}", headers=authed("giang_vien"))
    assert r.json() == {"ids": []}


@needs_enforce
def test_ownership_survives_restart_via_flask_authors(env):
    """Sau khi ai-service khởi động lại, RAM không còn chủ sở hữu: tra lại từ DB (Flask) bằng email."""
    client, sync, flask = env
    client.post(f"/api/v1/questions?session={ROOM}", json=question("q-old"), headers=authed("sinh_vien", sub=SV_A))
    _qa_router._question_owners.clear()
    flask.responses[("GET", "/question-authors")] = (
        200, {"authors": {"q-old": {"name": "SV A", "email": SV_A}}}
    )
    assert _ids(client, SV_A) == ["q-old"]
    assert client.delete(f"/api/v1/questions/q-old?session={ROOM}", headers=authed("sinh_vien", sub=SV_B)).status_code == 403
    assert client.delete(f"/api/v1/questions/q-old?session={ROOM}", headers=authed("sinh_vien", sub=SV_A)).status_code == 200


@needs_enforce
def test_authors_endpoint_never_leaks_email_to_lecturer(env):
    client, sync, flask = env
    flask.responses[("GET", "/question-authors")] = (
        200, {"authors": {"q-1": {"name": "SV Test", "email": SV_A}}}
    )
    r = client.get(f"/api/v1/questions/authors?session={ROOM}", headers=authed("giang_vien"))
    assert r.json() == {"authors": {"q-1": {"name": "SV Test"}}} and SV_A not in r.text
