"""Flask báo mời sinh viên ra khỏi buổi học -> ai-service đóng kết nối của đúng người đó (docs/KE_HOACH_KICK.md, Bước 3)."""

from __future__ import annotations

import time

import jwt
import pytest
from starlette.websockets import WebSocketDisconnect

from conftest import DEFAULT_TEST_SESSION, TEST_SECRET_KEY, make_token

SESSION = DEFAULT_TEST_SESSION
QA = f"/api/v1/ws/qa?session={SESSION}"
KICK = f"/internal/sessions/{SESSION}/kick"


@pytest.fixture(autouse=True)
def only_in_enforce_mode():
    from core import auth

    if not auth.settings.enabled:
        pytest.skip("cần AI_AUTH_MODE=enforce")


def service_token(**overrides) -> str:
    claims = {"sub": "flask", "role": "service", "type": "internal", "exp": int(time.time()) + 60}
    claims.update(overrides)
    return jwt.encode(claims, TEST_SECRET_KEY, algorithm="HS256")


def ws(client, role="sinh_vien", sub=None):
    return client.websocket_connect(
        QA, subprotocols=["classbridge.qa.v1", f"classbridge.bearer.{make_token(role, sub=sub)}"]
    )


@pytest.mark.parametrize("headers", [
    {},
    {"Authorization": "Bearer not-a-jwt"},
    {"Authorization": f"Bearer {make_token('giang_vien')}"},          # token người dùng, không phải dịch vụ
    {"Authorization": f"Bearer {service_token(role='giang_vien')}"},
    {"Authorization": f"Bearer {service_token(exp=int(time.time()) - 5)}"},
])
def test_kick_endpoint_requires_service_token(raw_client, headers):
    assert raw_client.post(KICK, json={"sub": "sv@example.com"}, headers=headers).status_code == 401


def test_kick_endpoint_rejects_bad_session(raw_client):
    r = raw_client.post("/internal/sessions/not-a-uuid/kick", json={"sub": "sv@example.com"},
                        headers={"Authorization": f"Bearer {service_token()}"})
    assert r.status_code == 422


def test_kick_closes_only_that_students_sockets(raw_client, fake_flask):
    with ws(raw_client, sub="sv@example.com") as kicked, ws(raw_client, sub="other@example.com") as other:
        assert kicked.receive_json()["type"] == "snapshot"
        assert other.receive_json()["type"] == "snapshot"

        r = raw_client.post(KICK, json={"sub": "SV@example.com"}, headers={"Authorization": f"Bearer {service_token()}"})
        assert r.status_code == 200 and r.json()["closed"] == 1

        with pytest.raises(WebSocketDisconnect) as closed:
            while True:
                kicked.receive_json()
        assert closed.value.code == 4003

        # người khác vẫn dùng được: gửi ping qua kết nối của họ không lỗi
        other.send_json({"type": "ping"})

    # kết nối lại: Flask trả session_kicked -> bị từ chối
    fake_flask.respond(SESSION, 403, {"code": "session_kicked"})
    with pytest.raises(WebSocketDisconnect):
        with ws(raw_client, sub="sv@example.com") as again:
            again.receive_json()


def test_kicked_code_passes_through_rest(raw_client, fake_flask):
    fake_flask.respond(SESSION, 403, {"code": "session_kicked"})
    r = raw_client.get(f"/api/v1/questions?session={SESSION}",
                       headers={"Authorization": f"Bearer {make_token('sinh_vien')}"})
    assert r.status_code == 403
    assert r.json()["detail"] == {"code": "session_kicked"}
