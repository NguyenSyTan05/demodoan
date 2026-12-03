"""
main.py
=======
ClassBridge Backend — điểm vào mỏng: tạo FastAPI app, cấu hình CORS và gộp
router của từng cụm. KHÔNG viết endpoint trực tiếp ở đây — mỗi cụm tự định
nghĩa endpoint trong modules/<cụm>/router.py.

Chạy:  uvicorn main:app --reload --host 0.0.0.0 --port 8000

Tuỳ chọn (mặc định tắt): AI_FLASK_PROXY=1 bật cổng proxy chuyển các route REST của Flask
(/auth, /learning, /search, /notifications, /chatbot, /health, /ready) về FLASK_API_URL để chỉ cần
mở một Cloudflare Tunnel trên cổng 8000. /internal/* KHÔNG bao giờ được proxy.
"""

from __future__ import annotations

import logging
import os
import time

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from core.auth import require_user
from core.governor import governor
from core.lifespan import lifespan
from modules.live_translate.router import router as live_translate_router
from modules.qa.reply_events import router as reply_events_router
from modules.qa.room_audio import router as room_audio_router
from modules.qa.router import router as qa_router
from modules.question_clustering.router import router as question_clustering_router
from modules.rag_chatbot.router import router as rag_chatbot_router
from modules.session_kick import router as session_kick_router
from modules.room_media import router as room_media_router
from modules.slides.router import router as slides_router
from modules.summary.router import router as summary_router
from modules.translate.router import router as translate_router

# --- Cấu hình Logging ---
logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)

app = FastAPI(
    title="ClassBridge API",
    description="Hệ thống Hỗ trợ Tương tác Lớp học Song ngữ EMI thời gian thực",
    version="2.1.0",
    lifespan=lifespan,
)

# --- Cấu hình CORS để Frontend Next.js gọi được REST ---
# Danh sách origin lấy từ AI_ALLOWED_ORIGINS (phân tách bằng dấu phẩy), không dùng "*".
# (CORS không áp dụng cho WebSocket.)
DEFAULT_ALLOWED_ORIGINS = "http://localhost:4000,http://127.0.0.1:4000"
allowed_origins = [
    origin.strip().rstrip("/")
    for origin in os.getenv("AI_ALLOWED_ORIGINS", DEFAULT_ALLOWED_ORIGINS).split(",")
    if origin.strip()
]

# Origin phụ qua regex (mặc định TẮT, an toàn hơn bản của nhóm bật sẵn):
# AI_ALLOW_LAN_ORIGINS=1 cho localhost/mạng nội bộ; AI_ALLOW_CLOUD_PREVIEW_ORIGINS=1 cho *.vercel.app, *.trycloudflare.com.
_extra_patterns: list[str] = []
if os.getenv("AI_ALLOW_LAN_ORIGINS", "0").strip().lower() in ("1", "true", "yes"):
    _extra_patterns.append(
        r"localhost|127\.0\.0\.1|10\.\d{1,3}\.\d{1,3}\.\d{1,3}|"
        r"192\.168\.\d{1,3}\.\d{1,3}|172\.(1[6-9]|2\d|3[0-1])\.\d{1,3}\.\d{1,3}"
    )
if os.getenv("AI_ALLOW_CLOUD_PREVIEW_ORIGINS", "0").strip().lower() in ("1", "true", "yes"):
    _extra_patterns.append(r"[a-zA-Z0-9-]+(\.[a-zA-Z0-9-]+)*\.(vercel\.app|trycloudflare\.com)")
allow_origin_regex = rf"^https?://({'|'.join(_extra_patterns)})(:\d+)?$" if _extra_patterns else None

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_origin_regex=allow_origin_regex,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)



@app.middleware("http")
async def track_request_latency(request: Request, call_next):
    t0 = time.perf_counter()
    try:
        return await call_next(request)
    finally:
        governor.record_latency((time.perf_counter() - t0) * 1000.0)


# --- Gộp router của từng cụm ---
app.include_router(live_translate_router)
app.include_router(question_clustering_router)
app.include_router(qa_router)
app.include_router(reply_events_router)
app.include_router(room_audio_router)
app.include_router(room_media_router)
app.include_router(slides_router)
app.include_router(translate_router)
app.include_router(summary_router)
app.include_router(rag_chatbot_router)
app.include_router(session_kick_router)


@app.get("/healthz")
async def health():
    return {"status": "ok"}


@app.get("/api/v1/metrics", dependencies=[Depends(require_user)])
async def runtime_metrics(request: Request):
    batcher = getattr(request.app.state, "embedding_batcher", None)
    queue_depth = batcher.queue_depth if batcher is not None else 0
    fill = batcher.batch_fill_ratio if batcher is not None else 0.0
    snapshot = governor.snapshot(queue_depth=queue_depth, batch_fill_ratio=fill)
    rooms = getattr(request.app.state, "live_rooms", None)
    snapshot["live_translate"] = (
        rooms.metrics_snapshot()
        if rooms is not None
        else {
            "active_rooms": 0,
            "connected_websockets": 0,
            "audio_queue_dropped_total": 0,
            "stt_attempts_total": 0,
            "stt_accepted_total": 0,
            "stt_latency_ms": {"p50": 0.0, "p95": 0.0, "p99": 0.0},
        }
    )
    return snapshot


# ---------------------------------------------------------------------------
# Cổng proxy Flask (tuỳ chọn): AI_FLASK_PROXY=1
# ---------------------------------------------------------------------------
if os.getenv("AI_FLASK_PROXY", "0").strip().lower() in ("1", "true", "yes"):
    from core.flask_proxy import register_flask_proxy

    register_flask_proxy(app)
