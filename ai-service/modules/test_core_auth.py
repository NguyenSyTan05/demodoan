"""
Tests for core/auth.py (REST auth, phase 1): JWT verification, room access via
Flask (mocked with httpx MockTransport — see conftest.fake_flask), permission
table per route, cache, CORS, AI_AUTH_MODE=off and startup validation.

Every test here forces AI_AUTH_MODE=enforce unless it says otherwise, so the
file gives the same result when the suite runs with AI_AUTH_MODE=off.
"""

from __future__ import annotations

import base64
import json
from datetime import datetime, timezone

import pytest

from conftest import TEST_SECRET_KEY, bearer, make_token, sid
from core import auth

ROOM = sid("room-p")  # enforce mode only accepts UUID session ids
ROOM_Q = sid("room-q")


@pytest.fixture(autouse=True)
def enforce(fake_flask, monkeypatch):
    monkeypatch.setenv("AI_AUTH_MODE", "enforce")
    monkeypatch.setenv("SECRET_KEY", TEST_SECRET_KEY)
    auth.reload_settings()
    yield


def question(qid="q1"):
    return {"id": qid, "text": "What is a deadlock?", "timestamp": datetime.now(timezone.utc).isoformat()}


def answer(rid="r1"):
    return {"representative_id": rid, "representative_text": "q", "total_count": 1, "answer_text": "a"}


def hdr(token):
    return {"Authorization": "Bearer " + token}


def _b64(obj) -> str:
    raw = json.dumps(obj, separators=(",", ":")).encode()
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def alg_none_token(role="giang_vien"):
    import time
    payload = {"sub": "gv@example.com", "role": role, "type": "access", "jti": "x",
               "exp": int(time.time()) + 3600}
    return _b64({"alg": "none", "typ": "JWT"}) + "." + _b64(payload) + "."


# =====================================================================
# 401 — token problems (Flask must never be asked)
# =====================================================================

BAD_TOKENS = {
    "bad_signature": lambda: make_token("giang_vien", key="x" * 48),
    "expired": lambda: make_token("giang_vien", ttl=-60),
    "type_refresh": lambda: make_token("giang_vien", type="refresh"),
    "no_type": lambda: make_token("giang_vien", type=None),
    "unknown_role": lambda: make_token("hacker"),
    "no_role": lambda: make_token(None, sub="a@b.c"),
    "no_exp": lambda: make_token("giang_vien", exp=None),
    "no_sub": lambda: make_token("giang_vien", sub="", ),
    "alg_none": alg_none_token,
    "hs512": lambda: make_token("giang_vien", algorithm="HS512"),
    "garbage": lambda: "not.a.jwt",
}


@pytest.mark.parametrize("kind", sorted(BAD_TOKENS))
def test_bad_token_401_on_room_route(raw_client, fake_flask, kind):
    r = raw_client.get(f"/api/v1/answers?session={ROOM}", headers=hdr(BAD_TOKENS[kind]()))
    assert r.status_code == 401, (kind, r.text)
    assert r.headers.get("www-authenticate") == "Bearer"
    assert fake_flask.calls == []


@pytest.mark.parametrize("kind", ["bad_signature", "expired", "type_refresh", "unknown_role", "alg_none"])
@pytest.mark.parametrize("method,url,body", [
    ("POST", "/api/v1/translate", {"text": "   "}),
    ("POST", "/api/v1/questions/aggregate", {"questions": []}),
])
def test_bad_token_401_on_token_only_routes(raw_client, kind, method, url, body):
    r = raw_client.request(method, url, json=body, headers=hdr(BAD_TOKENS[kind]()))
    assert r.status_code == 401


@pytest.mark.parametrize("method,url,body", [
    ("GET", f"/api/v1/questions?session={ROOM}", None),
    ("POST", f"/api/v1/questions?session={ROOM}", question()),
    ("GET", f"/api/v1/answers?session={ROOM}", None),
    ("POST", f"/api/v1/answers?session={ROOM}", answer()),
    ("DELETE", f"/api/v1/answers/r1?session={ROOM}", None),
    ("DELETE", f"/api/v1/questions/q1?session={ROOM}", None),
    ("POST", f"/api/v1/slides/event?session={ROOM}", {"slide_number": 1}),
    ("GET", f"/api/v1/slides/engagement?session={ROOM}", None),
    ("GET", f"/api/v1/slides/state?session={ROOM}", None),
    ("GET", f"/api/v1/slides/file?session={ROOM}", None),
    ("POST", "/api/v1/translate", {"text": "   "}),
    ("POST", "/api/v1/questions/aggregate", {"questions": []}),
])
def test_no_token_401(raw_client, fake_flask, method, url, body):
    r = raw_client.request(method, url, json=body)
    assert r.status_code == 401
    assert fake_flask.calls == []


def test_non_bearer_scheme_401(raw_client):
    r = raw_client.get(f"/api/v1/answers?session={ROOM}", headers={"Authorization": "Basic dXNlcjpwYXNz"})
    assert r.status_code == 401


def test_healthz_is_public(raw_client):
    assert raw_client.get("/healthz").status_code == 200


# =====================================================================
# 422 — room routes need ?session= in enforce mode
# =====================================================================

@pytest.mark.parametrize("method,url,body", [
    ("GET", "/api/v1/questions", None),
    ("POST", "/api/v1/questions", question()),
    ("GET", "/api/v1/answers", None),
    ("POST", "/api/v1/answers", answer()),
    ("POST", "/api/v1/slides/event", {"slide_number": 1}),
    ("GET", "/api/v1/slides/state", None),
])
def test_missing_session_422(raw_client, fake_flask, method, url, body):
    r = raw_client.request(method, url, json=body, headers=bearer("giang_vien"))
    assert r.status_code == 422
    assert fake_flask.calls == []


def test_malformed_session_422(raw_client, fake_flask):
    r = raw_client.get("/api/v1/answers?session=../x", headers=bearer("giang_vien"))
    assert r.status_code == 422
    assert fake_flask.calls == []


# =====================================================================
# Permission table (Flask answers access from the token's role)
# =====================================================================

FORBIDDEN = [
    ("sinh_vien", "POST", "/api/v1/answers", answer()),
    ("sinh_vien", "DELETE", "/api/v1/answers/r1", None),
    ("sinh_vien", "POST", "/api/v1/slides/event", {"slide_number": 2}),
    ("sinh_vien", "POST", "/api/v1/slides/file", None),
    ("sinh_vien", "DELETE", "/api/v1/slides/file", None),
    ("admin", "DELETE", "/api/v1/slides/file", None),
    ("admin", "POST", "/api/v1/questions", question()),
    ("admin", "POST", "/api/v1/answers", answer()),
    ("admin", "POST", "/api/v1/slides/event", {"slide_number": 2}),
    ("admin", "DELETE", "/api/v1/questions/q1", None),
]


@pytest.mark.parametrize("role,method,path,body", FORBIDDEN)
def test_role_forbidden_403(raw_client, role, method, path, body):
    r = raw_client.request(method, f"{path}?session={ROOM}", json=body, headers=bearer(role))
    assert r.status_code == 403, r.text
    assert r.json()["detail"] == {"code": "role_forbidden"}


def test_lecturer_post_answer_200(raw_client):
    r = raw_client.post(f"/api/v1/answers?session={ROOM}", json=answer(), headers=bearer("giang_vien"))
    assert r.status_code == 200
    assert r.json()["representative_id"] == "r1"


@pytest.mark.parametrize("role", ["sinh_vien", "giang_vien"])
def test_student_and_lecturer_post_question_200(raw_client, role):
    r = raw_client.post(f"/api/v1/questions?session={ROOM}", json=question(), headers=bearer(role))
    assert r.status_code == 200


@pytest.mark.parametrize("role", ["sinh_vien", "giang_vien", "admin"])
@pytest.mark.parametrize("path", [
    "/api/v1/questions", "/api/v1/answers", "/api/v1/slides/engagement", "/api/v1/slides/state",
])
def test_member_gets_200(raw_client, role, path):
    r = raw_client.get(f"{path}?session={ROOM}", headers=bearer(role))
    assert r.status_code == 200, r.text


@pytest.mark.parametrize("role", ["sinh_vien", "admin"])
def test_member_can_download_slide_file(raw_client, role):
    pdf = b"%PDF-1.4\n% t\n"
    up = raw_client.post(f"/api/v1/slides/file?session={ROOM}", content=pdf,
                         headers={**bearer("giang_vien"), "Content-Type": "application/pdf"})
    assert up.status_code == 200
    got = raw_client.get(f"/api/v1/slides/file?session={ROOM}", headers=bearer(role))
    assert got.status_code == 200 and got.content == pdf


def test_slide_event_lecturer_only(raw_client):
    ok = raw_client.post(f"/api/v1/slides/event?session={ROOM}", json={"slide_number": 3},
                         headers=bearer("giang_vien"))
    assert ok.status_code == 200
    no = raw_client.post(f"/api/v1/slides/event?session={ROOM}", json={"slide_number": 3},
                         headers=bearer("sinh_vien"))
    assert no.status_code == 403


@pytest.mark.parametrize("role", ["sinh_vien", "giang_vien", "admin"])
def test_translate_any_token_passes_auth(raw_client, fake_flask, role):
    # empty text -> 422 from the handler, i.e. auth was passed (no model needed)
    r = raw_client.post("/api/v1/translate", json={"text": "   "}, headers=bearer(role))
    assert r.status_code == 422
    assert fake_flask.calls == []  # token-only route, no room check


@pytest.mark.parametrize("role", ["sinh_vien", "giang_vien", "admin"])
def test_aggregate_any_token_200(raw_client, fake_flask, role):
    r = raw_client.post("/api/v1/questions/aggregate", json={"questions": []}, headers=bearer(role))
    assert r.status_code == 200
    assert fake_flask.calls == []


def test_flask_receives_same_bearer_and_quoted_session(raw_client, fake_flask):
    token = make_token("sinh_vien")
    raw_client.get(f"/api/v1/answers?session={ROOM}", headers=hdr(token))
    assert len(fake_flask.calls) == 1
    req = fake_flask.calls[0]
    assert str(req.url) == f"http://flask.test/auth/sessions/{ROOM}/access"
    assert req.headers["authorization"] == "Bearer " + token


# =====================================================================
# Flask answers -> ai-service status
# =====================================================================

def test_flask_403_maps_to_403(raw_client, fake_flask):
    fake_flask.respond(ROOM, 403, {"code": "session_forbidden"})
    r = raw_client.get(f"/api/v1/answers?session={ROOM}", headers=bearer("sinh_vien"))
    assert r.status_code == 403
    assert r.json()["detail"] == {"code": "session_forbidden"}


def test_flask_404_maps_to_404(raw_client, fake_flask):
    fake_flask.respond(ROOM, 404, {"code": "session_not_found"})
    r = raw_client.get(f"/api/v1/answers?session={ROOM}", headers=bearer("sinh_vien"))
    assert r.status_code == 404
    assert r.json()["detail"] == {"code": "session_not_found"}


def test_flask_401_maps_to_401(raw_client, fake_flask):
    fake_flask.respond(ROOM, 401, {"msg": "Token has been revoked"})
    r = raw_client.get(f"/api/v1/answers?session={ROOM}", headers=bearer("sinh_vien"))
    assert r.status_code == 401


def test_flask_down_maps_to_503(raw_client, fake_flask):
    from conftest import _real_httpx
    fake_flask.fail_with(_real_httpx.ConnectError("connection refused"))
    r = raw_client.get(f"/api/v1/answers?session={ROOM}", headers=bearer("sinh_vien"))
    assert r.status_code == 503


def test_flask_timeout_maps_to_503(raw_client, fake_flask):
    from conftest import _real_httpx
    fake_flask.fail_with(_real_httpx.ReadTimeout("slow"))
    r = raw_client.post(f"/api/v1/answers?session={ROOM}", json=answer(), headers=bearer("giang_vien"))
    assert r.status_code == 503


@pytest.mark.parametrize("status,body", [
    (500, {"error": "x"}),
    (503, {"code": "session_access_unavailable"}),
    (200, {"access": "superuser"}),
    (200, "not json"),
    (200, ["lecturer"]),
])
def test_unexpected_flask_answer_503(raw_client, fake_flask, status, body):
    fake_flask.respond(ROOM, status, body)
    r = raw_client.get(f"/api/v1/answers?session={ROOM}", headers=bearer("sinh_vien"))
    assert r.status_code == 503


def test_outage_is_not_cached(raw_client, fake_flask):
    token = make_token("sinh_vien")
    fake_flask.respond(ROOM, 500, {})
    assert raw_client.get(f"/api/v1/answers?session={ROOM}", headers=hdr(token)).status_code == 503
    fake_flask.overrides.clear()
    assert raw_client.get(f"/api/v1/answers?session={ROOM}", headers=hdr(token)).status_code == 200
    assert len(fake_flask.calls) == 2


# =====================================================================
# Cache
# =====================================================================

def test_cache_hit_avoids_second_flask_call(raw_client, fake_flask):
    token = make_token("sinh_vien")
    for _ in range(3):
        assert raw_client.get(f"/api/v1/answers?session={ROOM}", headers=hdr(token)).status_code == 200
    raw_client.get(f"/api/v1/questions?session={ROOM}", headers=hdr(token))
    assert len(fake_flask.calls) == 1


def test_cache_is_per_session_and_per_token(raw_client, fake_flask):
    t1, t2 = make_token("sinh_vien"), make_token("sinh_vien")  # different jti
    raw_client.get(f"/api/v1/answers?session={ROOM}", headers=hdr(t1))
    raw_client.get(f"/api/v1/answers?session={ROOM_Q}", headers=hdr(t1))
    raw_client.get(f"/api/v1/answers?session={ROOM}", headers=hdr(t2))
    assert len(fake_flask.calls) == 3


def test_negative_result_cached(raw_client, fake_flask):
    token = make_token("sinh_vien")
    fake_flask.respond(ROOM, 403, {"code": "session_forbidden"})
    assert raw_client.get(f"/api/v1/answers?session={ROOM}", headers=hdr(token)).status_code == 403
    fake_flask.overrides.clear()  # Flask would now allow, but the 403 is cached briefly
    assert raw_client.get(f"/api/v1/answers?session={ROOM}", headers=hdr(token)).status_code == 403
    assert len(fake_flask.calls) == 1


def test_cached_role_forbidden_still_enforced(raw_client, fake_flask):
    token = make_token("sinh_vien")
    assert raw_client.get(f"/api/v1/answers?session={ROOM}", headers=hdr(token)).status_code == 200
    r = raw_client.post(f"/api/v1/answers?session={ROOM}", json=answer(), headers=hdr(token))
    assert r.status_code == 403
    assert len(fake_flask.calls) == 1


# =====================================================================
# CORS
# =====================================================================

def _preflight(client, origin):
    return client.options(
        f"/api/v1/answers?session={ROOM}",
        headers={"Origin": origin, "Access-Control-Request-Method": "POST",
                 "Access-Control-Request-Headers": "authorization,content-type"},
    )


def test_cors_allows_frontend_origin(raw_client):
    r = _preflight(raw_client, "http://localhost:4000")
    assert r.status_code == 200
    assert r.headers["access-control-allow-origin"] == "http://localhost:4000"
    assert "authorization" in r.headers["access-control-allow-headers"].lower()


@pytest.mark.parametrize("origin", ["http://evil.example", "http://localhost:3000", "null"])
def test_cors_rejects_other_origins(raw_client, origin):
    r = _preflight(raw_client, origin)
    assert r.headers.get("access-control-allow-origin") != origin
    assert "access-control-allow-origin" not in r.headers
    simple = raw_client.get("/healthz", headers={"Origin": origin})
    assert "access-control-allow-origin" not in simple.headers


# =====================================================================
# AI_AUTH_MODE=off
# =====================================================================

def test_off_mode_bypasses_all_checks(raw_client, fake_flask, monkeypatch):
    monkeypatch.setenv("AI_AUTH_MODE", "off")
    auth.reload_settings()
    assert raw_client.post("/api/v1/answers", json=answer("off1")).status_code == 200  # no token, no session
    assert raw_client.get("/api/v1/answers").status_code == 200
    assert raw_client.post("/api/v1/slides/event?session=x", json={"slide_number": 1}).status_code == 200
    assert raw_client.post("/api/v1/questions/aggregate", json={"questions": []},
                           headers=hdr("garbage")).status_code == 200
    assert fake_flask.calls == []
    raw_client.delete("/api/v1/answers/off1")


# =====================================================================
# Startup validation
# =====================================================================

@pytest.mark.parametrize("env", [
    {"AI_AUTH_MODE": "enforce", "SECRET_KEY": "short-key"},
    {"AI_AUTH_MODE": "enforce", "SECRET_KEY": "x" * 31},
    {"AI_AUTH_MODE": "enforce", "SECRET_KEY": ""},
    {"AI_AUTH_MODE": "maybe", "SECRET_KEY": TEST_SECRET_KEY},
])
def test_startup_fails_with_bad_config(stub_model_module, monkeypatch, env):
    from fastapi.testclient import TestClient
    import main
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    auth.reload_settings()
    with pytest.raises(RuntimeError):
        with TestClient(main.app):
            pass


def test_validate_settings_accepts_32_char_key(monkeypatch):
    monkeypatch.setenv("SECRET_KEY", "k" * 32)
    auth.reload_settings()
    auth.validate_settings()  # no raise


def test_validate_settings_off_mode_allows_missing_key(monkeypatch):
    monkeypatch.setenv("AI_AUTH_MODE", "off")
    monkeypatch.delenv("SECRET_KEY", raising=False)
    auth.reload_settings()
    auth.validate_settings()  # only a warning


# =====================================================================
# Session id must be a UUID (enforce mode)
# =====================================================================
# Flask: GET /auth/sessions/abc/access -> 400 {"code": "invalid_session_id"}.
# ai-service rejects non-UUID ids itself with 422 and never asks Flask; if Flask
# still answers 400 for a UUID-shaped id it is mapped to 422 (client error), not 503.

@pytest.mark.parametrize("bad", ["abc", "test-room", "11111111-aaaa", "room_1", "0" * 31])
def test_non_uuid_session_422_without_flask_call(raw_client, fake_flask, bad):
    for _ in range(2):
        r = raw_client.get(f"/api/v1/answers?session={bad}", headers=bearer("sinh_vien"))
        assert r.status_code == 422, (bad, r.text)
        assert r.json()["detail"] == "Invalid session id"
    assert fake_flask.calls == []


@pytest.mark.parametrize("method,url,body", [
    ("POST", "/api/v1/questions?session=abc", question()),
    ("POST", "/api/v1/answers?session=abc", answer()),
    ("POST", "/api/v1/slides/event?session=abc", {"slide_number": 1}),
    ("GET", "/api/v1/slides/file?session=abc", None),
])
def test_non_uuid_session_422_on_every_room_route(raw_client, fake_flask, method, url, body):
    r = raw_client.request(method, url, json=body, headers=bearer("giang_vien"))
    assert r.status_code == 422, r.text
    assert fake_flask.calls == []


def test_uuid_session_flask_400_maps_to_422(raw_client, fake_flask):
    fake_flask.respond(ROOM, 400, {"code": "invalid_session_id"})
    r = raw_client.get(f"/api/v1/answers?session={ROOM}", headers=bearer("sinh_vien"))
    assert r.status_code == 422, r.text
    assert r.json()["detail"] == "Invalid session id"
    assert len(fake_flask.calls) == 1


# =====================================================================
# Closed sessions (Flask 403 session_closed) and 403 code pass-through
# =====================================================================

def test_flask_session_closed_passed_through_and_cached(raw_client, fake_flask):
    token = make_token("sinh_vien")
    fake_flask.respond(ROOM, 403, {"code": "session_closed"})
    r = raw_client.get(f"/api/v1/answers?session={ROOM}", headers=hdr(token))
    assert r.status_code == 403
    assert r.json()["detail"] == {"code": "session_closed"}
    # Flask would now allow, but the denial is cached (NEGATIVE_CACHE_TTL_S) -> no second call
    fake_flask.overrides.clear()
    r2 = raw_client.post(f"/api/v1/questions?session={ROOM}", json=question(), headers=hdr(token))
    assert r2.status_code == 403
    assert r2.json()["detail"] == {"code": "session_closed"}
    assert len(fake_flask.calls) == 1


def test_session_closed_cache_expires(raw_client, fake_flask, monkeypatch):
    token = make_token("giang_vien")
    fake_flask.respond(ROOM, 403, {"code": "session_closed"})
    assert raw_client.get(f"/api/v1/answers?session={ROOM}", headers=hdr(token)).status_code == 403
    fake_flask.overrides.clear()
    import time as _time
    import types as _types
    # patch only core.auth's view of the clock (not the global time module used by the event loop)
    monkeypatch.setattr(auth, "time", _types.SimpleNamespace(
        time=_time.time, monotonic=lambda: _time.monotonic() + auth.NEGATIVE_CACHE_TTL_S + 1))
    assert raw_client.get(f"/api/v1/answers?session={ROOM}", headers=hdr(token)).status_code == 200
    assert len(fake_flask.calls) == 2


def test_session_closed_cache_is_per_token(raw_client, fake_flask):
    fake_flask.respond(ROOM, 403, {"code": "session_closed"})
    assert raw_client.get(f"/api/v1/answers?session={ROOM}", headers=bearer("sinh_vien")).status_code == 403
    assert raw_client.get(f"/api/v1/answers?session={ROOM}", headers=bearer("sinh_vien")).status_code == 403
    assert len(fake_flask.calls) == 2  # different jti -> separate cache entries


@pytest.mark.parametrize("body", [
    {"code": "something_else"},
    {"code": "role_forbidden"},
    {"msg": "no code"},
    "not json",
    ["session_closed"],
])
def test_flask_403_unknown_code_becomes_session_forbidden(raw_client, fake_flask, body):
    fake_flask.respond(ROOM, 403, body)
    r = raw_client.get(f"/api/v1/answers?session={ROOM}", headers=bearer("sinh_vien"))
    assert r.status_code == 403
    assert r.json()["detail"] == {"code": "session_forbidden"}


# =====================================================================
# Legacy "student" role token (Flask still accepts it)
# =====================================================================

def test_legacy_student_token_room_access_decided_by_flask(raw_client, fake_flask):
    token = make_token("student")
    # fake Flask maps role "student" -> access "student"
    assert raw_client.get(f"/api/v1/answers?session={ROOM}", headers=hdr(token)).status_code == 200
    assert raw_client.post(f"/api/v1/questions?session={ROOM}", json=question("legacy-q"),
                           headers=hdr(token)).status_code == 200
    r = raw_client.post(f"/api/v1/answers?session={ROOM}", json=answer(), headers=hdr(token))
    assert r.status_code == 403
    assert r.json()["detail"] == {"code": "role_forbidden"}
    assert len(fake_flask.calls) == 1
    assert fake_flask.calls[0].headers["authorization"] == "Bearer " + token


def test_legacy_student_token_denied_when_flask_denies(raw_client, fake_flask):
    fake_flask.respond(ROOM, 403, {"code": "session_forbidden"})
    r = raw_client.get(f"/api/v1/answers?session={ROOM}", headers=bearer("student"))
    assert r.status_code == 403
    assert r.json()["detail"] == {"code": "session_forbidden"}


def test_legacy_student_token_passes_token_only_route(raw_client, fake_flask):
    r = raw_client.post("/api/v1/questions/aggregate", json={"questions": []}, headers=bearer("student"))
    assert r.status_code == 200
    assert fake_flask.calls == []


# =====================================================================
# Non-canonical UUID spellings
# =====================================================================
# uuid.UUID() also accepts upper-case and hyphen-less spellings, and Flask normalises
# them (str(UUID(x))) so it grants access, but ai-service keys room data by the raw
# string. One Flask session therefore maps to many ai-service rooms; an authorised
# member can create many aliases and push other rooms out of the SessionScoped LRU
# (MAX_SESSIONS=200).

@pytest.mark.xfail(strict=True, reason="BUG (coder): core/auth.require_room_access passes the raw "
                                       "session string through; non-canonical UUID spellings are "
                                       "separate rooms (should be normalised or rejected)")
@pytest.mark.parametrize("alias", [ROOM.upper(), ROOM.replace("-", "")])
def test_non_canonical_uuid_is_same_room(raw_client, fake_flask, alias):
    assert raw_client.post(f"/api/v1/answers?session={ROOM}", json=answer("canon"),
                           headers=bearer("giang_vien")).status_code == 200
    r = raw_client.get(f"/api/v1/answers?session={alias}", headers=bearer("sinh_vien"))
    try:
        assert r.status_code == 422 or [a["representative_id"] for a in r.json()["answers"]] == ["canon"]
    finally:
        raw_client.delete(f"/api/v1/answers/canon?session={ROOM}", headers=bearer("giang_vien"))


# ---------------------------------------------------------------- allow_closed (tóm tắt/chatbot sau buổi học)

def test_allow_closed_sends_flag_to_flask_and_is_cached_separately(fake_flask):
    import asyncio

    from conftest import DEFAULT_TEST_SESSION, make_token

    user = auth.verify_token(make_token("sinh_vien"))
    asyncio.run(auth.get_room_access(user, DEFAULT_TEST_SESSION))
    asyncio.run(auth.get_room_access(user, DEFAULT_TEST_SESSION, allow_closed=True))
    queries = [r.url.query.decode() for r in fake_flask.calls]
    assert queries == ["", "allow_closed=1"]  # hai khoá cache khác nhau: không dùng chung kết quả
    asyncio.run(auth.get_room_access(user, DEFAULT_TEST_SESSION, allow_closed=True))
    assert len(fake_flask.calls) == 2  # lần lặp lại lấy từ cache


def test_student_cannot_delete_someone_elses_question(raw_client):
    """Sinh viên chỉ xóa được câu hỏi của chính mình; câu của người khác -> 403 not_question_owner."""
    # id riêng, không dùng "q1": các test khác tạo q1 cho chính sinh viên này trong cùng phòng nên bộ nhớ chủ sở hữu dùng chung giữa các test
    r = raw_client.request("DELETE", f"/api/v1/questions/question-of-another-student?session={ROOM}", headers=bearer("sinh_vien"))
    assert r.status_code == 403, r.text
    assert r.json()["detail"] == {"code": "not_question_owner"}

