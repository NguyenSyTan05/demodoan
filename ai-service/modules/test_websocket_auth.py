"""Xác thực WebSocket: token qua subprotocol `classbridge.bearer.<jwt>` + quyền phòng từ Flask.

Vai trò giảng viên của live-translate lấy từ quyền phòng, không tin `?role=`.
"""

from __future__ import annotations

import pytest
from starlette.websockets import WebSocketDisconnect

from conftest import DEFAULT_TEST_SESSION, make_token

PROTOCOL = "classbridge.ws.v1"


def protocols(role: str = "giang_vien", **kwargs) -> list[str]:
    return [PROTOCOL, f"classbridge.bearer.{make_token(role, **kwargs)}"]


@pytest.fixture(autouse=True)
def only_in_enforce_mode(request):
    """Các test từ chối truy cập chỉ có nghĩa khi AI_AUTH_MODE=enforce; ở off server cố ý cho vào."""
    from core import auth

    if not auth.settings.enabled and "auth_mode_off" not in request.node.name:
        pytest.skip("cần AI_AUTH_MODE=enforce")


@pytest.fixture(autouse=True)
def stub_heavy_model_load(monkeypatch):
    from core.ai import ai_service
    from modules.live_translate.speech_engine import WhisperEngine

    monkeypatch.setattr(ai_service, "load_models", lambda *args, **kwargs: None)
    monkeypatch.setattr(WhisperEngine, "load", lambda self, *a, **k: None)


def _rejected(client, url, **kwargs):
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect(url, **kwargs) as ws:
            ws.receive_json()


SESSION = DEFAULT_TEST_SESSION
QA = f"/api/v1/ws/qa?session={SESSION}"
SLIDES = f"/api/v1/ws/slides?session={SESSION}"
LIVE_VIEWER = f"/api/v1/ws/live-translate?session={SESSION}&role=viewer"
LIVE_LECTURER = f"/api/v1/ws/live-translate?session={SESSION}&role=lecturer&fmt=pcm16"


@pytest.mark.parametrize("url", [QA, SLIDES, LIVE_VIEWER, LIVE_LECTURER])
def test_ws_without_token_is_rejected(raw_client, url):
    _rejected(raw_client, url, subprotocols=[PROTOCOL])


@pytest.mark.parametrize("url", [QA, SLIDES, LIVE_VIEWER])
def test_ws_with_garbage_token_is_rejected(raw_client, url):
    _rejected(raw_client, url, subprotocols=[PROTOCOL, "classbridge.bearer.not-a-jwt"])


def test_ws_with_expired_token_is_rejected(raw_client):
    _rejected(raw_client, QA, subprotocols=protocols(ttl=-60))


def test_ws_token_in_query_string_is_not_accepted(raw_client):
    _rejected(raw_client, f"{QA}&token={make_token('giang_vien')}", subprotocols=[PROTOCOL])


@pytest.mark.parametrize("url", [QA, SLIDES, LIVE_VIEWER])
def test_ws_nonmember_is_rejected(raw_client, fake_flask, url):
    fake_flask.respond(SESSION, 403, {"code": "session_forbidden"})
    _rejected(raw_client, url, subprotocols=protocols("sinh_vien"))


def test_ws_closed_session_is_rejected(raw_client, fake_flask):
    fake_flask.respond(SESSION, 403, {"code": "session_closed"})
    _rejected(raw_client, QA, subprotocols=protocols("sinh_vien"))


def test_ws_flask_down_is_rejected(raw_client, fake_flask):
    from conftest import _real_httpx

    fake_flask.fail_with(_real_httpx.ConnectError("down"))
    _rejected(raw_client, QA, subprotocols=protocols())


def test_ws_non_uuid_session_is_rejected(raw_client):
    _rejected(raw_client, "/api/v1/ws/qa?session=not-a-uuid", subprotocols=protocols())


def test_qa_ws_accepts_member_and_selects_protocol(raw_client):
    with raw_client.websocket_connect(QA, subprotocols=protocols("sinh_vien")) as ws:
        assert ws.accepted_subprotocol == PROTOCOL
        assert ws.receive_json()["type"] == "snapshot"


def test_slides_ws_accepts_member(raw_client):
    with raw_client.websocket_connect(SLIDES, subprotocols=protocols("sinh_vien")) as ws:
        assert ws.receive_json() is not None


def test_live_translate_rejects_student_claiming_lecturer_role(raw_client):
    _rejected(raw_client, LIVE_LECTURER, subprotocols=protocols("sinh_vien"))


def test_live_translate_rejects_lecturer_role_without_role_param_for_student_default(raw_client):
    # Không có `session` thì phạm vi mặc định là giảng viên — enforce không còn cho phép.
    _rejected(raw_client, "/api/v1/ws/live-translate", subprotocols=protocols("sinh_vien"))


def test_live_translate_accepts_student_viewer(raw_client):
    with raw_client.websocket_connect(LIVE_VIEWER, subprotocols=protocols("sinh_vien")) as ws:
        ws.send_json({"action": "ping"})
        assert ws.receive_json() == {"type": "pong"}


def test_live_translate_accepts_room_lecturer(raw_client):
    with raw_client.websocket_connect(LIVE_LECTURER, subprotocols=protocols("giang_vien")) as ws:
        ws.send_json({"action": "ping"})
        assert ws.receive_json() == {"type": "pong"}


def test_live_translate_admin_cannot_stream_audio(raw_client):
    _rejected(raw_client, LIVE_LECTURER, subprotocols=protocols("admin"))


def test_auth_mode_off_keeps_legacy_ws(raw_client, monkeypatch):
    from core import auth

    monkeypatch.setenv("AI_AUTH_MODE", "off")
    auth.reload_settings()
    with raw_client.websocket_connect("/api/v1/ws/qa") as ws:
        assert ws.receive_json()["type"] == "snapshot"
