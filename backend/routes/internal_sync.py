"""Endpoint NỘI BỘ để ai-service lưu bền dữ liệu phòng học (câu hỏi, trả lời, phụ đề).

Chỉ ai-service gọi, bằng JWT ngắn hạn ký chung SECRET_KEY với role="service", type="internal"
(auth_utils.service_required). Token sinh viên/giảng viên/quản trị -> 403. Flask là nơi DUY NHẤT ghi DB.

Câu hỏi/trả lời lưu theo id do client tạo (questions.client_ref, migration 005): cùng (phiên, client_ref)
gửi lại không tạo bản trùng. Mọi endpoint idempotent để ai-service thử lại an toàn.

POST   /internal/sessions/<sid>/questions                    {client_id, text, timestamp, author_email, author_role}
DELETE /internal/sessions/<sid>/questions/<client_id>        (đánh dấu CLOSED, không xoá hẳn)
PUT    /internal/sessions/<sid>/answers/<rep_client_id>      {representative_text, total_count, answer_text, question_ids?}
DELETE /internal/sessions/<sid>/answers/<rep_client_id>
GET    /internal/sessions/<sid>/qa                           câu hỏi + trả lời để nạp lại RAM của ai-service
POST   /internal/sessions/<sid>/transcripts                  {chunk_index, original_text, source_lang, ...}
GET    /internal/sessions/<sid>/transcripts?limit=50         lịch sử phụ đề + chunk_index lớn nhất + giờ bắt đầu phiên
PUT    /internal/sessions/<sid>/summary                      {summary: LessonSummaryRecord} -> lesson_summaries + lesson_summary_versions
GET    /internal/sessions/<sid>/summary                      bản tóm tắt AI mới nhất + ghi chú sinh viên để nạp lại ai-service
PUT    /internal/sessions/<sid>/notes/<note_id>              {owner_email, title, content, source_type, is_pinned} -> student_notes
DELETE /internal/sessions/<sid>/notes/<note_id>              {owner_email}
"""

import json
import math
import uuid
from datetime import datetime, timezone
from uuid import UUID

from flask import Blueprint, current_app, jsonify, request
from sqlalchemy import inspect, text
from sqlalchemy.exc import SQLAlchemyError

from auth_utils import service_required
from extensions import db
from session_kick import kicked_by_student


internal_sync_bp = Blueprint("internal_sync", __name__, url_prefix="/internal")

MAX_CLIENT_REF = 100
MAX_TEXT = 5000
MAX_HISTORY = 200
INT_MAX = 2**31 - 1  # INTEGER của PostgreSQL
MAX_SECONDS = 999_999_999.0  # NUMERIC(12,3)
CLOSED_STATUSES = ("ENDED", "CANCELLED")

# Chữ cái chỉ có trong tiếng Việt -> coi câu là tiếng Việt, ngược lại tiếng Anh.
_VI_CHARS = frozenset("ăâđêôơưàảãáạằẳẵắặầẩẫấậèẻẽéẹềểễếệìỉĩíịòỏõóọồổỗốộờởỡớợùủũúụừửữứựỳỷỹýỵ")


def _err(code, status, message=None):
    body = {"code": code}
    if message:
        body["message"] = message
    return jsonify(body), status


def _norm_session(session_id):
    try:
        return str(UUID(session_id))
    except (ValueError, TypeError, AttributeError):
        return None


def _detect_lang(value):
    return "VI" if any(ch in _VI_CHARS for ch in (value or "").lower()) else "EN"


def _lang_code(value):
    code = str(value or "").strip().upper()
    return code if code in ("EN", "VI") else None


def _parse_time(value):
    """Chuỗi ISO-8601 -> datetime aware (UTC nếu thiếu múi giờ); không hợp lệ -> None."""
    if isinstance(value, datetime):
        dt = value
    elif isinstance(value, str) and value.strip():
        try:
            dt = datetime.fromisoformat(value.strip().replace("Z", "+00:00").replace(" ", "T", 1))
        except ValueError:
            return None
    else:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _iso(value):
    dt = _parse_time(value)
    return dt.isoformat() if dt else (str(value) if value is not None else None)


def _clean_text(value, limit=MAX_TEXT):
    if not isinstance(value, str):
        return None
    # PostgreSQL không nhận NUL; surrogate lẻ không mã hoá được UTF-8 -> psycopg2 ném ValueError (500).
    value = value.replace("\x00", "").encode("utf-8", "ignore").decode("utf-8").strip()
    return value if value and len(value) <= limit else None


def _json():
    body = request.get_json(silent=True)
    return body if isinstance(body, dict) else {}


def _client_ref(value):
    return value if isinstance(value, str) and 0 < len(value) <= MAX_CLIENT_REF else None


def _session_row(session_id):
    """(session_id, status, lecturer_id, started_at) hoặc None nếu không có phiên."""
    return db.session.execute(
        text(
            """
            SELECT CAST(s.session_id AS TEXT) AS session_id, s.status,
                   CAST(c.lecturer_id AS TEXT) AS lecturer_id, s.started_at
            FROM sessions s JOIN classes c ON c.class_id = s.class_id
            WHERE s.session_id = :sid
            """
        ),
        {"sid": session_id},
    ).mappings().first()


def _find_question(session_id, ref):
    """Tra câu hỏi theo id client (client_ref) hoặc, nếu id đó là UUID, theo question_id."""
    row = db.session.execute(
        text(
            "SELECT CAST(question_id AS TEXT) AS question_id, status, "
            "CAST(student_session_id AS TEXT) AS student_session_id, original_text FROM questions "
            "WHERE session_id = :sid AND client_ref = :ref"
        ),
        {"sid": session_id, "ref": ref},
    ).mappings().first()
    if row or _norm_session(ref) is None:
        return row
    return db.session.execute(
        text(
            "SELECT CAST(question_id AS TEXT) AS question_id, status, "
            "CAST(student_session_id AS TEXT) AS student_session_id, original_text FROM questions "
            "WHERE session_id = :sid AND question_id = :qid"
        ),
        {"sid": session_id, "qid": _norm_session(ref)},
    ).mappings().first()


def _db_error(action):
    db.session.rollback()
    current_app.logger.exception("Internal sync failed: %s", action)
    return _err("database_unavailable", 503)


# ---------------------------------------------------------------------------
# Câu hỏi
# ---------------------------------------------------------------------------

def _student_session_id(session_id, email):
    """student_session_id của sinh viên (theo email) trong phiên; tạo nếu chưa có. None nếu không phải
    sinh viên đang hoạt động đã tham gia lớp của phiên."""
    student = db.session.execute(
        text(
            """
            SELECT CAST(st.student_id AS TEXT) AS student_id
            FROM sessions s
            JOIN class_members cm ON cm.class_id = s.class_id AND upper(cm.status) = 'ACTIVE'
            JOIN students st ON st.student_id = cm.student_id
            WHERE s.session_id = :sid AND lower(st.email) = lower(:email) AND st.is_active = TRUE
            """
        ),
        {"sid": session_id, "email": email},
    ).mappings().first()
    if not student:
        return None
    kicked, _ = kicked_by_student(session_id, student["student_id"])
    if kicked:  # bị giảng viên mời ra khỏi buổi: không ghi thêm câu hỏi của người này
        return None
    db.session.execute(
        text(
            """
            INSERT INTO student_sessions (student_id, session_id, is_active, left_at)
            VALUES (:student_id, :sid, FALSE, NULL)
            ON CONFLICT (student_id, session_id)
            DO NOTHING
            """
        ),
        {"student_id": student["student_id"], "sid": session_id},
    )
    return db.session.execute(
        text(
            "SELECT CAST(student_session_id AS TEXT) FROM student_sessions "
            "WHERE student_id = :student_id AND session_id = :sid"
        ),
        {"student_id": student["student_id"], "sid": session_id},
    ).scalar_one()


@internal_sync_bp.route("/sessions/<session_id>/questions", methods=["POST"])
@service_required
def save_question(session_id):
    sid = _norm_session(session_id)
    if not sid:
        return _err("invalid_session_id", 400)
    body = _json()
    ref = _client_ref(body.get("client_id"))
    original = _clean_text(body.get("text"))
    if not ref or not original:
        return _err("invalid_question", 422)
    created = _parse_time(body.get("timestamp")) or datetime.now(timezone.utc)
    author_email = body.get("author_email")
    confirm = body.get("confirm") is True
    try:
        session = _session_row(sid)
        if not session:
            return _err("session_not_found", 404)
        if confirm and session["status"] in {"ENDED", "CANCELLED"}:
            return _err("session_closed", 403)
        existing = _find_question(sid, ref)
        if existing and not confirm:
            return jsonify({"persisted": True, "question_id": existing["question_id"], "duplicate": True})
        # Ẩn danh với giảng viên: chỉ ai-service/Flask biết sinh viên nào; API trả lời không lộ.
        if body.get("author_role") != "student" or not isinstance(author_email, str) or not author_email:
            return jsonify({"persisted": False, "reason": "author_not_student"})
        student_session_id = _student_session_id(sid, author_email)
        if not student_session_id:
            return jsonify({"persisted": False, "reason": "author_not_member"})

        def mismatched(row):
            return row and (row["student_session_id"] != student_session_id
                            or row["original_text"] != original or row["status"] == "CLOSED")

        if existing:
            if mismatched(existing):
                return _err("question_conflict", 409)
            return jsonify({"persisted": True, "question_id": existing["question_id"], "duplicate": True})

        qid = str(UUID(ref)) if _norm_session(ref) else str(uuid.uuid4())
        params = {
            "qid": qid, "ssid": student_session_id, "sid": sid, "text": original,
            "lang": _detect_lang(original), "created": created, "ref": ref,
        }
        insert = text(
            """
            INSERT INTO questions (question_id, student_session_id, session_id, original_text, language,
                                   status, is_anonymous, created_at, client_ref)
            VALUES (:qid, :ssid, :sid, :text, :lang, 'PENDING', TRUE, :created, :ref)
            ON CONFLICT DO NOTHING
            """
        )
        db.session.execute(insert, params)
        row = _find_question(sid, ref)
        if not row:  # question_id (UUID do client) đã dùng ở phiên khác -> cấp UUID mới
            params["qid"] = str(uuid.uuid4())
            db.session.execute(insert, params)
            row = _find_question(sid, ref)
        if confirm and mismatched(row):
            db.session.rollback()
            return _err("question_conflict", 409)
        db.session.commit()
        if not row:
            return _err("question_not_saved", 409)
        return jsonify({"persisted": True, "question_id": row["question_id"]}), 201
    except SQLAlchemyError:
        return _db_error("save_question")


@internal_sync_bp.route("/sessions/<session_id>/questions/<client_id>", methods=["DELETE"])
@service_required
def close_question(session_id, client_id):
    sid = _norm_session(session_id)
    if not sid:
        return _err("invalid_session_id", 400)
    try:
        row = _find_question(sid, client_id)
        if not row:
            return _err("question_not_found", 404)
        db.session.execute(
            text("UPDATE questions SET status = 'CLOSED' WHERE question_id = :qid"),
            {"qid": row["question_id"]},
        )
        db.session.commit()
        return jsonify({"status": "closed"})
    except SQLAlchemyError:
        return _db_error("close_question")


# ---------------------------------------------------------------------------
# Trả lời (gắn với question_groups: mỗi cụm = câu hỏi đại diện)
# ---------------------------------------------------------------------------

def _group_for(sid, question_id):
    """question_groups của câu hỏi đại diện này trong phiên; tạo (kèm thành viên) nếu chưa có."""
    group_id = db.session.execute(
        text(
            "SELECT CAST(group_id AS TEXT) FROM question_groups "
            "WHERE session_id = :sid AND representative_question_id = :qid"
        ),
        {"sid": sid, "qid": question_id},
    ).scalar()
    if group_id:
        return group_id
    group_id = str(uuid.uuid4())
    db.session.execute(
        text(
            "INSERT INTO question_groups (group_id, session_id, representative_question_id, status) "
            "VALUES (:gid, :sid, :qid, 'OPEN')"
        ),
        {"gid": group_id, "sid": sid, "qid": question_id},
    )
    db.session.execute(
        text(
            "INSERT INTO question_group_members (group_member_id, group_id, question_id, assigned_by) "
            "VALUES (:mid, :gid, :qid, 'AI') ON CONFLICT DO NOTHING"
        ),
        {"mid": str(uuid.uuid4()), "gid": group_id, "qid": question_id},
    )
    return group_id


# Bốn câu lệnh tĩnh theo (có removed_at, có assigned_at) — không ghép chuỗi SQL (có test chặn f-string trong text()).
_ATTACH_MEMBER_SQL = {
    (removed, assigned): (
        "INSERT INTO question_group_members "
        "(group_member_id, group_id, question_id, assigned_by, is_current) "
        "VALUES (:mid, :gid, :qid, 'AI', TRUE) "
        "ON CONFLICT (group_id, question_id) DO UPDATE SET assigned_by = 'AI', is_current = TRUE"
        + (", removed_at = NULL" if removed else "")
        + (", assigned_at = CURRENT_TIMESTAMP" if assigned else "")
    )
    for removed in (False, True)
    for assigned in (False, True)
}


def _attach_group_members(sid, group_id, question_refs):
    """Gắn những câu hỏi đã được xác thực trong cùng phiên vào cụm hiện tại."""
    member_columns = {
        column["name"]
        for column in inspect(db.session.connection()).get_columns("question_group_members")
    }
    insert_sql = _ATTACH_MEMBER_SQL[("removed_at" in member_columns, "assigned_at" in member_columns)]
    for ref in question_refs:
        question = _find_question(sid, ref)
        if not question:
            continue
        question_id = question["question_id"]
        db.session.execute(
            text(
                """
                UPDATE question_group_members
                SET is_current = FALSE
                WHERE question_id = :qid AND is_current = TRUE AND group_id <> :gid
                """
            ),
            {"qid": question_id, "gid": group_id},
        )
        db.session.execute(
            text(insert_sql),
            {"mid": str(uuid.uuid4()), "gid": group_id, "qid": question_id},
        )


@internal_sync_bp.route("/sessions/<session_id>/answers/<rep_id>", methods=["PUT"])
@service_required
def save_answer(session_id, rep_id):
    sid = _norm_session(session_id)
    if not sid:
        return _err("invalid_session_id", 400)
    body = _json()
    answer = _clean_text(body.get("answer_text"))
    total = body.get("total_count")
    question_refs = body.get("question_ids", [])
    if (
        not isinstance(question_refs, list)
        or len(question_refs) > 2000
        or any(not _client_ref(ref) for ref in question_refs)
    ):
        return _err("invalid_question_ids", 422)
    if not answer:
        return _err("invalid_answer", 422)
    total = min(total, INT_MAX) if isinstance(total, int) and not isinstance(total, bool) and total >= 1 else 1
    try:
        session = _session_row(sid)
        if not session:
            return _err("session_not_found", 404)
        question = _find_question(sid, rep_id)
        if not question:
            return _err("question_not_found", 404)
        group_id = _group_for(sid, question["question_id"])
        _attach_group_members(sid, group_id, [rep_id, *question_refs])
        representative_text = _clean_text(body.get("representative_text"))
        db.session.execute(
            text(
                """
                UPDATE question_groups
                SET group_title = :title, status = 'ANSWERED', updated_at = CURRENT_TIMESTAMP
                WHERE group_id = :gid
                """
            ),
            {"gid": group_id, "title": representative_text},
        )
        # answers có answer_en/answer_vi NOT NULL: chỉ điền cột đúng ngôn ngữ, cột kia để rỗng (chưa dịch).
        vi = _detect_lang(answer) == "VI"
        params = {
            "gid": group_id, "lid": session["lecturer_id"], "en": "" if vi else answer,
            "vi": answer if vi else "", "total": total,
        }
        updated = db.session.execute(
            text(
                """
                UPDATE answers SET answer_en = :en, answer_vi = :vi, total_count = :total,
                       lecturer_id = :lid, updated_at = CURRENT_TIMESTAMP
                WHERE group_id = :gid AND source_type = 'LECTURER'
                """
            ),
            params,
        )
        if not updated.rowcount:
            db.session.execute(
                text(
                    """
                    INSERT INTO answers (answer_id, group_id, lecturer_id, answer_en, answer_vi,
                                         total_count, source_type)
                    VALUES (:aid, :gid, :lid, :en, :vi, :total, 'LECTURER')
                    """
                ),
                {**params, "aid": str(uuid.uuid4())},
            )
        db.session.execute(
            text(
                """
                UPDATE questions SET status = 'ANSWERED'
                WHERE question_id IN (
                    SELECT gm.question_id FROM question_group_members gm
                    WHERE gm.group_id = :gid AND gm.is_current = TRUE
                ) AND status <> 'CLOSED'
                """
            ),
            {"gid": group_id},
        )
        answer_id = db.session.execute(
            text(
                "SELECT answer_id FROM answers "
                "WHERE group_id = :gid AND source_type = 'LECTURER' "
                "ORDER BY updated_at DESC LIMIT 1"
            ),
            {"gid": group_id},
        ).scalar_one()
        if inspect(db.session.connection()).has_table("answer_recipients"):
            db.session.execute(
                text(
                    """
                    INSERT INTO answer_recipients (answer_id, student_session_id)
                    SELECT :answer_id, q.student_session_id
                    FROM question_group_members gm
                    JOIN questions q ON q.question_id = gm.question_id
                    WHERE gm.group_id = :group_id AND gm.is_current = TRUE
                      AND q.status <> 'CLOSED'
                    GROUP BY q.student_session_id
                    ON CONFLICT (answer_id, student_session_id) DO UPDATE
                    SET delivered_at = CURRENT_TIMESTAMP, is_read = FALSE, read_at = NULL
                    """
                ),
                {"answer_id": answer_id, "group_id": group_id},
            )
        db.session.commit()
        return jsonify({"persisted": True, "group_id": group_id})
    except SQLAlchemyError:
        return _db_error("save_answer")


@internal_sync_bp.route("/sessions/<session_id>/answers/<rep_id>", methods=["DELETE"])
@service_required
def delete_answer(session_id, rep_id):
    sid = _norm_session(session_id)
    if not sid:
        return _err("invalid_session_id", 400)
    try:
        question = _find_question(sid, rep_id)
        if not question:
            return _err("question_not_found", 404)
        gid = db.session.execute(
            text(
                "SELECT CAST(group_id AS TEXT) FROM question_groups "
                "WHERE session_id = :sid AND representative_question_id = :qid"
            ),
            {"sid": sid, "qid": question["question_id"]},
        ).scalar()
        if not gid:
            return _err("answer_not_found", 404)
        db.session.execute(
            text("DELETE FROM answers WHERE group_id = :gid AND source_type = 'LECTURER'"), {"gid": gid}
        )
        db.session.execute(
            text("UPDATE question_groups SET status = 'OPEN', updated_at = CURRENT_TIMESTAMP WHERE group_id = :gid"),
            {"gid": gid},
        )
        db.session.execute(
            text(
                """
                UPDATE questions SET status = 'PENDING'
                WHERE question_id IN (
                    SELECT gm.question_id FROM question_group_members gm
                    WHERE gm.group_id = :gid AND gm.is_current = TRUE
                ) AND status = 'ANSWERED'
                """
            ),
            {"gid": gid},
        )
        db.session.commit()
        return jsonify({"status": "deleted"})
    except SQLAlchemyError:
        return _db_error("delete_answer")


@internal_sync_bp.route("/sessions/<session_id>/qa", methods=["GET"])
@service_required
def load_qa(session_id):
    sid = _norm_session(session_id)
    if not sid:
        return _err("invalid_session_id", 400)
    try:
        if not _session_row(sid):
            return _err("session_not_found", 404)
        questions = db.session.execute(
            text(
                """
                SELECT COALESCE(client_ref, CAST(question_id AS TEXT)) AS id, original_text, created_at
                FROM questions WHERE session_id = :sid AND status <> 'CLOSED'
                ORDER BY created_at, question_id
                """
            ),
            {"sid": sid},
        ).mappings().all()
        answers = db.session.execute(
            text(
                """
                SELECT COALESCE(q.client_ref, CAST(q.question_id AS TEXT)) AS rid, q.original_text,
                       a.total_count, a.answer_en, a.answer_vi, a.updated_at
                FROM answers a
                JOIN question_groups g ON g.group_id = a.group_id
                JOIN questions q ON q.question_id = g.representative_question_id
                WHERE g.session_id = :sid AND a.source_type = 'LECTURER' AND q.status <> 'CLOSED'
                ORDER BY a.updated_at
                """
            ),
            {"sid": sid},
        ).mappings().all()
        return jsonify({
            "questions": [
                {"id": r["id"], "text": r["original_text"], "timestamp": _iso(r["created_at"])}
                for r in questions
            ],
            "answers": [
                {
                    "representative_id": r["rid"],
                    "representative_text": r["original_text"],
                    "total_count": r["total_count"],
                    "answer_text": r["answer_en"] or r["answer_vi"],
                    "answered_at": _iso(r["updated_at"]),
                }
                for r in answers
            ],
        })
    except SQLAlchemyError:
        return _db_error("load_qa")


# ---------------------------------------------------------------------------
# Phụ đề
# ---------------------------------------------------------------------------

def _seconds(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        value = float(value)
    except OverflowError:
        return None
    if not math.isfinite(value) or value < 0 or value > MAX_SECONDS:
        return None  # ngoài miền NUMERIC(12,3) -> bỏ giá trị, vẫn lưu phụ đề
    return round(value, 3)


@internal_sync_bp.route("/sessions/<session_id>/transcripts", methods=["POST"])
@service_required
def save_transcript(session_id):
    sid = _norm_session(session_id)
    if not sid:
        return _err("invalid_session_id", 400)
    body = _json()
    chunk = body.get("chunk_index")
    original = _clean_text(body.get("original_text"), 20000)
    source = _lang_code(body.get("source_lang"))
    if (
        isinstance(chunk, bool) or not isinstance(chunk, int) or chunk < 0 or chunk > INT_MAX
        or not original or not source
    ):
        return _err("invalid_transcript", 422)
    start, end = _seconds(body.get("start_seconds")), _seconds(body.get("end_seconds"))
    if start is not None and end is not None and end < start:
        end = start
    translated = _clean_text(body.get("translated_text"), 20000)
    target = _lang_code(body.get("target_lang")) or ("VI" if source == "EN" else "EN")
    processing_ms = body.get("processing_time_ms")
    processing_ms = processing_ms if isinstance(processing_ms, int) and not isinstance(processing_ms, bool) and 0 <= processing_ms <= INT_MAX else None
    try:
        session = _session_row(sid)
        if not session:
            return _err("session_not_found", 404)
        if str(session["status"] or "").upper() in CLOSED_STATUSES:
            return _err("session_closed", 409)
        db.session.execute(
            text(
                """
                INSERT INTO transcripts (transcript_id, session_id, lecturer_id, chunk_index, start_seconds,
                                         end_seconds, original_text, language, source_type)
                VALUES (:tid, :sid, :lid, :chunk, :start, :end, :text, :lang, 'STT')
                ON CONFLICT (session_id, chunk_index) DO NOTHING
                """
            ),
            {
                "tid": str(uuid.uuid4()), "sid": sid, "lid": session["lecturer_id"], "chunk": chunk,
                "start": start, "end": end, "text": original, "lang": source,
            },
        )
        existing = db.session.execute(
            text(
                "SELECT CAST(transcript_id AS TEXT) AS transcript_id, original_text FROM transcripts "
                "WHERE session_id = :sid AND chunk_index = :chunk"
            ),
            {"sid": sid, "chunk": chunk},
        ).mappings().one()
        if (existing["original_text"] or "").strip() != original:
            # chunk_index đã dùng cho câu KHÁC (vd ai-service đánh số lại): không đè bản dịch vào câu cũ.
            db.session.rollback()
            return _err("chunk_conflict", 409, "chunk_index đã được dùng cho một câu khác.")
        transcript_id = existing["transcript_id"]
        if translated:
            db.session.execute(
                text(
                    """
                    INSERT INTO transcript_translations (translation_id, transcript_id, source_language,
                                                         target_language, translated_text, provider,
                                                         processing_time_ms)
                    VALUES (:id, :tid, :src, :tgt, :text, 'nllb-200', :ms)
                    ON CONFLICT (transcript_id, target_language)
                    DO UPDATE SET translated_text = excluded.translated_text
                    """
                ),
                {
                    "id": str(uuid.uuid4()), "tid": transcript_id, "src": source, "tgt": target,
                    "text": translated, "ms": processing_ms,
                },
            )
        db.session.commit()
        return jsonify({"persisted": True, "transcript_id": transcript_id}), 201
    except SQLAlchemyError:
        return _db_error("save_transcript")


@internal_sync_bp.route("/sessions/<session_id>/transcripts", methods=["GET"])
@service_required
def load_transcripts(session_id):
    sid = _norm_session(session_id)
    if not sid:
        return _err("invalid_session_id", 400)
    try:
        limit = min(max(int(request.args.get("limit", 50)), 1), MAX_HISTORY)
    except ValueError:
        limit = 50
    try:
        session = _session_row(sid)
        if not session:
            return _err("session_not_found", 404)
        max_chunk = db.session.execute(
            text("SELECT MAX(chunk_index) FROM transcripts WHERE session_id = :sid"), {"sid": sid}
        ).scalar()
        rows = db.session.execute(
            text(
                """
                SELECT t.chunk_index, t.original_text, t.language, t.created_at,
                       tt.translated_text, tt.target_language
                FROM transcripts t
                LEFT JOIN transcript_translations tt ON tt.transcript_id = t.transcript_id
                     AND tt.target_language = CASE WHEN t.language = 'EN' THEN 'VI' ELSE 'EN' END
                WHERE t.session_id = :sid
                ORDER BY t.chunk_index DESC
                LIMIT :limit
                """
            ),
            {"sid": sid, "limit": limit},
        ).mappings().all()
        started = _parse_time(session["started_at"])
        return jsonify({
            "status": session["status"],
            "max_chunk_index": max_chunk,
            "session_started_at": started.timestamp() if started else None,
            "items": [
                {
                    "chunk_index": r["chunk_index"],
                    "original_text": r["original_text"],
                    "source_lang": str(r["language"]).lower(),
                    "translated_text": r["translated_text"] or "",
                    "target_lang": str(r["target_language"] or ("vi" if r["language"] == "EN" else "en")).lower(),
                    "created_at": _iso(r["created_at"]),
                }
                for r in reversed(rows)
            ],
        })
    except SQLAlchemyError:
        return _db_error("load_transcripts")

# ---------------------------------------------------------------------------
# Tóm tắt bài học + phiên bản + ghi chú sinh viên (tài liệu C1SE.38: lesson_summaries,
# lesson_summary_versions, student_notes). Hàng của giảng viên nhập tay "trọng tâm"
# (model_name = FOCUS_MODEL, routes/lesson_materials.py) là hàng riêng, không bị đụng.
# ---------------------------------------------------------------------------

FOCUS_MODEL = "lecturer-focus"  # trùng routes/lesson_materials.FOCUS_MODEL
MAX_SUMMARY_BYTES = 1_000_000
SUMMARY_LIST_FIELDS = ("lecture_structure", "key_concepts", "vocabulary", "examples", "key_takeaways",
                       "further_clarification")
NOTE_SOURCES = ("PERSONAL", "AI_COPY", "LECTURER")
MAX_NOTE_TITLE = 255
MAX_NOTE_CONTENT = 50_000


def _short(value, limit):
    text_value = _clean_text(value, 100_000) if isinstance(value, str) else None
    return text_value[:limit] if text_value else None


def _ai_summary_row(sid):
    return db.session.execute(
        text(
            """
            SELECT CAST(summary_id AS TEXT) AS summary_id FROM lesson_summaries
            WHERE session_id = :sid AND model_name IS DISTINCT FROM :focus
            ORDER BY updated_at DESC, summary_id LIMIT 1
            """
        ),
        {"sid": sid, "focus": FOCUS_MODEL},
    ).mappings().first()


@internal_sync_bp.route("/sessions/<session_id>/summary", methods=["PUT"])
@service_required
def save_summary(session_id):
    sid = _norm_session(session_id)
    if not sid:
        return _err("invalid_session_id", 400)
    record = _json().get("summary")
    if not isinstance(record, dict):
        return _err("invalid_summary", 422)
    try:
        summary_data = json.dumps(record, ensure_ascii=False)
    except (TypeError, ValueError):
        return _err("invalid_summary", 422)
    if len(summary_data.encode("utf-8")) > MAX_SUMMARY_BYTES or "\x00" in summary_data:
        return _err("invalid_summary", 422)
    if any(not isinstance(record.get(f, []), list) for f in SUMMARY_LIST_FIELDS):
        return _err("invalid_summary", 422)
    if record.get("generation_status") != "COMPLETED":
        return jsonify({"persisted": False, "reason": "not_completed"})
    model_name = _short(record.get("model_name"), 120) or "ai-summary"
    if model_name == FOCUS_MODEL:
        return _err("invalid_summary", 422)
    try:
        session = _session_row(sid)
        if not session:
            return _err("session_not_found", 404)
        params = {
            "sid": sid, "lid": session["lecturer_id"],
            "title": _short(record.get("lesson_title"), 255),
            "subject": _short(record.get("detected_subject"), 200),
            "overview": _short(record.get("overview"), 100_000),
            "model": model_name,
            **{f: json.dumps(record.get(f) or [], ensure_ascii=False) for f in SUMMARY_LIST_FIELDS},
        }
        existing = _ai_summary_row(sid)
        if existing:
            summary_id = existing["summary_id"]
            db.session.execute(
                text(
                    """
                    UPDATE lesson_summaries SET lesson_title = :title, detected_subject = :subject,
                           overview = :overview, lecture_structure = CAST(:lecture_structure AS jsonb),
                           key_concepts = CAST(:key_concepts AS jsonb), vocabulary = CAST(:vocabulary AS jsonb),
                           examples = CAST(:examples AS jsonb), key_takeaways = CAST(:key_takeaways AS jsonb),
                           further_clarification = CAST(:further_clarification AS jsonb), model_name = :model,
                           generation_status = 'COMPLETED', error_message = NULL, updated_at = CURRENT_TIMESTAMP
                    WHERE summary_id = :summary_id
                    """
                ),
                {**params, "summary_id": summary_id},
            )
        else:
            summary_id = str(uuid.uuid4())
            db.session.execute(
                text(
                    """
                    INSERT INTO lesson_summaries (summary_id, session_id, generated_by_lecturer_id, lesson_title,
                           detected_subject, overview, lecture_structure, key_concepts, vocabulary, examples,
                           key_takeaways, further_clarification, model_name, generation_status)
                    VALUES (:summary_id, :sid, :lid, :title, :subject, :overview,
                           CAST(:lecture_structure AS jsonb), CAST(:key_concepts AS jsonb),
                           CAST(:vocabulary AS jsonb), CAST(:examples AS jsonb), CAST(:key_takeaways AS jsonb),
                           CAST(:further_clarification AS jsonb), :model, 'COMPLETED')
                    """
                ),
                {**params, "summary_id": summary_id},
            )
        # Số phiên bản do DB cấp (MAX + 1) để ai-service mất file cục bộ vẫn không đụng UNIQUE(summary_id, version_number).
        version = db.session.execute(
            text("SELECT COALESCE(MAX(version_number), 0) + 1 FROM lesson_summary_versions WHERE summary_id = :id"),
            {"id": summary_id},
        ).scalar_one()
        db.session.execute(
            text(
                """
                INSERT INTO lesson_summary_versions (version_id, summary_id, version_number, summary_data,
                                                     created_by_lecturer_id)
                VALUES (:vid, :id, :ver, CAST(:data AS jsonb), :lid)
                """
            ),
            {"vid": str(uuid.uuid4()), "id": summary_id, "ver": version, "data": summary_data,
             "lid": session["lecturer_id"]},
        )
        db.session.commit()
        return jsonify({"persisted": True, "summary_id": summary_id, "version_number": version})
    except SQLAlchemyError:
        return _db_error("save_summary")


def _note_student_id(sid, email):
    """student_id của sinh viên (theo email) thuộc lớp của phiên. Giảng viên/khách -> None (student_notes cần sinh viên)."""
    if not isinstance(email, str) or not email.strip():
        return None
    return db.session.execute(
        text(
            """
            SELECT CAST(st.student_id AS TEXT)
            FROM sessions s
            JOIN class_members cm ON cm.class_id = s.class_id
            JOIN students st ON st.student_id = cm.student_id
            WHERE s.session_id = :sid AND lower(st.email) = lower(:email)
            LIMIT 1
            """
        ),
        {"sid": sid, "email": email.strip()},
    ).scalar()


@internal_sync_bp.route("/sessions/<session_id>/notes/<note_id>", methods=["PUT"])
@service_required
def save_note(session_id, note_id):
    sid, nid = _norm_session(session_id), _norm_session(note_id)
    if not sid or not nid:
        return _err("invalid_id", 400)
    body = _json()
    title = _short(body.get("title"), MAX_NOTE_TITLE)
    content = body.get("content", "")
    source = body.get("source_type", "PERSONAL")
    pinned = body.get("is_pinned", False)
    if (
        not title or not isinstance(content, str) or len(content) > MAX_NOTE_CONTENT
        or source not in NOTE_SOURCES or not isinstance(pinned, bool)
    ):
        return _err("invalid_note", 422)
    content = content.replace("\x00", "").encode("utf-8", "ignore").decode("utf-8")
    try:
        if not _session_row(sid):
            return _err("session_not_found", 404)
        student_id = _note_student_id(sid, body.get("owner_email"))
        if not student_id:
            return jsonify({"persisted": False, "reason": "owner_not_student"})
        owner = db.session.execute(
            text("SELECT CAST(student_id AS TEXT) FROM student_notes WHERE note_id = :nid"), {"nid": nid}
        ).scalar()
        if owner and owner != student_id:
            return _err("note_conflict", 409)
        summary = _ai_summary_row(sid)
        params = {"nid": nid, "stid": student_id, "sid": sid, "sumid": summary["summary_id"] if summary else None,
                  "title": title, "content": content, "source": source, "pinned": pinned}
        if owner:
            db.session.execute(
                text(
                    """
                    UPDATE student_notes SET title = :title, content = :content, source_type = :source,
                           is_pinned = :pinned, summary_id = COALESCE(:sumid, summary_id),
                           updated_at = CURRENT_TIMESTAMP
                    WHERE note_id = :nid AND student_id = :stid
                    """
                ),
                params,
            )
        else:
            db.session.execute(
                text(
                    """
                    INSERT INTO student_notes (note_id, student_id, session_id, summary_id, title, content,
                                               source_type, is_pinned)
                    VALUES (:nid, :stid, :sid, :sumid, :title, :content, :source, :pinned)
                    """
                ),
                params,
            )
        db.session.commit()
        return jsonify({"persisted": True, "note_id": nid})
    except SQLAlchemyError:
        return _db_error("save_note")


@internal_sync_bp.route("/sessions/<session_id>/notes/<note_id>", methods=["DELETE"])
@service_required
def delete_note(session_id, note_id):
    sid, nid = _norm_session(session_id), _norm_session(note_id)
    if not sid or not nid:
        return _err("invalid_id", 400)
    try:
        student_id = _note_student_id(sid, _json().get("owner_email"))
        if not student_id:
            return _err("note_not_found", 404)
        deleted = db.session.execute(
            text("DELETE FROM student_notes WHERE note_id = :nid AND student_id = :stid AND session_id = :sid"),
            {"nid": nid, "stid": student_id, "sid": sid},
        )
        db.session.commit()
        if not deleted.rowcount:
            return _err("note_not_found", 404)
        return jsonify({"status": "deleted"})
    except SQLAlchemyError:
        return _db_error("delete_note")


@internal_sync_bp.route("/sessions/<session_id>/summary", methods=["GET"])
@service_required
def load_summary(session_id):
    sid = _norm_session(session_id)
    if not sid:
        return _err("invalid_session_id", 400)
    try:
        if not _session_row(sid):
            return _err("session_not_found", 404)
        latest = db.session.execute(
            text(
                """
                SELECT v.summary_data FROM lesson_summary_versions v
                JOIN lesson_summaries ls ON ls.summary_id = v.summary_id
                WHERE ls.session_id = :sid AND ls.model_name IS DISTINCT FROM :focus
                ORDER BY ls.updated_at DESC, v.version_number DESC LIMIT 1
                """
            ),
            {"sid": sid, "focus": FOCUS_MODEL},
        ).scalar()
        if isinstance(latest, str):
            try:
                latest = json.loads(latest)
            except ValueError:
                latest = None
        notes = db.session.execute(
            text(
                """
                SELECT CAST(n.note_id AS TEXT) AS note_id, st.email, n.title, n.content, n.source_type,
                       n.is_pinned, n.updated_at
                FROM student_notes n JOIN students st ON st.student_id = n.student_id
                WHERE n.session_id = :sid
                ORDER BY n.updated_at
                """
            ),
            {"sid": sid},
        ).mappings().all()
        return jsonify({
            "summary": latest if isinstance(latest, dict) else None,
            "notes": [
                {"note_id": r["note_id"], "owner_email": r["email"], "title": r["title"], "content": r["content"],
                 "source_type": r["source_type"], "is_pinned": bool(r["is_pinned"]), "updated_at": _iso(r["updated_at"])}
                for r in notes
            ],
        })
    except SQLAlchemyError:
        return _db_error("load_summary")


@internal_sync_bp.route("/sessions/<session_id>/question-authors", methods=["GET"])
@service_required
def question_authors(session_id):
    """Tên sinh viên đặt từng câu hỏi — CHỈ ai-service gọi (rồi chỉ trả cho giảng viên). Sinh viên không bao giờ
    nhận dữ liệu này nên vẫn ẩn danh với nhau. Khóa là id câu hỏi phía client (client_ref)."""
    sid = _norm_session(session_id)
    if not sid:
        return _err("invalid_session_id", 400)
    try:
        if not _session_row(sid):
            return _err("session_not_found", 404)
        rows = db.session.execute(
            text(
                """
                SELECT COALESCE(q.client_ref, CAST(q.question_id AS TEXT)) AS id, st.full_name, st.email
                FROM questions q
                JOIN student_sessions ss ON ss.student_session_id = q.student_session_id
                JOIN students st ON st.student_id = ss.student_id
                WHERE q.session_id = :sid AND q.status <> 'CLOSED'
                """
            ),
            {"sid": sid},
        ).mappings().all()
        with_email = request.args.get("include") == "email"  # ai-service dùng để kiểm "câu hỏi của chính mình"
        return jsonify({"authors": {
            r["id"]: ({"name": r["full_name"], "email": r["email"]} if with_email else {"name": r["full_name"]})
            for r in rows
        }})
    except SQLAlchemyError:
        return _db_error("question_authors")

