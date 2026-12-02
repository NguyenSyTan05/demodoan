"""Giảng viên mời sinh viên ra khỏi một buổi học (kick) — phần dùng chung.

- Đánh dấu nằm ở `student_sessions.kicked_at / kicked_by_lecturer_id / kick_reason` (migration 010).
  Chưa áp migration thì `kick_supported()` là False: không ai bị coi là bị mời ra, route kick trả 503.
- Sinh viên bị mời ra vẫn là thành viên lớp; chỉ bị chặn ở buổi đó cho tới khi giảng viên "Cho vào lại".
- Sau khi mời ra, Flask báo ai-service (`POST /internal/sessions/<sid>/kick`) để đóng ngay các WebSocket của người đó.
  Token dịch vụ ký bằng cùng SECRET_KEY (role="service", type="internal"), chạy nền, lỗi chỉ ghi log.
"""

import json
import os
import threading
import time
import uuid
from urllib.request import Request, urlopen

import jwt

from flask import current_app, jsonify
from sqlalchemy import text

from extensions import db
from schema_features import has_column

KICK_REASON_MAX = 200
KICKED_MESSAGE = "Bạn đã được giảng viên mời ra khỏi buổi học này."

KICK_BY_EMAIL_SQL = text(
    """
    SELECT ss.kick_reason
    FROM student_sessions ss
    JOIN students st ON st.student_id = ss.student_id
    WHERE ss.session_id = CAST(:session_id AS uuid)
      AND lower(st.email) = lower(:email)
      AND ss.kicked_at IS NOT NULL
    """
)
KICK_BY_STUDENT_SQL = text(
    """
    SELECT kick_reason
    FROM student_sessions
    WHERE session_id = CAST(:session_id AS uuid)
      AND student_id = CAST(:student_id AS uuid)
      AND kicked_at IS NOT NULL
    """
)


def kick_supported():
    return has_column("student_sessions", "kicked_at")


def kicked_by_email(session_id, email):
    """(True, lý do) nếu sinh viên có email này đang bị mời ra khỏi buổi; ngược lại (False, None)."""
    if not kick_supported() or not isinstance(email, str) or not email:
        return False, None
    row = db.session.execute(KICK_BY_EMAIL_SQL, {"session_id": session_id, "email": email}).first()
    return (True, row[0]) if row else (False, None)


def kicked_by_student(session_id, student_id):
    if not kick_supported():
        return False, None
    row = db.session.execute(KICK_BY_STUDENT_SQL, {"session_id": session_id, "student_id": student_id}).first()
    return (True, row[0]) if row else (False, None)


def kicked_response(reason):
    return jsonify({"code": "session_kicked", "message": KICKED_MESSAGE, "reason": reason or None}), 403


def clean_reason(value):
    if not isinstance(value, str):
        return None
    value = " ".join(value.replace("\x00", "").split())
    return value[:KICK_REASON_MAX] or None


def _post_to_ai(url, token, body):
    try:
        request = Request(
            url,
            data=json.dumps(body).encode("utf-8"),
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
            method="POST",
        )
        with urlopen(request, timeout=5) as response:  # noqa: S310 - URL lấy từ cấu hình máy chủ
            response.read()
    except Exception as error:  # noqa: BLE001 - chạy nền, không được làm hỏng thao tác của giảng viên
        print(f"[session_kick] Không báo được ai-service đóng kết nối: {error}", flush=True)


def notify_ai_kick(session_id, email):
    """Báo ai-service đóng mọi kết nối của sinh viên này trong buổi (chạy nền). Bị chặn ở Flask vẫn là chính."""
    if current_app.config.get("TESTING") or not email:
        return
    base = os.getenv("AI_SERVICE_URL", "http://127.0.0.1:8000").rstrip("/")
    now = int(time.time())
    # Cùng định dạng token dịch vụ mà ai-service dùng khi gọi Flask (core/flask_sync.py), chiều ngược lại.
    token = jwt.encode(
        {"sub": "flask", "role": "service", "type": "internal", "jti": str(uuid.uuid4()),
         "iat": now, "nbf": now, "exp": now + 60},
        current_app.config["SECRET_KEY"],
        algorithm="HS256",
    )
    threading.Thread(
        target=_post_to_ai,
        args=(f"{base}/internal/sessions/{session_id}/kick", token, {"sub": email}),
        daemon=True,
    ).start()
