"""Lịch học của giảng viên và sinh viên.

GET    /auth/lecturer/schedule?start=&end=&types=CLASS   -> lịch trong khoảng (tối đa 62 ngày)
"""

from datetime import datetime, timedelta, timezone
from flask import Blueprint, current_app, jsonify, request
from sqlalchemy import bindparam, text
from sqlalchemy.exc import SQLAlchemyError

from auth_utils import LECTURER_REQUIRED_MESSAGE, LECTURER_ROLE, STUDENT_ROLES, role_required
from extensions import db
from routes.giangvien.classroom.classroom import _materialize_existing_recurring_sessions
from schema_features import has_column
from user_lookup import current_lecturer_id, current_student_id


lecturer_schedule_bp = Blueprint(
    "lecturer_schedule", __name__, url_prefix="/auth/lecturer"
)
student_schedule_bp = Blueprint("student_schedule", __name__, url_prefix="/auth/student")

VIETNAM_TZ = timezone(timedelta(hours=7))
SCHEDULE_TYPES = ("CLASS", "OTHER")
MAX_RANGE = timedelta(days=62)
def _select_schedule(*, student=False):
    scope = """EXISTS (
        SELECT 1 FROM class_members cm
        WHERE cm.class_id = c.class_id AND cm.student_id = CAST(:uid AS uuid)
          AND cm.status = 'ACTIVE'
    )""" if student else "c.lecturer_id = CAST(:uid AS uuid)"
    location = "cs.location" if has_column("class_schedules", "location") else "NULL::text"
    return f"""
    SELECT cs.schedule_id::text AS id, cs.schedule_type AS type, cs.title, cs.description,
           cs.room_name, {location} AS location, cs.meeting_url, cs.start_time, cs.end_time,
           cs.status, c.class_id::text AS class_id, c.class_code, c.class_name,
           l.full_name AS instructor,
           s.session_id::text AS session_id, s.status AS session_status, s.delivery_mode
    FROM class_schedules cs
    JOIN classes c ON c.class_id = cs.class_id
    JOIN lecturers l ON l.lecturer_id = c.lecturer_id
    LEFT JOIN sessions s ON s.schedule_id = cs.schedule_id
    WHERE {scope} AND c.status = 'ACTIVE'
      AND cs.status <> 'CANCELLED'
"""


def _range_sql(*, student=False):
    return text(
        _select_schedule(student=student)
        + """
      AND cs.schedule_type IN :types
      AND cs.start_time >= :start AND cs.start_time < :end
    ORDER BY cs.start_time
    """
    ).bindparams(bindparam("types", expanding=True))


def _parse_datetime(value):
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=VIETNAM_TZ)


def _serialize(row):
    return {
        "id": row["id"],
        "type": row["type"],
        "title": row["title"],
        "description": row["description"] or "",
        "roomName": row["room_name"] or "",
        "location": row["location"] or "",
        "meetingUrl": row["meeting_url"] or "",
        "startsAt": row["start_time"].isoformat(),
        "endsAt": row["end_time"].isoformat(),
        "status": row["status"],
        "classId": row["class_id"],
        "classCode": row["class_code"],
        "className": row["class_name"],
        "instructor": row["instructor"] or "",
        "sessionId": row["session_id"],
        "sessionStatus": row["session_status"],
        "deliveryMode": row["delivery_mode"],
    }


@lecturer_schedule_bp.route("/schedule", methods=["GET"])
@role_required(LECTURER_ROLE, message=LECTURER_REQUIRED_MESSAGE)
def list_schedule():
    start = _parse_datetime(request.args.get("start"))
    end = _parse_datetime(request.args.get("end"))
    if not start or not end or end <= start or end - start > MAX_RANGE:
        return jsonify({"message": "Khoảng thời gian không hợp lệ."}), 400

    requested = [t.strip().upper() for t in (request.args.get("types") or "CLASS").split(",")]
    types = [t for t in requested if t in SCHEDULE_TYPES]
    if not types:
        return jsonify({"message": "Loại lịch không hợp lệ."}), 400

    try:
        lecturer_id = current_lecturer_id()
        if not lecturer_id:
            return jsonify({"message": LECTURER_REQUIRED_MESSAGE}), 403
        if "CLASS" in types:
            _materialize_existing_recurring_sessions(lecturer_id)
            db.session.commit()
        rows = db.session.execute(
            _range_sql(), {"uid": lecturer_id, "types": types, "start": start, "end": end}
        ).mappings().all()
    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.exception("Failed to load lecturer schedule")
        return jsonify({"message": "Không thể tải lịch học."}), 500

    return jsonify({"items": [_serialize(row) for row in rows]})


@student_schedule_bp.get("/schedule")
@role_required(*STUDENT_ROLES, message="Chỉ sinh viên mới xem được lịch học.")
def list_student_schedule():
    start = _parse_datetime(request.args.get("start"))
    end = _parse_datetime(request.args.get("end"))
    if not start or not end or end <= start or end - start > MAX_RANGE:
        return jsonify({"message": "Khoảng thời gian không hợp lệ."}), 400
    try:
        student_id = current_student_id()
        if not student_id:
            return jsonify({"message": "Không tìm thấy tài khoản sinh viên."}), 403
        rows = db.session.execute(
            _range_sql(student=True), {"uid": student_id, "types": ["CLASS"], "start": start, "end": end}
        ).mappings().all()
        return jsonify({"items": [_serialize(row) for row in rows]})
    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.exception("Failed to load student schedule")
        return jsonify({"message": "Không thể tải lịch học."}), 500
