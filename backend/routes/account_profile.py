"""Read and update the signed-in user's profile."""

import base64
import binascii
import re
from datetime import date, datetime, timedelta, timezone

from flask import Blueprint, jsonify, request
from flask_jwt_extended import get_jwt_identity
from sqlalchemy import text

from auth_utils import LECTURER_ROLE, role_required
from email_utils import is_valid_email_format
from extensions import db
from schema_features import has_column

lecturer_profile_bp = Blueprint("lecturer_profile", __name__, url_prefix="/auth/lecturer")
AVATAR_PATTERN = re.compile(r"data:image/(jpeg|png|webp);base64,([A-Za-z0-9+/]+={0,2})")
GENDERS = ("female", "male", "other", "undisclosed")
AVATAR_LIMIT = 256 * 1024
PROFILE_FIELDS = {"fullName", "contactEmail", "birthDate", "gender", "avatar"}
VIETNAM_TZ = timezone(timedelta(hours=7))  # như các module khác của dự án; không cần gói tzdata
ACCOUNT = "lower(email) = lower(:email) AND is_active = TRUE"


def _invalid(field):
    return jsonify({"code": "invalid_profile_field", "field": field}), 400


def _validate_avatar(value):
    if not isinstance(value, str) or len(value) > (AVATAR_LIMIT + 2) // 3 * 4 + 32:
        return False
    match = AVATAR_PATTERN.fullmatch(value)
    if not match:
        return False
    try:
        raw = base64.b64decode(match[2], validate=True)
    except (ValueError, binascii.Error):
        return False
    if not 12 <= len(raw) <= AVATAR_LIMIT:
        return False
    kind = match[1]
    return (
        (kind == "jpeg" and raw.startswith(b"\xff\xd8\xff") and raw.endswith(b"\xff\xd9"))
        or (kind == "png" and raw.startswith(b"\x89PNG\r\n\x1a\n") and raw.endswith(b"IEND\xaeB\x60\x82"))
        or (kind == "webp" and raw[:4] == b"RIFF" and raw[8:12] == b"WEBP"
            and int.from_bytes(raw[4:8], "little") + 8 == len(raw))
    )


@lecturer_profile_bp.route("/profile", methods=["GET", "PATCH"])
@role_required(LECTURER_ROLE)
def lecturer_profile():
    return read_and_update_profile("lecturers")


def read_and_update_profile(table):
    if request.method == "PATCH" and (request.content_length or 0) > 360_000:
        return _invalid("avatar")

    extended = all(has_column(table, key) for key in ("contact_email", "birth_date", "gender"))
    optional = "contact_email, birth_date, gender" if extended else "NULL AS contact_email, NULL AS birth_date, NULL AS gender"
    columns = "full_name, email, avatar_url, " + optional
    is_student = table == "students"
    if is_student:
        columns += ", student_code"
    else:  # mã giảng viên chỉ có sau migration 001; thiếu cột thì trả None như route cũ trong login.py
        columns += ", lecturer_code" if has_column(table, "lecturer_code") else ", NULL AS lecturer_code"
    parameters = {"email": get_jwt_identity()}

    if request.method == "PATCH":
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict) or not payload or payload.keys() - PROFILE_FIELDS:
            return _invalid("profile")
        if not extended and payload.keys() & {"contactEmail", "birthDate", "gender"}:
            return jsonify({"code": "profile_schema_unavailable"}), 409

        updates = {}
        if "fullName" in payload:
            value = payload["fullName"]
            if not isinstance(value, str) or not 1 <= len(value.strip()) <= 100:
                return _invalid("fullName")
            updates["full_name"] = value.strip()
        if "contactEmail" in payload:
            value = payload["contactEmail"]
            if not isinstance(value, str) or len(value.strip()) > 255 or (value.strip() and not is_valid_email_format(value.strip())):
                return _invalid("contactEmail")
            updates["contact_email"] = value.strip().lower() or None
        if "birthDate" in payload:
            value = payload["birthDate"]
            if not isinstance(value, str):
                return _invalid("birthDate")
            try:
                parsed = date.fromisoformat(value) if value else None
            except ValueError:
                return _invalid("birthDate")
            if parsed and (parsed.isoformat() != value or parsed < date(1900, 1, 1)
                           or parsed > datetime.now(VIETNAM_TZ).date()):
                return _invalid("birthDate")
            updates["birth_date"] = parsed
        if "gender" in payload:
            value = payload["gender"]
            if value is not None and value not in GENDERS:
                return _invalid("gender")
            updates["gender"] = value
        if "avatar" in payload:
            value = payload["avatar"]
            if value is not None and not _validate_avatar(value):
                return _invalid("avatar")
            updates["avatar_url"] = value

        assignments = ", ".join(f"{name} = :{name}" for name in updates)
        row = db.session.execute(
            text(f"UPDATE {table} SET {assignments}, updated_at = CURRENT_TIMESTAMP WHERE {ACCOUNT} RETURNING {columns}"),
            {**parameters, **updates},
        ).mappings().first()
        db.session.commit()
    else:
        row = db.session.execute(
            text(f"SELECT {columns} FROM {table} WHERE {ACCOUNT}"), parameters,
        ).mappings().first()

    if row is None:
        return jsonify({"code": "account_missing"}), 404
    return jsonify({
        "fullName": row["full_name"],
        "loginEmail": row["email"],
        "contactEmail": row["contact_email"],
        "birthDate": (row["birth_date"].isoformat() if hasattr(row["birth_date"], "isoformat") else str(row["birth_date"])) if row["birth_date"] else None,
        "gender": row["gender"],
        "avatar": row["avatar_url"],
        "extended": extended,
        **({"student_code": row["student_code"], "full_name": row["full_name"], "email": row["email"]} if is_student
           else {"lecturer_code": row["lecturer_code"]}),
    })
