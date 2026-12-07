"""
router.py (modules/slides)
============================
Slide Engagement Diagram. Giảng viên tự upload PDF (SlideViewer.tsx) và
điều hướng slide trong app — mỗi lần chuyển slide là một sự kiện CHẮC CHẮN
(đổi số trang), không cần computer vision/AI để "đoán" đổi slide qua
screen share.

Phụ thuộc chéo cụm (có chủ đích): slide_engagement đọc QuestionStore của
cụm qa (qua app.state) để đối chiếu timestamp câu hỏi với timestamp slide.
"""

from __future__ import annotations

from datetime import datetime, timezone

from urllib.parse import quote, unquote

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, WebSocket, WebSocketDisconnect

from core.auth import ANY_MEMBER, LECTURER_ONLY, authenticate_ws, require_room_access, ws_accept_protocol
from core.session_scope import normalize_session, session_param
from modules.qa.qa_broadcast import QAConnectionManager
from modules.slides.deck_store import MAX_PDF_BYTES, SlideDeck, sanitize_strokes

from modules.qa.question_store import QuestionStore
from modules.slides.schema import (
    PenRequest,
    ScreenPenRequest,
    SlideEngagementResponse,
    SlideEventOutput,
    SlideEventRequest,
)
from modules.slides.slide_store import (
    SlideEventRecord,
    SlideEventStore,
    compute_engagement,
)

router = APIRouter()


@router.post(
    "/api/v1/slides/event",
    response_model=SlideEventOutput,
    dependencies=[Depends(require_room_access(LECTURER_ONLY))],
)
async def record_slide_event(
    payload: SlideEventRequest, request: Request, session: str = Depends(session_param)
):
    """Giảng viên gọi mỗi khi chuyển slide trong SlideViewer."""
    store: SlideEventStore = request.app.state.slide_stores.get(session)
    record = SlideEventRecord(
        slide_number=payload.slide_number,
        started_at=datetime.now(timezone.utc).isoformat(),
    )
    store.add(record)

    # [CHIA SẺ SLIDE] sinh viên theo số trang giảng viên đang mở
    deck: SlideDeck = request.app.state.slide_decks.get(session)
    deck.set_page(payload.slide_number)
    manager: QAConnectionManager = request.app.state.slide_manager
    await manager.broadcast({"type": "page", "page": deck.page, "pen": deck.pen_for(deck.page)}, session)
    return SlideEventOutput(**record.__dict__)


@router.post("/api/v1/slides/pen", dependencies=[Depends(require_room_access(LECTURER_ONLY))])
async def set_slide_pen(payload: PenRequest, request: Request, session: str = Depends(session_param)):
    """Giảng viên gửi toàn bộ nét bút của MỘT trang (danh sách rỗng = xóa nét). Sinh viên chỉ xem.
    Dữ liệu bị kiểm tra chặt (màu cho phép, tọa độ số trong khung, giới hạn số nét/điểm)."""
    strokes = sanitize_strokes(payload.strokes)
    if strokes is None:
        raise HTTPException(status_code=422, detail="Nét bút không hợp lệ")
    deck: SlideDeck = request.app.state.slide_decks.get(session)
    if not deck.set_pen(payload.page, strokes):
        raise HTTPException(status_code=413, detail="Quá nhiều trang có nét bút")
    manager: QAConnectionManager = request.app.state.slide_manager
    await manager.broadcast({"type": "pen", "page": payload.page, "strokes": deck.pen_for(payload.page)}, session)
    return {"page": payload.page, "strokes": len(strokes)}


def _screen_pen_message(app, session: str) -> dict:
    """Nét bút trên màn hình chia sẻ hiện tại; rỗng nếu không có chia sẻ màn hình hoặc đã sang lần chia sẻ khác."""
    stage = getattr(app.state, "media_stages", {}).get(session)
    share = stage.share_id if stage and stage.kind == "screen" and stage.presenter else ""
    deck: SlideDeck = app.state.slide_decks.get(session)
    return {"type": "screen_pen", "share": share, "strokes": deck.screen_pen_for(share)}


@router.post("/api/v1/slides/screen-pen", dependencies=[Depends(require_room_access(LECTURER_ONLY))])
async def set_screen_pen(payload: ScreenPenRequest, request: Request, session: str = Depends(session_param)):
    """Giảng viên vẽ lên MÀN HÌNH ĐANG CHIA SẺ (không phải slide). Gửi toàn bộ nét; rỗng = xóa.
    Nét gắn với đúng lần chia sẻ hiện tại nên tự mất khi dừng hoặc bắt đầu chia sẻ khác."""
    strokes = sanitize_strokes(payload.strokes)
    if strokes is None:
        raise HTTPException(status_code=422, detail="Nét bút không hợp lệ")
    message = _screen_pen_message(request.app, session)
    if not message["share"]:
        raise HTTPException(status_code=409, detail="Không có màn hình đang chia sẻ")
    deck: SlideDeck = request.app.state.slide_decks.get(session)
    deck.set_screen_pen(message["share"], strokes)
    message["strokes"] = strokes
    manager: QAConnectionManager = request.app.state.slide_manager
    await manager.broadcast(message, session)
    return {"strokes": len(strokes)}


@router.get("/api/v1/slides/screen-pen", dependencies=[Depends(require_room_access(ANY_MEMBER))])
async def get_screen_pen(request: Request, session: str = Depends(session_param)):
    return _screen_pen_message(request.app, session)


@router.get(
    "/api/v1/slides/engagement",
    response_model=SlideEngagementResponse,
    dependencies=[Depends(require_room_access(ANY_MEMBER))],
)
async def slide_engagement(request: Request, session: str = Depends(session_param)):
    """Đối chiếu timestamp câu hỏi với timestamp chuyển slide để tính số
    câu hỏi phát sinh trong lúc mỗi slide đang hiển thị — thuần tính toán
    (sort + bucket), không dùng AI (xem compute_engagement trong
    slide_store.py)."""
    slide_store: SlideEventStore = request.app.state.slide_stores.get(session)
    question_store: QuestionStore = request.app.state.question_stores.get(session)

    events = slide_store.list_all()
    question_timestamps = [q.timestamp for q in question_store.list_all()]

    slides = compute_engagement(events, question_timestamps)
    return SlideEngagementResponse(slides=slides)


# =====================================================================
# Chia sẻ file slide (PDF) cho sinh viên
# =====================================================================
# Giảng viên upload PDF (thân yêu cầu là chính file, Content-Type application/pdf) -> lưu
# theo phiên -> phát "state" cho mọi sinh viên đang nghe /ws/slides. Sinh viên tải file qua
# GET /slides/file rồi theo số trang ("page") giảng viên đang mở.
# Chỉ giảng viên của phiên upload được (core/auth.py); thành viên phiên mới tải được.

@router.post("/api/v1/slides/file", dependencies=[Depends(require_room_access(LECTURER_ONLY))])
async def upload_slide_file(request: Request, session: str = Depends(session_param)):
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > MAX_PDF_BYTES:
        raise HTTPException(status_code=413, detail="PDF quá lớn (tối đa 20 MB)")
    content = await request.body()
    if len(content) > MAX_PDF_BYTES:
        raise HTTPException(status_code=413, detail="PDF quá lớn (tối đa 20 MB)")
    if not content.startswith(b"%PDF-"):
        raise HTTPException(status_code=415, detail="Chỉ nhận file PDF")

    filename = unquote(request.headers.get("x-filename", "slides.pdf"))[:200] or "slides.pdf"
    deck: SlideDeck = request.app.state.slide_decks.get(session)
    deck.set_file(content, filename)

    manager: QAConnectionManager = request.app.state.slide_manager
    await manager.broadcast(deck.state(), session)
    return deck.state()


@router.delete("/api/v1/slides/file", dependencies=[Depends(require_room_access(LECTURER_ONLY))])
async def close_slide_file(request: Request, session: str = Depends(session_param)):
    """Giảng viên đóng slide đang chia sẻ cho cả phòng: xóa file + nét bút, tăng version, phát trạng thái mới."""
    deck: SlideDeck = request.app.state.slide_decks.get(session)
    if deck.has_file:
        deck.set_file(b"", "")
    manager: QAConnectionManager = request.app.state.slide_manager
    state = deck.state()
    await manager.broadcast(state, session)
    return state


@router.get("/api/v1/slides/file", dependencies=[Depends(require_room_access(ANY_MEMBER))])
async def download_slide_file(request: Request, session: str = Depends(session_param)):
    deck: SlideDeck = request.app.state.slide_decks.get(session)
    if not deck.has_file:
        raise HTTPException(status_code=404, detail="Giảng viên chưa chia sẻ slide")
    return Response(
        content=deck.content,
        media_type="application/pdf",
        headers={
            "Cache-Control": "no-store",
            "Content-Disposition": f"inline; filename*=UTF-8''{quote(deck.filename)}",
        },
    )


@router.get("/api/v1/slides/state", dependencies=[Depends(require_room_access(ANY_MEMBER))])
async def slide_state(request: Request, session: str = Depends(session_param)):
    return request.app.state.slide_decks.get(session).state()


@router.websocket("/api/v1/ws/slides")
async def slides_websocket(websocket: WebSocket, session: str | None = Query(None)) -> None:
    """Sinh viên CHỈ LẮNG NGHE: nhận 'state' khi vừa kết nối và khi giảng viên đổi file,
    'page' mỗi khi giảng viên chuyển slide."""
    scope = normalize_session(session)
    if scope is None:
        await websocket.close(code=1008)
        return
    if await authenticate_ws(websocket, scope, ANY_MEMBER) is None:
        await websocket.close(code=1008)
        return
    manager: QAConnectionManager = websocket.app.state.slide_manager
    deck: SlideDeck = websocket.app.state.slide_decks.get(scope)

    await manager.connect(websocket, scope, ws_accept_protocol(websocket))
    try:
        await websocket.send_json(deck.state())
        screen = _screen_pen_message(websocket.app, scope)
        if screen["share"]:  # chỉ gửi khi đang chia sẻ màn hình (người vào muộn thấy nét đã vẽ)
            await websocket.send_json(screen)
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(websocket)
