"""
flask_proxy.py (core)
=====================
Cổng proxy tuỳ chọn (AI_FLASK_PROXY=1): chuyển các route REST của Flask qua ai-service để chỉ cần
mở một Cloudflare Tunnel cho cổng 8000. Lấy từ bản tanDepZai, đã siết:

- Chỉ proxy các tiền tố trong PROXY_PREFIXES. `/internal/*` (token dịch vụ giữa hai backend) KHÔNG bao giờ được proxy.
- X-Forwarded-For chỉ lấy từ `CF-Connecting-IP`/`X-Forwarded-For` khi AI_TRUST_PROXY_HEADERS=1 (chỉ đặt khi
  ai-service CHỈ nhận request qua Cloudflare); ngược lại dùng IP kết nối thật, tránh giả IP để vượt giới hạn tốc độ.
- Mọi header Authorization đi nguyên vẹn; Flask vẫn là nơi kiểm JWT và vai trò.
"""

from __future__ import annotations

import os

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response

try:  # như core/auth.py: starlette mới dùng httpx2 (cùng API với httpx)
    import httpx2 as httpx
except ImportError:  # pragma: no cover
    import httpx  # type: ignore[no-redef]

PROXY_PREFIXES = ("auth", "giang-vien", "learning", "search", "notifications", "chatbot")
PROXY_METHODS = ["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"]

_HOP_BY_HOP = frozenset(
    {
        "connection", "keep-alive", "proxy-authenticate", "proxy-authorization", "te", "trailers",
        "transfer-encoding", "upgrade", "content-encoding", "content-length", "host",
    }
)


def _trust_proxy_headers() -> bool:
    return os.getenv("AI_TRUST_PROXY_HEADERS", "0").strip().lower() in ("1", "true", "yes")


def _client_ip(request: Request) -> str:
    if _trust_proxy_headers():
        forwarded = (request.headers.get("x-forwarded-for") or "").split(",")[0].strip()
        ip = request.headers.get("cf-connecting-ip") or forwarded
        if ip:
            return ip
    return request.client.host if request.client else ""


def _is_safe_path(target_path: str) -> bool:
    """Từ chối `..` (kể cả dạng %2e%2e đã được giải mã) và dấu gạch ngược: httpx chuẩn hoá `/auth/../internal` thành `/internal`,
    vượt qua cam kết "/internal không bao giờ được proxy"."""
    from urllib.parse import unquote

    decoded = unquote(unquote(target_path))
    parts = decoded.replace("\\", "/").split("/")
    return ".." not in parts and "." not in parts and "\x00" not in decoded


async def forward_to_flask(target_path: str, request: Request) -> Response:
    if not _is_safe_path(target_path):
        return JSONResponse(status_code=400, content={"message": "Đường dẫn không hợp lệ."})
    flask_base = os.getenv("FLASK_API_URL", "http://127.0.0.1:5000").rstrip("/")
    query = f"?{request.url.query}" if request.url.query else ""
    target_url = f"{flask_base}/{target_path.lstrip('/')}{query}"

    headers = {
        k: v
        for k, v in request.headers.items()
        if k.lower() not in _HOP_BY_HOP
        and not k.lower().startswith("origin")
        and k.lower() not in ("x-forwarded-for", "x-real-ip", "cf-connecting-ip")
    }
    ip = _client_ip(request)
    if ip:
        headers["X-Forwarded-For"] = ip
        headers["X-Real-IP"] = ip
    body = await request.body()

    client = getattr(request.app.state, "proxy_client", None)
    try:
        if client is not None:
            upstream = await client.request(method=request.method, url=target_url, headers=headers, content=body)
        else:
            async with httpx.AsyncClient(timeout=30.0) as tmp:
                upstream = await tmp.request(method=request.method, url=target_url, headers=headers, content=body)
    except httpx.TimeoutException:
        return JSONResponse(status_code=504, content={"message": "Backend Flask không phản hồi kịp thời (Gateway Timeout)."})
    except httpx.RequestError:
        return JSONResponse(status_code=502, content={"message": "Không thể kết nối tới Backend Flask (Bad Gateway)."})

    resp_headers = {
        k: v
        for k, v in upstream.headers.items()
        if k.lower() not in _HOP_BY_HOP and not k.lower().startswith("access-control-") and k.lower() != "vary"
    }
    return Response(
        content=upstream.content,
        status_code=upstream.status_code,
        headers=resp_headers,
        media_type=upstream.headers.get("content-type"),
    )


def register_flask_proxy(app: FastAPI) -> None:
    for prefix in PROXY_PREFIXES:
        def make(prefix: str):
            async def handler(request: Request, subpath: str = "") -> Response:
                return await forward_to_flask(f"{prefix}/{subpath}" if subpath else prefix, request)

            return handler

        handler = make(prefix)
        app.add_api_route(f"/{prefix}", handler, methods=PROXY_METHODS, include_in_schema=False)
        app.add_api_route(f"/{prefix}/{{subpath:path}}", handler, methods=PROXY_METHODS, include_in_schema=False)

    async def health(request: Request) -> Response:
        return await forward_to_flask("health", request)

    async def ready(request: Request) -> Response:
        return await forward_to_flask("ready", request)

    app.add_api_route("/health", health, methods=["GET"], include_in_schema=False)
    app.add_api_route("/ready", ready, methods=["GET"], include_in_schema=False)
