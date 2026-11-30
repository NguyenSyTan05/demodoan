"""
conftest.py
============
Shared pytest fixtures for be/tests/. Extracted from
test_semantic_aggregation.py so test_answers.py (and any future API test
module) can reuse the same stubbed-model TestClient without duplicating it.

[AUTH] Tests run in AI_AUTH_MODE=enforce by default (export AI_AUTH_MODE=off to
run the whole suite with auth disabled). The environment below is forced BEFORE
core.auth / main are imported:
  - SECRET_KEY : throwaway 32+ char test value (never the real one)
  - FLASK_API_URL : fake host; the Flask call is served by an in-process
    httpx MockTransport (``fake_flask`` fixture), the network is never used.
``api_client`` sends a valid lecturer token and, when auth is enabled, adds
``?session=<DEFAULT_TEST_SESSION>`` (a UUID, see ``sid``) to room routes that omit it (enforce mode rejects the
legacy default scope with 422), so existing test bodies stay unchanged.
"""

from __future__ import annotations

import os
import sys
import time
import types
import uuid
from urllib.parse import parse_qs, urlsplit

import numpy as np
import pytest

TEST_SECRET_KEY = "ai-service-test-secret-0123456789-abcdefghijklmnop"
FAKE_FLASK_URL = "http://flask.test"
_TEST_SESSION_NS = uuid.UUID("6f1b8a52-3c1e-4d7e-9a43-2b9f0c6d7e11")


def sid(name: str) -> str:
    """Deterministic UUID session id for a readable test name (enforce mode
    requires UUID session ids on room routes)."""
    return str(uuid.uuid5(_TEST_SESSION_NS, name))


DEFAULT_TEST_SESSION = sid("test-room")

os.environ["SECRET_KEY"] = TEST_SECRET_KEY
os.environ["FLASK_API_URL"] = FAKE_FLASK_URL
os.environ.setdefault("AI_AUTH_MODE", "enforce")
# Lưu bền qua Flask tắt mặc định trong test (test riêng của nó tự bật với fake Flask).
os.environ["AI_PERSIST_MODE"] = "off"

import jwt  # noqa: E402

from core import auth  # noqa: E402

auth.reload_settings()

_real_httpx = auth.httpx

# "student" is the legacy student role value Flask still accepts.
ROLE_TO_ACCESS = {"giang_vien": "lecturer", "sinh_vien": "student", "student": "student", "admin": "admin"}
ROLE_EMAIL = {"giang_vien": "gv@example.com", "sinh_vien": "sv@example.com", "student": "sv-legacy@example.com",
              "admin": "admin@example.com"}

# Routes guarded by require_room_access (need ?session= in enforce mode).
ROOM_PREFIXES = (
    "/api/v1/questions",
    "/api/v1/answers",
    "/api/v1/slides",
    "/api/v1/ws/qa",
    "/api/v1/ws/slides",
    "/api/v1/ws/live-translate",
)


# =====================================================================
# Tokens
# =====================================================================

def make_token(role: str = "giang_vien", sub: str | None = None, *, key: str = TEST_SECRET_KEY,
               algorithm: str = "HS256", ttl: int = 3600, **overrides) -> str:
    """HS256 token shaped like the ones flask-jwt-extended issues."""
    now = int(time.time())
    claims = {
        "sub": sub if sub is not None else ROLE_EMAIL.get(role, "user@example.com"),
        "role": role,
        "type": "access",
        "jti": str(uuid.uuid4()),
        "iat": now,
        "nbf": now,
        "exp": now + ttl,
    }
    claims.update(overrides)
    claims = {k: v for k, v in claims.items() if v is not None}
    return jwt.encode(claims, key, algorithm=algorithm)


@pytest.fixture()
def auth_off(monkeypatch):
    """Tắt xác thực cho test chỉ kiểm hành vi phòng/phụ đề (không phải test auth)."""
    monkeypatch.setenv("AI_AUTH_MODE", "off")
    auth.reload_settings()
    yield
    monkeypatch.delenv("AI_AUTH_MODE", raising=False)
    auth.reload_settings()


def ws_protocols(role: str = "giang_vien", **kwargs) -> list[str]:
    """Subprotocol mang token cho WebSocket (enforce)."""
    return ["classbridge.ws.v1", f"classbridge.bearer.{make_token(role, **kwargs)}"]


def bearer(role: str = "giang_vien", **kwargs) -> dict:
    return {"Authorization": "Bearer " + make_token(role, **kwargs)}


# =====================================================================
# Fake Flask (/auth/sessions/<id>/access)
# =====================================================================

class FakeFlask:
    """Answers ai-service's room-access call. Default: access derived from the
    token's role (lecturer/student/admin). Override per session with respond()."""

    def __init__(self) -> None:
        self.calls: list = []
        self.overrides: dict[str, tuple[int, object]] = {}
        self.default: tuple[int, object] | None = None
        self.error: Exception | None = None

    def respond(self, session: str | None, status: int, body: object = None) -> None:
        """session=None sets the response for every session."""
        if session is None:
            self.default = (status, body)
        else:
            self.overrides[session] = (status, body)

    def fail_with(self, exc: Exception) -> None:
        self.error = exc

    def handler(self, request):
        self.calls.append(request)
        if self.error is not None:
            raise self.error
        parts = request.url.path.strip("/").split("/")
        # auth / sessions / <id> / access
        session = parts[2] if len(parts) == 4 and parts[:2] == ["auth", "sessions"] else None
        spec = self.overrides.get(session) or self.default
        if spec is None:
            token = request.headers.get("authorization", "").removeprefix("Bearer ")
            claims = jwt.decode(token, options={"verify_signature": False})
            role = claims.get("role")
            spec = (200, {"session_id": session, "role": role, "access": ROLE_TO_ACCESS.get(role)})
        status, body = spec
        if isinstance(body, (bytes, str)):
            return _real_httpx.Response(status, content=body)
        return _real_httpx.Response(status, json=body)

    def session_calls(self) -> list[str]:
        return [r.url.path for r in self.calls]


@pytest.fixture(autouse=True)
def fake_flask(monkeypatch):
    auth.reload_settings()  # env may have been changed by the previous test; also clears cache
    fake = FakeFlask()
    transport = _real_httpx.MockTransport(fake.handler)

    def async_client(*args, **kwargs):
        kwargs["transport"] = transport
        return _real_httpx.AsyncClient(*args, **kwargs)

    monkeypatch.setattr(
        auth, "httpx",
        types.SimpleNamespace(AsyncClient=async_client, HTTPError=_real_httpx.HTTPError),
    )
    yield fake
    auth._access_cache.clear()


# =====================================================================
# Model stub + TestClients
# =====================================================================

class _StubSentenceTransformer:
    """[TEST DOUBLE] Stands in for the real multilingual model so API
    wiring can be tested without model-hub access. Returns deterministic
    pseudo-random unit-ish vectors seeded by text hash — NOT semantically
    meaningful, only shape/type-correct."""

    def __init__(self, model_name: str, device: str = "cpu"):
        self._dim = 384

    def get_sentence_embedding_dimension(self) -> int:
        return self._dim

    def encode(self, texts, batch_size=32, convert_to_numpy=True, show_progress_bar=False,
               normalize_embeddings=False):
        rng = np.random.default_rng(abs(hash(tuple(texts))) % (2**32))
        return rng.normal(size=(len(texts), self._dim)).astype(np.float32)


@pytest.fixture()
def stub_model_module(monkeypatch):
    fake_module = types.ModuleType("sentence_transformers")
    fake_module.SentenceTransformer = _StubSentenceTransformer
    monkeypatch.setitem(sys.modules, "sentence_transformers", fake_module)
    yield


def _has_header(headers, name: str) -> bool:
    if headers is None:
        return False
    keys = headers.keys() if hasattr(headers, "keys") else [k for k, _ in headers]
    return any(str(k).lower() == name for k in keys)


def _with_default_session(url):
    if not auth.settings.enabled:
        return url
    text = str(url)
    parts = urlsplit(text)
    if not parts.path.startswith(ROOM_PREFIXES):
        return url
    if "session" in parse_qs(parts.query, keep_blank_values=True):
        return url
    return text + ("&" if parts.query else "?") + "session=" + DEFAULT_TEST_SESSION


def _authed_client_class():
    from fastapi.testclient import TestClient

    class AuthedTestClient(TestClient):
        """Adds a lecturer token (and a default room in enforce mode) when the test
        did not set them itself."""

        default_role = "giang_vien"

        def request(self, method, url, **kwargs):
            headers = kwargs.get("headers")
            if not _has_header(headers, "authorization"):
                merged = dict(headers or {})
                merged.update(bearer(self.default_role))
                kwargs["headers"] = merged
            return super().request(method, _with_default_session(url), **kwargs)

        def websocket_connect(self, url, *args, **kwargs):
            if auth.settings.enabled and "subprotocols" not in kwargs and urlsplit(str(url)).path.startswith("/api/v1/ws/"):
                kwargs["subprotocols"] = ["classbridge.ws.v1", f"classbridge.bearer.{make_token(self.default_role)}"]
            return super().websocket_connect(_with_default_session(url), *args, **kwargs)

    return AuthedTestClient


@pytest.fixture()
def api_client(stub_model_module):
    import main
    with _authed_client_class()(main.app) as client:
        yield client


@pytest.fixture()
def raw_client(stub_model_module):
    """Plain TestClient: no token, no default session (for auth tests)."""
    from fastapi.testclient import TestClient
    import main
    with TestClient(main.app) as client:
        yield client


# =====================================================================
# Fake Flask /internal (lưu bền câu hỏi/trả lời/phụ đề) — core/flask_sync.py
# =====================================================================

class FakeInternalFlask:
    """Ghi lại mọi cuộc gọi /internal của ai-service. Cấu hình:
    - ``fail_next``: số cuộc gọi đầu trả HTTP ``fail_status`` (hoặc ném lỗi mạng nếu ``network_down``).
    - ``responses``: {(METHOD, path_suffix): (status, json)} cho GET nạp lại / ghi."""

    def __init__(self) -> None:
        self.calls: list[dict] = []
        self.fail_next = 0
        self.fail_status = 503
        self.network_down = False
        self.responses: dict[tuple[str, str], tuple[int, object]] = {}

    def handler(self, request):
        import json as _json

        body = _json.loads(request.content) if request.content else None
        claims = jwt.decode(
            request.headers.get("authorization", "").removeprefix("Bearer "),
            TEST_SECRET_KEY, algorithms=["HS256"],
        )
        self.calls.append({"method": request.method, "path": request.url.path, "json": body, "claims": claims,
                           "query": dict(request.url.params)})
        if self.network_down:
            raise _real_httpx.ConnectError("flask down")
        if self.fail_next > 0:
            self.fail_next -= 1
            return _real_httpx.Response(self.fail_status, json={"code": "boom"})
        for (method, suffix), (status, payload) in self.responses.items():
            if request.method == method and request.url.path.endswith(suffix):
                return _real_httpx.Response(status, json=payload)
        return _real_httpx.Response(200, json={"persisted": True})

    def writes(self) -> list[dict]:
        return [c for c in self.calls if c["method"] != "GET"]

    def reads(self) -> list[dict]:
        return [c for c in self.calls if c["method"] == "GET"]


@pytest.fixture()
def internal_flask():
    return FakeInternalFlask()


@pytest.fixture()
def make_sync(internal_flask):
    """FlaskSync bật sẵn, nói chuyện với FakeInternalFlask (không nghỉ giữa các lần thử)."""
    from core.flask_sync import FlaskSync

    def _make(**kwargs):
        return FlaskSync(
            base_url=FAKE_FLASK_URL, secret=TEST_SECRET_KEY,
            transport=_real_httpx.MockTransport(internal_flask.handler), backoff=(0.0, 0.0), **kwargs,
        )

    return _make
