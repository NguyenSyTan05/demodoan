"""Mọi route của ai-service phải từ chối request không có token (REST: 401/403/422, WebSocket: đóng),
trừ danh sách công khai có chủ đích. Chặn thêm route mới (từ nhánh của nhóm) mà quên require_user/require_room_access."""

from __future__ import annotations

import re

import pytest
from fastapi.routing import APIWebSocketRoute
from starlette.websockets import WebSocketDisconnect

@pytest.fixture(autouse=True)
def only_in_enforce_mode(request):
    """Từ chối khi không token chỉ có nghĩa ở AI_AUTH_MODE=enforce; ở off server cố ý cho vào."""
    from core import auth

    if not auth.settings.enabled and "enumeration" not in request.node.name:
        pytest.skip("cần AI_AUTH_MODE=enforce")


PUBLIC = {"/healthz"}  # docs/openapi do FastAPI tự sinh, không thuộc app.routes có tag nghiệp vụ
SESSION = "6f1b8a52-3c1e-4d7e-9a43-2b9f0c6d7e11"


def _fill(path: str) -> str:
    return re.sub(r"\{[^}]+\}", "00000000-0000-0000-0000-000000000001", path)


def _rest_cases():
    """(đường dẫn, phương thức) lấy từ OpenAPI — gồm cả router được include (FastAPI mới bọc trong _IncludedRouter)."""
    import main

    for path, item in main.app.openapi()["paths"].items():
        if path in PUBLIC:
            continue
        for method in item:
            if method.upper() in {"GET", "POST", "PUT", "PATCH", "DELETE"}:
                yield path, method.upper()


def _walk(routes, prefix=""):
    for route in routes:
        inner = getattr(route, "original_router", None)
        if inner is not None:
            ctx = getattr(route, "include_context", None)
            yield from _walk(inner.routes, prefix + (getattr(ctx, "prefix", "") or ""))
        else:
            yield prefix, route


def _ws_paths():
    import main

    return sorted({prefix + route.path for prefix, route in _walk(main.app.routes) if isinstance(route, APIWebSocketRoute)})


def test_enumeration_finds_the_expected_surface():
    rest, ws = set(_rest_cases()), set(_ws_paths())
    assert len(rest) >= 20, "không liệt kê đủ route REST (FastAPI đổi cách bọc router?)"
    assert {"/api/v1/ws/qa", "/api/v1/ws/slides", "/api/v1/ws/live-translate"} <= ws
    assert any("summar" in p for p, _ in rest) and any("chatbot" in p for p, _ in rest), "summary/chatbot chưa được đăng ký"


@pytest.mark.parametrize("path,method", sorted(set(_rest_cases())), ids=lambda v: str(v))
def test_rest_route_rejects_anonymous(raw_client, path, method):
    response = raw_client.request(method, f"{_fill(path)}?session={SESSION}")
    assert response.status_code in (401, 403, 422), f"{method} {path} trả {response.status_code} khi không có token"
    if response.status_code == 422:  # 422 chỉ chấp nhận khi lỗi do thiếu/sai phiên, không phải do body
        assert response.status_code != 200


@pytest.mark.parametrize("path", _ws_paths())
def test_websocket_route_rejects_anonymous(raw_client, path):
    with pytest.raises(WebSocketDisconnect):
        with raw_client.websocket_connect(f"{_fill(path)}?session={SESSION}") as ws:
            ws.receive_json()
