"""Danh sách sinh viên trong một buổi học và mời ra / cho vào lại (docs/KE_HOACH_KICK.md).

GET  /auth/lecturer/sessions/<sid>/participants
POST /auth/lecturer/sessions/<sid>/participants/<student_id>/kick     {reason?}
POST /auth/lecturer/sessions/<sid>/participants/<student_id>/readmit

Chỉ giảng viên phụ trách lớp của buổi đó. Mời ra chỉ khi buổi đang LIVE; cho vào lại thì lúc nào cũng được.
"""

from uuid import UUID

from flask import Blueprint, current_app, jsonify, request
from flask_jwt_extended import get_jwt_identity
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from auth_utils import LECTURER_REQUIRED_MESSAGE, LECTURER_ROLE, role_required
from extensions import db
import session_kick

lecturer_session_participants_bp = Blueprint(
    "lecturer_session_participants", __name__, url_prefix="/auth/lecturer/sessions"
)

OWNED_SESSION_SQL = text(
    """
    SELECT s.status, CAST(l.lecturer_id AS TEXT) AS lecturer_id
    FROM sessions s
    JOIN classes c ON c.class_id = s.class_id
    JOIN lecturers l ON l.lecturer_id = c.lecturer_id
    WHERE s.session_id = CAST(:session_id AS uuid)
      AND lower(l.email) = lower(:email)
      AND l.is_active = TRUE
    """
)

PARTICIPANTS_SQL = text(
    """
    SELECT
        CAST(st.student_id AS TEXT) AS id,
        st.full_name AS full_name,
        st.student_code AS student_code,
        st.avatar_url AS avatar_url,
        ss.joined_at AS joined_at,
        ss.last_active_at AS last_active_at,
        ss.is_active AS is_active,
        ss.kicked_at AS kicked_at,
        ss.kick_reason AS kick_reason
    FROM student_sessions ss
    JOIN students st ON st.student_id = ss.student_id
    WHERE ss.session_id = CAST(:session_id AS uuid)
    ORDER BY st.full_name
    """
)

PARTICIPANT_SQL = text(
    """
    SELECT st.email AS email, ss.kicked_at AS kicked_at
    FROM student_sessions ss
    JOIN students st ON st.student_id = ss.student_id
    WHERE ss.session_id = CAST(:session_id AS uuid)
      AND CAST(st.student_id AS TEXT) = :student_id
    """
)

KICK_SQL = text(
    """
    UPDATE student_sessions
    SET kicked_at = CURRENT_TIMESTAMP,
        kicked_by_lecturer_id = CAST(:lecturer_id AS uuid),
        kick_reason = :reason,
        is_active = FALSE,
        left_at = CURRENT_TIMESTAMP
    WHERE session_id = CAST(:session_id AS uuid)
      AND CAST(student_id AS TEXT) = :student_id
    """
)

READMIT_SQL = text(
    """
    UPDATE student_sessions
    SET kicked_at = NULL, kicked_by_lecturer_id = NULL, kick_reason = NULL
    WHERE session_id = CAST(:session_id AS uuid)
      AND CAST(student_id AS TEXT) = :student_id
    """
)


def _iso(value):
    if value is None:
        return None
    return value.isoformat() if hasattr(value, "isoformat") else str(value)


def _session_id(raw):
    try:
        return str(UUID(raw))
    except (ValueError, TypeError, AttributeError):
        return None


def _student_id(raw):
    # UUID trên PostgreSQL; chỉ nhận chuỗi ngắn gồm chữ, số và gạch ngang để không lọt dữ liệu lạ vào truy vấn.
    if not isinstance(raw, str) or not 0 < len(raw) <= 64 or not all(ch.isalnum() or ch == "-" for ch in raw):
        return None
    return raw.lower()


def _owned_session(session_id):
    email = get_jwt_identity()
    if not isinstance(email, str) or not email:
        return None
    return db.session.execute(OWNED_SESSION_SQL, {"session_id": session_id, "email": email}).mappings().first()


NOT_FOUND = ({"message": "Không tìm thấy buổi học hoặc bạn không phụ trách lớp này."}, 404)
UNSUPPORTED = ({"message": "Máy chủ chưa cập nhật CSDL cho tính năng này (migration 010).", "code": "kick_unavailable"}, 503)


@lecturer_session_participants_bp.route("/<session_id>/participants", methods=["GET"])
@role_required(LECTURER_ROLE, message=LECTURER_REQUIRED_MESSAGE)
def list_participants(session_id):
    normalized = _session_id(session_id)
    if not normalized:
        return jsonify({"message": "Mã buổi học không hợp lệ."}), 400
    try:
        if not _owned_session(normalized):
            return jsonify(NOT_FOUND[0]), NOT_FOUND[1]
        supported = session_kick.kick_supported()
        statement = PARTICIPANTS_SQL
        if not supported:
            statement = text(
                PARTICIPANTS_SQL.text.replace("ss.kicked_at AS kicked_at", "NULL AS kicked_at")
                .replace("ss.kick_reason AS kick_reason", "NULL AS kick_reason")
            )
        rows = db.session.execute(statement, {"session_id": normalized}).mappings().all()
    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.exception("Lecturer participants lookup failed")
        return jsonify({"message": "Không tải được danh sách sinh viên lúc này."}), 500

    participants = [
        {
            "id": row["id"],
            "fullName": row["full_name"],
            "studentCode": row["student_code"],
            "avatarUrl": row["avatar_url"],
            "joinedAt": _iso(row["joined_at"]),
            "lastActiveAt": _iso(row["last_active_at"]),
            "inRoom": bool(row["is_active"]) and row["kicked_at"] is None,
            "kicked": row["kicked_at"] is not None,
            "kickedAt": _iso(row["kicked_at"]),
            "kickReason": row["kick_reason"],
        }
        for row in rows
    ]
    return jsonify({"participants": participants, "kickSupported": supported})


def _change(session_id, student_id, action):
    normalized = _session_id(session_id)
    student = _student_id(student_id)
    if not normalized or not student:
        return jsonify({"message": "Mã buổi học hoặc mã sinh viên không hợp lệ."}), 400
    if not session_kick.kick_supported():
        return jsonify(UNSUPPORTED[0]), UNSUPPORTED[1]
    body = request.get_json(silent=True) or {}
    try:
        owned = _owned_session(normalized)
        if not owned:
            return jsonify(NOT_FOUND[0]), NOT_FOUND[1]
        target = db.session.execute(
            PARTICIPANT_SQL, {"session_id": normalized, "student_id": student}
        ).mappings().first()
        if not target:
            return jsonify({"message": "Sinh viên này chưa vào buổi học."}), 404
        if action == "kick":
            if str(owned["status"] or "").upper() != "LIVE":
                return jsonify({"message": "Chỉ mời ra được khi buổi học đang diễn ra."}), 409
            db.session.execute(KICK_SQL, {
                "session_id": normalized,
                "student_id": student,
                "lecturer_id": owned["lecturer_id"],
                "reason": session_kick.clean_reason(body.get("reason")),
            })
        else:
            db.session.execute(READMIT_SQL, {"session_id": normalized, "student_id": student})
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.exception("Lecturer participant %s failed", action)
        return jsonify({"message": "Không thực hiện được lúc này."}), 500

    if action == "kick":
        session_kick.notify_ai_kick(normalized, target["email"])
    return jsonify({"success": True, "kicked": action == "kick"})


@lecturer_session_participants_bp.route("/<session_id>/participants/<student_id>/kick", methods=["POST"])
@role_required(LECTURER_ROLE, message=LECTURER_REQUIRED_MESSAGE)
def kick_participant(session_id, student_id):
    return _change(session_id, student_id, "kick")


@lecturer_session_participants_bp.route("/<session_id>/participants/<student_id>/readmit", methods=["POST"])
@role_required(LECTURER_ROLE, message=LECTURER_REQUIRED_MESSAGE)
def readmit_participant(session_id, student_id):
    return _change(session_id, student_id, "readmit")
