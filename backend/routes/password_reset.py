"""Quên mật khẩu bằng mã 6 chữ số gửi qua email.

Khác bản của nhóm (chọn 1 trong 4 số hiển thị trên trang): mã **chỉ nằm trong email**, API không bao giờ trả
mã hay đáp án. Người không có hộp thư không thể đoán trúng trong số lần cho phép.

Luồng: POST /forgot {email} -> {challengeId} ; POST /verify {challengeId, code} ; POST /reset {challengeId, password, confirmPassword}.
Thử thách lưu trong RAM của tiến trình (cùng giới hạn một worker với request_limits.py); restart thì phải xin mã lại.
"""

import hashlib
import hmac
import re
import secrets
import smtplib
import threading
import time

from flask import Blueprint, current_app, jsonify, request
from sqlalchemy import text
from werkzeug.security import check_password_hash, generate_password_hash

from email_utils import is_valid_email_format
from extensions import db
from request_limits import request_limit_exceeded
from verification_service import send_password_reset_email

password_reset_bp = Blueprint("password_reset", __name__, url_prefix="/auth/password")

CHALLENGE_TTL_S = 600
SEND_COOLDOWN_S = 60
MAX_CODE_ATTEMPTS = 5
CODE_LENGTH = 6

# challenge_id -> {email, code_hash, expires_at, attempts, verified, role}
password_reset_challenges = {}
password_reset_send_times = {}
_lock = threading.Lock()

ACCOUNT_TABLES = (
    ("students", "student"),
    ("lecturers", "lecturer"),
    ("admins", "admin"),
)
TABLES_BY_ROLE = {role: table for table, role in ACCOUNT_TABLES}
COMMON_PASSWORDS = {
    "password", "password1", "password123", "password123!", "qwerty123",
    "admin123", "welcome1", "letmein123", "iloveyou1", "abc12345",
    "12345678", "123456789", "qwerty123!", "student123!",
}
PASSWORD_RULES = (
    (r"[A-Z]", "Mật khẩu phải có chữ hoa."),
    (r"[a-z]", "Mật khẩu phải có chữ thường."),
    (r"[0-9]", "Mật khẩu phải có chữ số."),
    (r"[^A-Za-z0-9\s]", "Mật khẩu phải có ký tự đặc biệt."),
)
GENERIC_EXPIRED = "Yêu cầu đã hết hạn hoặc không hợp lệ. Hãy xin mã mới."



def password_validation_error(password, confirm_password):
    """Thông báo lỗi (tiếng Việt) nếu mật khẩu mới không đạt chính sách, ngược lại None. Dùng chung với đổi mật khẩu."""
    if not isinstance(password, str) or not 8 <= len(password) <= 64:
        return "Mật khẩu phải từ 8 đến 64 ký tự."
    for pattern, message in PASSWORD_RULES:
        if not re.search(pattern, password):
            return message
    if password.casefold() in COMMON_PASSWORDS:
        return "Hãy chọn mật khẩu ít phổ biến hơn."
    if password != confirm_password:
        return "Mật khẩu nhập lại không khớp."
    return None


def _hash_code(challenge_id, code):
    key = (current_app.config.get("SECRET_KEY") or "").encode("utf-8")
    return hmac.new(key, f"{challenge_id}:{code}".encode("utf-8"), hashlib.sha256).hexdigest()


def _new_code():
    return "".join(str(secrets.randbelow(10)) for _ in range(CODE_LENGTH))


def _active_account_role(email):
    for table, role in ACCOUNT_TABLES:
        account = db.session.execute(
            text(f"SELECT is_active FROM {table} WHERE lower(email) = :email"),
            {"email": email},
        ).mappings().first()
        if account:
            return role if account["is_active"] in (True, 1) else None
    return None


def _drop_email_challenges(email):
    for cid, item in list(password_reset_challenges.items()):
        if item["email"] == email:
            del password_reset_challenges[cid]


def _get_live_challenge(challenge_id):
    """Trả về thử thách còn hạn, hoặc None (và xóa nếu đã hết hạn). Gọi trong _lock."""
    challenge = password_reset_challenges.get(challenge_id)
    if challenge is None:
        return None
    if time.monotonic() >= challenge["expires_at"]:
        del password_reset_challenges[challenge_id]
        return None
    return challenge


@password_reset_bp.route("/forgot", methods=["POST"])
def request_password_reset():
    if request_limit_exceeded(("password-reset-request", request.remote_addr), 5, 900):
        return jsonify({"message": "Bạn yêu cầu quá nhiều lần. Vui lòng thử lại sau."}), 429

    payload = request.get_json(silent=True)
    email_value = payload.get("email") if isinstance(payload, dict) else None
    if not isinstance(email_value, str) or not is_valid_email_format(email_value):
        return jsonify({"message": "Hãy nhập địa chỉ email hợp lệ."}), 400
    email = email_value.strip().lower()

    # Giới hạn theo email (không phụ thuộc IP, vì sau tunnel mọi người có thể chung IP).
    if request_limit_exceeded(("password-reset-email", email), 3, 900):
        return jsonify({"message": "Bạn yêu cầu quá nhiều lần. Vui lòng thử lại sau."}), 429

    now = time.monotonic()
    with _lock:
        last_sent = password_reset_send_times.get(email)
        if last_sent is not None and now - last_sent < SEND_COOLDOWN_S:
            return jsonify({
                "message": "Vui lòng chờ trước khi yêu cầu mã mới.",
                "retryAfter": int(SEND_COOLDOWN_S - (now - last_sent)) + 1,
            }), 429
        password_reset_send_times[email] = now

    try:
        role = _active_account_role(email)
    except Exception:
        db.session.rollback()
        current_app.logger.exception("Password reset account lookup failed")
        return jsonify({"message": "Chức năng đặt lại mật khẩu tạm thời không khả dụng."}), 503

    # Trả lời giống hệt dù email có tồn tại hay không (không lộ danh sách tài khoản).
    challenge_id = secrets.token_urlsafe(32)
    code = _new_code()
    with _lock:
        _drop_email_challenges(email)
        password_reset_challenges[challenge_id] = {
            "email": email,
            "code_hash": _hash_code(challenge_id, code),
            "expires_at": now + CHALLENGE_TTL_S,
            "attempts": 0,
            "verified": False,
            "role": role,
        }

    if role:
        try:
            send_password_reset_email(email, code)
        except (OSError, smtplib.SMTPException, RuntimeError):
            current_app.logger.exception("Failed to send password reset email")

    return jsonify({
        "challengeId": challenge_id,
        "expiresIn": CHALLENGE_TTL_S,
        "message": "Nếu email này có tài khoản, mã đặt lại mật khẩu đã được gửi.",
    }), 202


@password_reset_bp.route("/verify", methods=["POST"])
def verify_password_reset_code():
    if request_limit_exceeded(("password-reset-verify", request.remote_addr), 20, 900):
        return jsonify({"message": "Bạn thử quá nhiều lần. Vui lòng thử lại sau."}), 429

    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"message": GENERIC_EXPIRED}), 400
    challenge_id = payload.get("challengeId")
    code = payload.get("code")
    if not isinstance(challenge_id, str) or not isinstance(code, str):
        return jsonify({"message": GENERIC_EXPIRED}), 400
    code = code.strip()

    with _lock:
        challenge = _get_live_challenge(challenge_id)
        if challenge is None or challenge["role"] is None:
            # Tài khoản không tồn tại cũng đi đường này nhưng vẫn tính lượt thử như thật.
            if challenge is not None:
                challenge["attempts"] += 1
                if challenge["attempts"] >= MAX_CODE_ATTEMPTS:
                    del password_reset_challenges[challenge_id]
                return jsonify({"verified": False, "message": "Mã không đúng."}), 400
            return jsonify({"message": GENERIC_EXPIRED}), 400
        if challenge["attempts"] >= MAX_CODE_ATTEMPTS:
            del password_reset_challenges[challenge_id]
            return jsonify({"message": "Bạn nhập sai quá nhiều lần. Hãy xin mã mới."}), 429
        if not (code.isdigit() and len(code) == CODE_LENGTH) or not hmac.compare_digest(
            _hash_code(challenge_id, code), challenge["code_hash"]
        ):
            challenge["attempts"] += 1
            left = MAX_CODE_ATTEMPTS - challenge["attempts"]
            if left <= 0:
                del password_reset_challenges[challenge_id]
                return jsonify({"message": "Bạn nhập sai quá nhiều lần. Hãy xin mã mới."}), 429
            return jsonify({"verified": False, "attemptsLeft": left, "message": "Mã không đúng."}), 400
        challenge["verified"] = True
    return jsonify({"verified": True}), 200


@password_reset_bp.route("/reset", methods=["POST"])
def reset_password():
    if request_limit_exceeded(("password-reset-complete", request.remote_addr), 10, 900):
        return jsonify({"message": "Bạn thử quá nhiều lần. Vui lòng thử lại sau."}), 429

    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"message": "Yêu cầu không hợp lệ."}), 400
    challenge_id = payload.get("challengeId")
    password = payload.get("password")
    confirm_password = payload.get("confirmPassword")
    if not isinstance(challenge_id, str):
        return jsonify({"message": "Hãy xác minh email trước khi đặt lại mật khẩu."}), 400

    with _lock:
        challenge = _get_live_challenge(challenge_id)
        if challenge is None or not challenge["verified"] or challenge["role"] not in TABLES_BY_ROLE:
            return jsonify({"message": "Hãy xác minh email trước khi đặt lại mật khẩu."}), 400
        email, role = challenge["email"], challenge["role"]

    invalid_password = password_validation_error(password, confirm_password)
    if invalid_password:
        return jsonify({"message": invalid_password}), 400

    table = TABLES_BY_ROLE[role]
    try:
        account = db.session.execute(
            text(f"SELECT password_hash FROM {table} WHERE lower(email) = :email AND is_active = TRUE"),
            {"email": email},
        ).mappings().first()
        if not account:
            db.session.rollback()
            return jsonify({"message": GENERIC_EXPIRED}), 400
        try:
            same = check_password_hash(account["password_hash"], password)
        except (TypeError, ValueError):
            same = False
        if same:
            db.session.rollback()
            return jsonify({
                "code": "password_unchanged",
                "message": "Mật khẩu mới phải khác mật khẩu hiện tại.",
            }), 400
        result = db.session.execute(
            text(f"UPDATE {table} SET password_hash = :ph WHERE lower(email) = :email AND is_active = TRUE"),
            {"ph": generate_password_hash(password), "email": email},
        )
        if result.rowcount != 1:
            db.session.rollback()
            return jsonify({"message": GENERIC_EXPIRED}), 400
        db.session.commit()
    except Exception:
        db.session.rollback()
        current_app.logger.exception("Password reset database update failed")
        return jsonify({"message": "Chức năng đặt lại mật khẩu tạm thời không khả dụng."}), 503

    with _lock:
        _drop_email_challenges(email)  # mã chỉ dùng một lần
    return jsonify({"success": True, "message": "Đã đặt lại mật khẩu."}), 200
