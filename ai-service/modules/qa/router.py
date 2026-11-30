"""
router.py (modules/qa)
========================
Q&A: câu hỏi sinh viên gửi lên (QuestionStore chung phía server), câu trả
lời của giảng viên (AnswerStore) và đẩy real-time qua WebSocket
/api/v1/ws/qa (QAConnectionManager).

Store hiện là in-memory (chưa có database); các class Postgres*Store sau
này sẽ thay vào ở core/lifespan.py mà không cần sửa các endpoint dưới đây.

Phụ thuộc chéo cụm (có chủ đích): submit_question dùng luật validate của
aggregator (modules.question_clustering) để nhất quán với /aggregate.
"""

from __future__ import annotations

from collections import OrderedDict
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request, WebSocket, WebSocketDisconnect

from core.auth import (
    ANY_MEMBER,
    LECTURER_ONLY,
    STUDENT_OR_LECTURER,
    RoomAccess,
    authenticate_ws,
    require_room_access,
    ws_accept_protocol,
)
from core.flask_sync import FlaskSync
from core.session_scope import normalize_session, session_param

from modules.qa.answer_store import AnswerRecord, AnswerStore
from modules.qa.qa_broadcast import QAConnectionManager
from modules.qa.question_store import QuestionRecord, QuestionStore
from modules.qa.schema import (
    AnswerListResponse,
    AnswerOutput,
    AnswerRequest,
    QuestionInput,
    QuestionListResponse,
)
from modules.question_clustering.semantic_question_aggregator import (
    CustomSemanticQuestionAggregator,
    InvalidQuestionError,
)

router = APIRouter()


async def _hydrate(app, session: str) -> None:
    """Lần đầu phòng được truy cập sau khi khởi động: nạp câu hỏi/trả lời đã lưu từ Flask (nếu bật lưu bền)."""
    sync: FlaskSync | None = getattr(app.state, "flask_sync", None)
    if sync is not None and sync.enabled:
        await sync.hydrate_qa(session, app.state.question_stores.get(session), app.state.answer_stores.get(session))


def _sync(app) -> FlaskSync | None:
    return getattr(app.state, "flask_sync", None)


# =====================================================================
# Câu hỏi sinh viên
# =====================================================================
# submit_question()/list_questions() lưu chung phía server (QuestionStore),
# để câu hỏi từ MỌI thiết bị đều tới được /aggregate — không còn phụ thuộc
# localStorage riêng của từng trình duyệt.

# Chủ sở hữu câu hỏi (chỉ để sinh viên xóa câu hỏi CỦA MÌNH). Nằm trong RAM của ai-service, không bao giờ trả ra
# ngoài; sau khi khởi động lại thì tra từ DB qua Flask. Giới hạn kích thước để không phình vô hạn.
_OWNER_LIMIT = 20000
_question_owners: "OrderedDict[tuple[str, str], str]" = OrderedDict()


def _remember_owner(session: str, question_id: str, sub: str) -> None:
    key = (session, question_id)
    _question_owners[key] = sub.casefold()
    _question_owners.move_to_end(key)
    while len(_question_owners) > _OWNER_LIMIT:
        _question_owners.popitem(last=False)


async def _owned_question_ids(app, session: str, sub: str) -> set[str]:
    """Id các câu hỏi do `sub` gửi, gộp RAM và DB (qua Flask)."""
    me = sub.casefold()
    owned = {qid for (sess, qid), owner in _question_owners.items() if sess == session and owner == me}
    sync = _sync(app)
    if sync is not None:
        authors = await sync.question_authors(session, with_email=True)
        owned |= {
            qid for qid, info in authors.items()
            if isinstance(info, dict) and str(info.get("email", "")).casefold() == me
        }
    return owned


@router.post(
    "/api/v1/questions",
    response_model=QuestionInput,
)
async def submit_question(
    payload: QuestionInput,
    request: Request,
    session: str = Depends(session_param),
    access: RoomAccess = Depends(require_room_access(STUDENT_OR_LECTURER)),
    confirm: bool = False,
):
    """Sinh viên/giảng viên gửi MỘT câu hỏi — lưu vào QuestionStore chung.
    Dùng đúng luật validate của aggregator (text không rỗng, timestamp hợp
    lệ) để nhất quán với /aggregate. Gửi lại cùng id sẽ ghi đè (idempotent
    — an toàn nếu client retry do mất mạng)."""
    aggregator: CustomSemanticQuestionAggregator = request.app.state.aggregator
    try:
        aggregator.parse_and_validate([payload.model_dump()])
    except InvalidQuestionError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    await _hydrate(request.app, session)
    store: QuestionStore = request.app.state.question_stores.get(session)
    sync = _sync(request.app)
    if confirm:
        if access.access != "student":
            raise HTTPException(status_code=403, detail={"code": "role_forbidden"})
        if sync is None or not await sync.persist_question(
            session, payload.id, payload.text, payload.timestamp, access.user.sub
        ):
            raise HTTPException(status_code=503, detail="Question persistence is unavailable")
        store.add(QuestionRecord(id=payload.id, text=payload.text, timestamp=payload.timestamp))
        _remember_owner(session, payload.id, access.user.sub)
        return payload

    store.add(QuestionRecord(id=payload.id, text=payload.text, timestamp=payload.timestamp))
    if access.access == "student":
        _remember_owner(session, payload.id, access.user.sub)

    # Lưu bền (nền, không chặn): chuyển tiếp danh tính từ token đã xác thực để Flask tìm student_session.
    # Giảng viên chỉ thấy nội dung — API trả về không lộ người gửi.
    if sync is not None and sync.enabled:
        if not sync.save_question(
            session, payload.id, payload.text, payload.timestamp, access.user.sub, access.access
        ):
            store.remove(payload.id)
            raise HTTPException(status_code=503, detail="Question persistence is unavailable")

    return payload


@router.get(
    "/api/v1/questions",
    response_model=QuestionListResponse,
    dependencies=[Depends(require_room_access(ANY_MEMBER))],
)
async def list_questions(request: Request, session: str = Depends(session_param)):
    """Toàn bộ câu hỏi đã lưu — Dashboard/phòng live gọi cái này thay vì
    đọc localStorage, rồi POST kết quả sang /aggregate."""
    await _hydrate(request.app, session)
    store: QuestionStore = request.app.state.question_stores.get(session)
    return QuestionListResponse(
        questions=[QuestionInput(**r.__dict__) for r in store.list_all()]
    )


@router.get("/api/v1/questions/mine")
async def my_questions(
    request: Request, session: str = Depends(session_param),
    access: RoomAccess = Depends(require_room_access(STUDENT_OR_LECTURER)),
):
    """Id các câu hỏi do CHÍNH người gọi gửi (để hiện nút xóa). Giảng viên nhận danh sách rỗng."""
    if access.access != "student":
        return {"ids": []}
    await _hydrate(request.app, session)
    store: QuestionStore = request.app.state.question_stores.get(session)
    present = {r.id for r in store.list_all()}
    return {"ids": sorted(await _owned_question_ids(request.app, session, access.user.sub) & present)}


@router.get(
    "/api/v1/questions/authors",
    dependencies=[Depends(require_room_access(LECTURER_ONLY))],
)
async def question_authors(request: Request, session: str = Depends(session_param)):
    """Tên người đặt từng câu hỏi — CHỈ giảng viên (LECTURER_ONLY). Sinh viên gọi sẽ bị 403 nên vẫn ẩn danh
    với nhau; tên không nằm trong RAM của ai-service mà lấy từ DB qua Flask mỗi lần."""
    sync = _sync(request.app)
    authors = await sync.question_authors(session) if sync is not None else {}
    # Không bao giờ trả email ra ngoài: chỉ giữ tên.
    return {"authors": {
        qid: {k: v for k, v in info.items() if k != "email"}
        for qid, info in authors.items() if isinstance(info, dict)
    }}


@router.delete("/api/v1/questions/{question_id}")
async def remove_question(
    question_id: str, request: Request, session: str = Depends(session_param),
    access: RoomAccess = Depends(require_room_access(STUDENT_OR_LECTURER)),
):
    """Dashboard gọi cái này khi xoá 1 topic — nếu không, câu hỏi đó vẫn
    còn trong QuestionStore và sẽ hồi sinh ở lần GET /api/v1/questions kế
    tiếp dù đã "xoá" khỏi localStorage cục bộ."""
    await _hydrate(request.app, session)
    if access.access == "student" and question_id not in await _owned_question_ids(
        request.app, session, access.user.sub
    ):
        # Sinh viên chỉ xóa được câu hỏi do chính mình gửi (giảng viên xóa được mọi câu).
        raise HTTPException(status_code=403, detail={"code": "not_question_owner"})
    store: QuestionStore = request.app.state.question_stores.get(session)
    removed = store.remove(question_id)
    if not removed:
        raise HTTPException(status_code=404, detail="Question not found")
    sync = _sync(request.app)
    if sync is not None:
        sync.delete_question(session, question_id)
    return {"status": "deleted"}


# =====================================================================
# Câu trả lời của giảng viên
# =====================================================================
# In-memory now (AnswerStore interface — see answer_store.py); swap to a
# PostgreSQL-backed implementation later without touching these endpoints
# or the frontend.

@router.post(
    "/api/v1/answers",
    response_model=AnswerOutput,
    dependencies=[Depends(require_room_access(LECTURER_ONLY))],
)
async def submit_answer(
    payload: AnswerRequest, request: Request, session: str = Depends(session_param)
):
    """Giảng viên gửi (hoặc sửa) câu trả lời cho một cụm câu hỏi. Gửi lại
    cùng representative_id sẽ GHI ĐÈ câu trả lời cũ (upsert). Đẩy real-time
    qua WebSocket /api/v1/ws/qa cho mọi sinh viên đang kết nối."""
    await _hydrate(request.app, session)
    store: AnswerStore = request.app.state.answer_stores.get(session)
    record = AnswerRecord(
        representative_id=payload.representative_id,
        representative_text=payload.representative_text,
        total_count=payload.total_count,
        answer_text=payload.answer_text,
        answered_at=datetime.now(timezone.utc).isoformat(),
    )
    store.upsert(record)
    output = AnswerOutput(**record.__dict__)

    sync = _sync(request.app)
    if sync is not None:
        sync.save_answer(
            session, record.representative_id, record.representative_text, record.total_count,
            record.answer_text, payload.question_ids,
        )

    qa_manager: QAConnectionManager = request.app.state.qa_manager
    await qa_manager.broadcast({"type": "upsert", "answer": output.model_dump()}, session)

    return output


@router.delete(
    "/api/v1/answers/{representative_id}",
    dependencies=[Depends(require_room_access(LECTURER_ONLY))],
)
async def remove_answer(
    representative_id: str, request: Request, session: str = Depends(session_param)
):
    """Giảng viên xoá câu trả lời — đẩy real-time qua WebSocket để sinh
    viên đang xem gỡ nó khỏi màn hình ngay lập tức."""
    await _hydrate(request.app, session)
    store: AnswerStore = request.app.state.answer_stores.get(session)
    removed = store.delete(representative_id)
    if not removed:
        raise HTTPException(status_code=404, detail="Answer not found")
    sync = _sync(request.app)
    if sync is not None:
        sync.delete_answer(session, representative_id)

    qa_manager: QAConnectionManager = request.app.state.qa_manager
    await qa_manager.broadcast({"type": "remove", "representative_id": representative_id}, session)

    return {"status": "deleted"}


@router.get(
    "/api/v1/answers",
    response_model=AnswerListResponse,
    dependencies=[Depends(require_room_access(ANY_MEMBER))],
)
async def list_answers(request: Request, session: str = Depends(session_param)):
    """Trạng thái hiện tại — dùng cho Dashboard Giảng viên (fetch sau mỗi
    hành động) và làm fallback nếu client không dùng được WebSocket."""
    await _hydrate(request.app, session)
    store: AnswerStore = request.app.state.answer_stores.get(session)
    return AnswerListResponse(answers=[AnswerOutput(**r.__dict__) for r in store.list_all()])


@router.websocket("/api/v1/ws/qa")
async def qa_websocket(websocket: WebSocket, session: str | None = Query(None)) -> None:
    """Sinh viên kết nối và CHỈ LẮNG NGHE — không gửi gì lên. Ngay khi kết
    nối, nhận một 'snapshot' của toàn bộ câu trả lời hiện có (để không bỏ
    lỡ những câu đã được trả lời trước khi họ vào phòng); sau đó nhận các
    sự kiện 'upsert' / 'remove' theo thời gian thực khi giảng viên thao tác."""
    scope = normalize_session(session)
    if scope is None:
        await websocket.close(code=1008)  # session sai định dạng
        return
    if await authenticate_ws(websocket, scope, ANY_MEMBER) is None:
        await websocket.close(code=1008)  # thiếu/sai token hoặc không thuộc phòng
        return

    await _hydrate(websocket.app, scope)
    manager: QAConnectionManager = websocket.app.state.qa_manager
    store: AnswerStore = websocket.app.state.answer_stores.get(scope)

    await manager.connect(websocket, scope, ws_accept_protocol(websocket))
    try:
        snapshot = [AnswerOutput(**r.__dict__).model_dump() for r in store.list_all()]
        await websocket.send_json({"type": "snapshot", "answers": snapshot})

        while True:
            # Sinh viên không gửi gì lên — receive_text() chỉ dùng để phát
            # hiện lúc client ngắt kết nối (giống hệt live_translate()).
            await websocket.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(websocket)
