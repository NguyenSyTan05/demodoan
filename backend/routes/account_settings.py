"""Preferences and password changes for the signed-in student or lecturer."""

from flask import Blueprint, current_app, jsonify, request
from flask_jwt_extended import get_jwt_identity
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from werkzeug.security import check_password_hash, generate_password_hash

from auth_utils import LECTURER_ROLE, STUDENT_ROLES, current_role, role_required
from extensions import db
from request_limits import request_limit_exceeded
from routes.password_reset import password_validation_error

account_settings_bp = Blueprint("account_settings", __name__, url_prefix="/auth/account")

def _table():
    return "lecturers" if current_role() == LECTURER_ROLE else "students"


@account_settings_bp.route("/settings", methods=["GET", "PATCH"])
@role_required(LECTURER_ROLE, *STUDENT_ROLES)
def settings():
    table = _table()
    identity = {"email": get_jwt_identity()}
    account = "lower(email) = lower(:email) AND is_active = TRUE"

    try:
        if request.method == "GET":
            language = db.session.execute(
                text(f"SELECT preferred_language FROM {table} WHERE {account}"), identity,
            ).scalar_one_or_none()
        else:
            payload = request.get_json(silent=True)
            if not isinstance(payload, dict) or set(payload) != {"language"} or payload["language"] not in ("vi", "en"):
                return jsonify({"code": "invalid_preferences"}), 400
            language = db.session.execute(
                text(f"UPDATE {table} SET preferred_language = :language WHERE {account} RETURNING preferred_language"),
                {**identity, **payload},
            ).scalar_one_or_none()
            db.session.commit()
        if language is None:
            return jsonify({"code": "account_missing"}), 404
        return jsonify({"language": language})
    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.exception("Could not access account settings")
        return jsonify({"code": "settings_unavailable"}), 503


@account_settings_bp.put("/password")
@role_required(LECTURER_ROLE, *STUDENT_ROLES)
def change_password():
    email = get_jwt_identity()
    if request_limit_exceeded(("account-password", current_role(), email.lower()), 10, 900):
        return jsonify({"code": "rate_limited"}), 429
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"code": "invalid_password"}), 400
    current = payload.get("currentPassword")
    password = payload.get("password")
    if not isinstance(current, str) or not 1 <= len(current) <= 64:
        return jsonify({"code": "invalid_current_password"}), 400
    if password_validation_error(password, payload.get("confirmPassword")):
        return jsonify({"code": "invalid_password"}), 400
    if current == password:
        return jsonify({"code": "password_unchanged"}), 400

    table = _table()
    where = "lower(email) = lower(:email) AND is_active = TRUE"
    try:
        stored = db.session.execute(
            text(f"SELECT password_hash FROM {table} WHERE {where}"), {"email": email},
        ).scalar_one_or_none()
        if not stored or not check_password_hash(stored, current):
            return jsonify({"code": "incorrect_current_password"}), 403
        result = db.session.execute(
            text(f"UPDATE {table} SET password_hash = :new_hash WHERE {where} AND password_hash = :old_hash"),
            {"email": email, "old_hash": stored, "new_hash": generate_password_hash(password)},
        )
        if result.rowcount != 1:
            db.session.rollback()
            return jsonify({"code": "password_changed_concurrently"}), 409
        db.session.commit()
        return "", 204
    except (SQLAlchemyError, ValueError):
        db.session.rollback()
        current_app.logger.exception("Could not change account password")
        return jsonify({"code": "settings_unavailable"}), 503
