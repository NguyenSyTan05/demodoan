from flask import Blueprint, jsonify
from flask_jwt_extended import get_jwt, jwt_required
from routes.account_profile import read_and_update_profile


student_profile_bp = Blueprint("student_profile", __name__, url_prefix="/auth/student")


@student_profile_bp.route("/profile", methods=["GET", "PATCH"])
@jwt_required()
def get_student_profile():
    if get_jwt().get("role") not in {"student", "sinh_vien"}:
        return jsonify({"message": "Student account required."}), 403

    return read_and_update_profile("students")
