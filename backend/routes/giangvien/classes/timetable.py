"""POST /auth/lecturer/classes/timetable — tạo lớp từ thời khóa biểu theo tuần học.

Tạo lớp + toàn bộ buổi học (class_schedules + sessions) theo các tuần học, bỏ tuần hủy và thêm lịch bổ sung.
Dữ liệu và cách sinh buổi học: xem timetable_service.py.
"""

import secrets
from uuid import uuid4

from flask import Blueprint, current_app, jsonify, request
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from auth_utils import LECTURER_REQUIRED_MESSAGE, LECTURER_ROLE, role_required
from extensions import db
from schema_features import has_column
from timetable_service import TimetableError, expand_sessions, parse_timetable
from timetable_conflicts import find_conflicting_schedule
from user_lookup import current_lecturer_id


lecturer_timetable_bp = Blueprint(
    "lecturer_timetable", __name__, url_prefix="/auth/lecturer/classes"
)

CLASS_CODE_PREFIX_LENGTH = 20  # classes.class_code là VARCHAR(30): tiền tố + "-" + 8 ký tự


@lecturer_timetable_bp.route("/timetable", methods=["POST"])
@role_required(LECTURER_ROLE, message=LECTURER_REQUIRED_MESSAGE)
def create_class_from_timetable():
    try:
        timetable = parse_timetable(request.get_json(silent=True))
        sessions = expand_sessions(timetable)
    except TimetableError as error:
        return jsonify({"message": str(error)}), 400

    try:
        lecturer_id = current_lecturer_id()
        if not lecturer_id:
            return jsonify({"message": LECTURER_REQUIRED_MESSAGE}), 403

        has_location = has_column("class_schedules", "location")
        has_type = has_column("classes", "course_type")
        has_custom_type = has_column("classes", "custom_course_type")
        if timetable["custom_course_type"] and (not has_type or not has_custom_type):
            db.session.rollback()
            return jsonify({"message": "Cần áp dụng migration 007 để lưu mã loại hình khác."}), 503

        proposed = []
        for item in sessions:
            label = (
                f"Lịch bổ sung {item['extraIndex'] + 1}"
                if item["slotIndex"] is None
                else f"Buổi {item['slotIndex'] + 1}, tuần {item['week']}"
            )
            proposed.append({**item, "label": label})
        conflict = find_conflicting_schedule(
            lecturer_id,
            proposed,
            session=db.session,
        )
        if conflict:
            db.session.rollback()
            return jsonify({"message": conflict}), 409

        course_id = db.session.execute(
            text(
                """
                INSERT INTO courses (course_code, course_name, description)
                VALUES (:course_code, :course_name, NULLIF(:description, ''))
                ON CONFLICT (course_code)
                DO UPDATE SET course_code = EXCLUDED.course_code
                RETURNING course_id::text
                """
            ),
            {
                "course_code": timetable["course_code"],
                "course_name": timetable["name"],
                "description": timetable["description"],
            },
        ).scalar_one()

        first, last = sessions[0]["start"], sessions[-1]["start"]
        class_code = (
            f"{timetable['course_code'][:CLASS_CODE_PREFIX_LENGTH]}-{secrets.token_hex(4).upper()}"
        )
        type_column, type_value = (", course_type", ", :course_type") if has_type else ("", "")
        if has_custom_type:
            type_column += ", custom_course_type"
            type_value += ", NULLIF(:custom_course_type, '')"
        class_params = {
            "course_id": course_id,
            "lecturer_id": lecturer_id,
            "class_code": class_code,
            "class_name": timetable["name"],
            "description": timetable["description"],
            "semester": f"{first.date().isoformat()} - {last.date().isoformat()}",
            "academic_year": str(first.year) if first.year == last.year else f"{first.year}-{last.year}",
        }
        if has_type:
            class_params["course_type"] = timetable["course_type"]
        if has_custom_type:
            class_params["custom_course_type"] = timetable["custom_course_type"]
        class_id = db.session.execute(
            text(
                f"""
                INSERT INTO classes (
                    course_id, lecturer_id, class_code, class_name, description,
                    semester, academic_year, status{type_column}
                )
                VALUES (
                    CAST(:course_id AS uuid), CAST(:lecturer_id AS uuid), :class_code,
                    :class_name, NULLIF(:description, ''), :semester, :academic_year,
                    'ACTIVE'{type_value}
                )
                RETURNING class_id::text
                """
            ),
            class_params,
        ).scalar_one()

        schedule_rows, session_rows, created = [], [], []
        for item in sessions:
            schedule_id, session_id = str(uuid4()), str(uuid4())
            room = item["room"]
            location = item["location"]
            schedule_row = {
                "schedule_id": schedule_id,
                "class_id": class_id,
                "title": timetable["name"],
                "start_time": item["start"],
                "end_time": item["end"],
                "room": room if has_location else " · ".join(p for p in (room, location) if p)[:100],
                "lecturer_id": lecturer_id,
            }
            if has_location:
                schedule_row["location"] = location
            schedule_rows.append(schedule_row)
            session_rows.append(
                {
                    "session_id": session_id,
                    "class_id": class_id,
                    "schedule_id": schedule_id,
                    "title": timetable["name"],
                    "join_code": secrets.token_urlsafe(9),
                    "mode": item["mode"],
                }
            )
            created.append(
                {
                    "scheduleId": schedule_id,
                    "sessionId": session_id,
                    "slotIndex": item["slotIndex"],
                    "week": item["week"],
                    "date": item["start"].date().isoformat(),
                }
            )

        location_column, location_value = (
            (", location", ", NULLIF(:location, '')") if has_location else ("", "")
        )
        db.session.execute(
            text(
                f"""
                INSERT INTO class_schedules (
                    schedule_id, class_id, schedule_type, title, start_time, end_time,
                    room_name, status, created_by_lecturer_id{location_column}
                )
                VALUES (
                    CAST(:schedule_id AS uuid), CAST(:class_id AS uuid), 'CLASS', :title,
                    :start_time, :end_time, NULLIF(:room, ''), 'SCHEDULED',
                    CAST(:lecturer_id AS uuid){location_value}
                )
                """
            ),
            schedule_rows,
        )
        db.session.execute(
            text(
                """
                INSERT INTO sessions (
                    session_id, class_id, schedule_id, session_title, status, join_code, delivery_mode
                )
                VALUES (
                    CAST(:session_id AS uuid), CAST(:class_id AS uuid), CAST(:schedule_id AS uuid),
                    :title, 'SCHEDULED', :join_code, :mode
                )
                """
            ),
            session_rows,
        )
        db.session.commit()
    except IntegrityError as error:
        db.session.rollback()
        reference = uuid4().hex[:12]
        current_app.logger.exception("Timetable class creation constraint failed [%s]", reference)
        code = getattr(error.orig, "pgcode", None)
        detail = {
            "23505": "Dữ liệu bị trùng với bản ghi đã tồn tại.",
            "23503": "Dữ liệu liên kết không tồn tại hoặc đã bị xóa.",
            "23502": "Cơ sở dữ liệu yêu cầu thêm thông tin bắt buộc.",
            "23514": "Dữ liệu không đáp ứng điều kiện của cơ sở dữ liệu.",
        }.get(code, "Dữ liệu không đáp ứng ràng buộc của cơ sở dữ liệu.")
        return jsonify({"message": f"{detail} Mã lỗi: {reference}."}), 409
    except SQLAlchemyError as error:
        db.session.rollback()
        reference = uuid4().hex[:12]
        current_app.logger.exception("Failed to create class from timetable [%s]", reference)
        code = getattr(getattr(error, "orig", None), "pgcode", None)
        if code in ("42P01", "42703"):
            detail = "Cấu trúc cơ sở dữ liệu chưa phù hợp; liên hệ quản trị viên kiểm tra migration."
        elif code and code.startswith("08"):
            detail = "Không kết nối được cơ sở dữ liệu; vui lòng thử lại."
        else:
            detail = "Lỗi cơ sở dữ liệu khi tạo lớp; liên hệ quản trị viên kiểm tra nhật ký."
        return jsonify({"message": f"{detail} Mã lỗi: {reference}."}), 500

    return jsonify(
        {
            "id": class_id,
            "classCode": class_code,
            "sessionCount": len(created),
            "scheduleIds": created,
            "message": "Đã tạo lớp học.",
        }
    ), 201
