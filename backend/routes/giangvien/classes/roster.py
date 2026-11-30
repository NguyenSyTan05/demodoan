import json
from uuid import UUID

from flask import Blueprint, current_app, jsonify, request
from flask_jwt_extended import get_jwt_identity
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from auth_utils import LECTURER_REQUIRED_MESSAGE, LECTURER_ROLE, role_required
from extensions import db


lecturer_class_roster_bp = Blueprint(
    "lecturer_class_roster", __name__, url_prefix="/auth/lecturer/classes"
)


def _roster_context(class_id):
    email = get_jwt_identity()
    if not isinstance(email, str):
        return None, (jsonify({"message": LECTURER_REQUIRED_MESSAGE}), 403)

    lecturer_id = db.session.execute(
        text(
            """
            SELECT lecturer_id::text
            FROM lecturers
            WHERE lower(email) = lower(:email) AND is_active = TRUE
            """
        ),
        {"email": email},
    ).scalar_one_or_none()
    if not lecturer_id:
        return None, (jsonify({"message": LECTURER_REQUIRED_MESSAGE}), 403)

    try:
        normalized_class_id = str(UUID(class_id))
    except (ValueError, TypeError, AttributeError):
        return None, (jsonify({"message": "Không tìm thấy lớp học."}), 404)

    owned_class = db.session.execute(
        text(
            """
            SELECT class_id::text AS id
            FROM classes
            WHERE class_id = CAST(:class_id AS uuid)
              AND lecturer_id = CAST(:lecturer_id AS uuid)
              AND status = 'ACTIVE'
            """
        ),
        {"class_id": normalized_class_id, "lecturer_id": lecturer_id},
    ).mappings().first()
    if not owned_class:
        return None, (jsonify({"message": "Không tìm thấy lớp học."}), 404)

    return {"classId": owned_class["id"], "lecturerId": lecturer_id}, None


def _field_ids(class_id):
    rows = db.session.execute(
        text(
            """
            SELECT field_id::text AS id
            FROM class_roster_fields
            WHERE class_id = CAST(:class_id AS uuid)
            """
        ),
        {"class_id": class_id},
    ).mappings().all()
    return {row["id"] for row in rows}


def _normalize_student(raw, allowed_fields):
    if not isinstance(raw, dict):
        return None, "Mỗi sinh viên cần có họ tên và mã số sinh viên."

    full_name = raw.get("fullName")
    student_code = raw.get("studentCode")
    if not isinstance(full_name, str) or not full_name.strip():
        return None, "Họ và tên là thông tin bắt buộc."
    full_name = full_name.strip()
    if len(full_name) > 100:
        return None, "Họ và tên không được vượt quá 100 ký tự."

    if not isinstance(student_code, str):
        return None, "Mã số sinh viên là thông tin bắt buộc."
    student_code = student_code.strip()
    if len(student_code) != 11 or not student_code.isascii() or not student_code.isdigit():
        return None, "Mã số sinh viên phải gồm đúng 11 chữ số."

    extra_data = raw.get("extraData") or {}
    if not isinstance(extra_data, dict):
        return None, "Thông tin bổ sung không hợp lệ."
    normalized_extra = {}
    for field_id, value in extra_data.items():
        if field_id not in allowed_fields:
            return None, "Có thông tin bổ sung không thuộc danh sách trường của lớp."
        if value is None:
            normalized_extra[field_id] = ""
            continue
        if not isinstance(value, (str, int, float)):
            return None, "Giá trị thông tin bổ sung phải là văn bản."
        text_value = str(value).strip()
        if len(text_value) > 500:
            return None, "Mỗi thông tin bổ sung không được vượt quá 500 ký tự."
        normalized_extra[field_id] = text_value

    return {
        "fullName": full_name,
        "studentCode": student_code,
        "extraData": normalized_extra,
    }, None


@lecturer_class_roster_bp.route("/<class_id>/roster", methods=["GET"])
@role_required(LECTURER_ROLE, message=LECTURER_REQUIRED_MESSAGE)
def get_class_roster(class_id):
    context, error = _roster_context(class_id)
    if error:
        return error
    try:
        fields = db.session.execute(
            text(
                """
                SELECT field_id::text AS id, field_label AS label, position
                FROM class_roster_fields
                WHERE class_id = CAST(:class_id AS uuid)
                ORDER BY position, field_label, field_id
                """
            ),
            {"class_id": context["classId"]},
        ).mappings().all()
        students = db.session.execute(
            text(
                """
                SELECT roster_student_id::text AS id, full_name AS "fullName",
                       student_code AS "studentCode", extra_data AS "extraData"
                FROM class_roster_students
                WHERE class_id = CAST(:class_id AS uuid)
                ORDER BY full_name, student_code
                """
            ),
            {"class_id": context["classId"]},
        ).mappings().all()
        return jsonify({"fields": [dict(row) for row in fields], "students": [dict(row) for row in students]})
    except SQLAlchemyError:
        current_app.logger.exception("Failed to load lecturer class roster")
        return jsonify({"message": "Không thể tải danh sách sinh viên."}), 500


@lecturer_class_roster_bp.route("/<class_id>/roster/fields", methods=["POST"])
@role_required(LECTURER_ROLE, message=LECTURER_REQUIRED_MESSAGE)
def add_class_roster_field(class_id):
    context, error = _roster_context(class_id)
    if error:
        return error
    payload = request.get_json(silent=True)
    label = payload.get("label") if isinstance(payload, dict) else None
    if not isinstance(label, str) or not label.strip():
        return jsonify({"message": "Hãy nhập tên thông tin bổ sung."}), 400
    label = label.strip()
    if len(label) > 80:
        return jsonify({"message": "Tên thông tin bổ sung không được vượt quá 80 ký tự."}), 400

    try:
        row = db.session.execute(
            text(
                """
                INSERT INTO class_roster_fields (class_id, field_label, position)
                VALUES (
                    CAST(:class_id AS uuid), :label,
                    COALESCE((
                        SELECT MAX(position) + 1 FROM class_roster_fields
                        WHERE class_id = CAST(:class_id AS uuid)
                    ), 0)
                )
                RETURNING field_id::text AS id, field_label AS label, position
                """
            ),
            {"class_id": context["classId"], "label": label},
        ).mappings().one()
        db.session.commit()
        return jsonify({"field": dict(row)}), 201
    except IntegrityError:
        db.session.rollback()
        return jsonify({"message": "Thông tin này đã có trong lớp."}), 409
    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.exception("Failed to add lecturer class roster field")
        return jsonify({"message": "Không thể thêm thông tin bổ sung."}), 500


@lecturer_class_roster_bp.route(
    "/<class_id>/roster/fields/<field_id>", methods=["DELETE"]
)
@role_required(LECTURER_ROLE, message=LECTURER_REQUIRED_MESSAGE)
def delete_class_roster_field(class_id, field_id):
    context, error = _roster_context(class_id)
    if error:
        return error
    try:
        normalized_field_id = str(UUID(field_id))
    except (ValueError, TypeError, AttributeError):
        return jsonify({"message": "Không tìm thấy thông tin bổ sung."}), 404

    try:
        deleted = db.session.execute(
            text(
                """
                DELETE FROM class_roster_fields
                WHERE field_id = CAST(:field_id AS uuid)
                  AND class_id = CAST(:class_id AS uuid)
                RETURNING field_id::text AS id
                """
            ),
            {"field_id": normalized_field_id, "class_id": context["classId"]},
        ).mappings().first()
        if not deleted:
            db.session.rollback()
            return jsonify({"message": "Không tìm thấy thông tin bổ sung."}), 404
        db.session.execute(
            text(
                """
                UPDATE class_roster_students
                SET extra_data = extra_data - CAST(:field_id AS text),
                    updated_at = CURRENT_TIMESTAMP
                WHERE class_id = CAST(:class_id AS uuid)
                """
            ),
            {"field_id": normalized_field_id, "class_id": context["classId"]},
        )
        db.session.commit()
        return jsonify({"deleted": True})
    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.exception("Failed to delete lecturer class roster field")
        return jsonify({"message": "Không thể xóa thông tin bổ sung."}), 500


@lecturer_class_roster_bp.route("/<class_id>/roster/students", methods=["POST"])
@role_required(LECTURER_ROLE, message=LECTURER_REQUIRED_MESSAGE)
def add_class_roster_student(class_id):
    context, error = _roster_context(class_id)
    if error:
        return error
    payload = request.get_json(silent=True)
    normalized, validation_error = _normalize_student(payload, _field_ids(context["classId"]))
    if validation_error:
        return jsonify({"message": validation_error}), 400

    try:
        row = db.session.execute(
            text(
                """
                INSERT INTO class_roster_students
                    (class_id, full_name, student_code, extra_data)
                VALUES (
                    CAST(:class_id AS uuid), :full_name, :student_code,
                    CAST(:extra_data AS jsonb)
                )
                RETURNING roster_student_id::text AS id
                """
            ),
            {
                "class_id": context["classId"],
                "full_name": normalized["fullName"],
                "student_code": normalized["studentCode"],
                "extra_data": json.dumps(normalized["extraData"], ensure_ascii=False),
            },
        ).mappings().one()
        db.session.commit()
        return jsonify({"studentId": row["id"]}), 201
    except IntegrityError:
        db.session.rollback()
        return jsonify({"message": "Mã số sinh viên đã có trong danh sách lớp."}), 409
    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.exception("Failed to add lecturer class roster student")
        return jsonify({"message": "Không thể thêm sinh viên."}), 500


@lecturer_class_roster_bp.route("/<class_id>/roster/import", methods=["POST"])
@role_required(LECTURER_ROLE, message=LECTURER_REQUIRED_MESSAGE)
def import_class_roster(class_id):
    context, error = _roster_context(class_id)
    if error:
        return error
    payload = request.get_json(silent=True)
    rows = payload.get("students") if isinstance(payload, dict) else None
    if not isinstance(rows, list) or not rows or len(rows) > 500:
        return jsonify({"message": "Tệp phải có từ 1 đến 500 sinh viên."}), 400

    valid_fields = _field_ids(context["classId"])
    normalized_rows = []
    seen_codes = set()
    for raw in rows:
        normalized, validation_error = _normalize_student(raw, valid_fields)
        if validation_error:
            return jsonify({"message": validation_error}), 400
        if normalized["studentCode"] in seen_codes:
            return jsonify({"message": "Tệp có mã số sinh viên bị trùng."}), 400
        seen_codes.add(normalized["studentCode"])
        normalized_rows.append(normalized)

    try:
        for student in normalized_rows:
            db.session.execute(
                text(
                    """
                    INSERT INTO class_roster_students
                        (class_id, full_name, student_code, extra_data)
                    VALUES (
                        CAST(:class_id AS uuid), :full_name, :student_code,
                        CAST(:extra_data AS jsonb)
                    )
                    ON CONFLICT (class_id, student_code) DO UPDATE
                    SET full_name = EXCLUDED.full_name,
                        extra_data = EXCLUDED.extra_data,
                        updated_at = CURRENT_TIMESTAMP
                    """
                ),
                {
                    "class_id": context["classId"],
                    "full_name": student["fullName"],
                    "student_code": student["studentCode"],
                    "extra_data": json.dumps(student["extraData"], ensure_ascii=False),
                },
            )
        db.session.commit()
        return jsonify({"importedCount": len(normalized_rows)})
    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.exception("Failed to import lecturer class roster")
        return jsonify({"message": "Không thể nhập danh sách sinh viên."}), 500


@lecturer_class_roster_bp.route(
    "/<class_id>/roster/students/<roster_student_id>", methods=["DELETE"]
)
@role_required(LECTURER_ROLE, message=LECTURER_REQUIRED_MESSAGE)
def delete_class_roster_student(class_id, roster_student_id):
    context, error = _roster_context(class_id)
    if error:
        return error
    try:
        normalized_student_id = str(UUID(roster_student_id))
    except (ValueError, TypeError, AttributeError):
        return jsonify({"message": "Không tìm thấy sinh viên."}), 404

    row = db.session.execute(
        text(
            """
            DELETE FROM class_roster_students
            WHERE roster_student_id = CAST(:student_id AS uuid)
              AND class_id = CAST(:class_id AS uuid)
            RETURNING roster_student_id
            """
        ),
        {"student_id": normalized_student_id, "class_id": context["classId"]},
    ).first()
    if not row:
        return jsonify({"message": "Không tìm thấy sinh viên."}), 404
    db.session.commit()
    return jsonify({"deleted": True})
