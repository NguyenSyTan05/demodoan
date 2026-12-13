"""Kiểm tra cột/bảng tùy chọn để mã mới chạy được cả khi DB chưa áp dụng migration.

Khác bản của nhóm:
- Dùng SQLAlchemy inspector nên chạy được cả PostgreSQL lẫn SQLite (test).
- Kết quả "không có" cũng được nhớ nhưng chỉ NEGATIVE_TTL_S giây, nên áp dụng migration xong là dùng được
  sau vài chục giây mà không cần restart; không còn truy vấn information_schema ở mỗi request.
- Thiếu một thứ có trong `OPTIONAL_SCHEMA` thì ghi cảnh báo **một lần** kèm số migration cần áp dụng, thay vì im lặng.
- `missing_migrations()` liệt kê migration còn thiếu (dùng khi khởi động và ở `/ready`).
"""

import logging
import threading
import time

from sqlalchemy import inspect

from extensions import db

logger = logging.getLogger("classbridge.schema")

NEGATIVE_TTL_S = 30.0

# (bảng, cột hoặc None) -> migration tạo ra nó.
OPTIONAL_SCHEMA = {
    ("classes", "course_type"): "006_class_timetable_fields",
    ("class_schedules", "location"): "006_class_timetable_fields",
    ("classes", "custom_course_type"): "007_custom_course_type",
    ("class_roster_fields", None): "008_class_roster",
    ("class_roster_students", None): "008_class_roster",
    ("assessment_contents", None): "009_assessment_content",
    ("student_sessions", "kicked_at"): "010_student_session_kick",
    ("sessions", "presenting_file_id"): "011_session_presenting_file",
    ("domain_keywords", "term_key"): "012_specialized_keywords",
    ("learning_content_jobs", None): "013_keyword_document_index",
    ("lecturers", "contact_email"): "020_account_profile_fields",
    ("lecturers", "birth_date"): "020_account_profile_fields",
    ("lecturers", "gender"): "020_account_profile_fields",
    ("students", "contact_email"): "020_account_profile_fields",
    ("students", "birth_date"): "020_account_profile_fields",
    ("students", "gender"): "020_account_profile_fields",
}

_present = set()           # đã thấy có: nhớ mãi
_absent = {}               # chưa thấy: key -> thời điểm hết hạn nhớ
_warned = set()
_lock = threading.Lock()


def clear_cache():
    with _lock:
        _present.clear()
        _absent.clear()
        _warned.clear()


def _lookup(table, column):
    key = (table, column)
    with _lock:
        if key in _present:
            return True
        expires = _absent.get(key)
        if expires is not None and expires > time.monotonic():
            return False

    inspector = inspect(db.session.connection())
    if column is None:
        found = inspector.has_table(table)
    else:
        found = inspector.has_table(table) and any(c["name"] == column for c in inspector.get_columns(table))

    with _lock:
        if found:
            _present.add(key)
            _absent.pop(key, None)
        else:
            _absent[key] = time.monotonic() + NEGATIVE_TTL_S
            migration = OPTIONAL_SCHEMA.get(key)
            if migration and key not in _warned:
                _warned.add(key)
                what = f"{table}.{column}" if column else table
                logger.warning("Thiếu %s trong DB — hãy áp dụng backend/migrations/%s.sql (tính năng liên quan bị tắt)", what, migration)
    return found


def has_column(table, column):
    return _lookup(table, column)


def has_table(table):
    return _lookup(table, None)


def missing_migrations():
    """Danh sách migration (theo tên file, không đuôi) mà DB còn thiếu, đã sắp xếp."""
    missing = set()
    for (table, column), migration in OPTIONAL_SCHEMA.items():
        if not _lookup(table, column):
            missing.add(migration)
    return sorted(missing)
