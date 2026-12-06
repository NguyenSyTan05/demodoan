"""Hồ sơ tài khoản trên máy chủ: GET/PATCH /auth/{lecturer,student}/profile (thay hai route GET cũ trong login.py)."""
import base64

import pytest
from sqlalchemy import text

from extensions import db

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 12 + b"IEND\xaeB\x60\x82"
AVATAR = "data:image/png;base64," + base64.b64encode(PNG).decode()
NEW_COLUMNS = ("contact_email TEXT", "birth_date TEXT", "gender TEXT")


def token(app, role, email):
    from flask_jwt_extended import create_access_token
    with app.app_context():
        return {"Authorization": "Bearer " + create_access_token(identity=email, additional_claims={"role": role})}


def add_columns(app, table, columns):
    with app.app_context():
        for column in columns:
            db.session.execute(text(f"ALTER TABLE {table} ADD COLUMN {column}"))
        db.session.commit()
    from schema_features import clear_cache
    clear_cache()


@pytest.fixture
def basic_schema(app):
    """Chỉ thêm cột mà route luôn dùng; chưa có migration 020 (contact_email, birth_date, gender)."""
    add_columns(app, "lecturers", ("lecturer_code TEXT", "avatar_url TEXT", "updated_at TEXT"))
    add_columns(app, "students", ("updated_at TEXT",))
    with app.app_context():
        db.session.execute(text("UPDATE lecturers SET lecturer_code='GV001' WHERE email='gv@example.com'"))
        db.session.execute(text("UPDATE students SET student_code='SV001' WHERE email='sv@example.com'"))
        db.session.commit()
    return app


@pytest.fixture
def extended_schema(basic_schema):
    add_columns(basic_schema, "lecturers", NEW_COLUMNS)
    add_columns(basic_schema, "students", NEW_COLUMNS)
    return basic_schema


def test_requires_login_and_correct_role(client, basic_schema):
    for path in ("/auth/lecturer/profile", "/auth/student/profile"):
        assert client.get(path).status_code == 401
        assert client.patch(path, json={"fullName": "X"}).status_code == 401
    student = token(basic_schema, "sinh_vien", "sv@example.com")
    lecturer = token(basic_schema, "giang_vien", "gv@example.com")
    admin = token(basic_schema, "admin", "admin@example.com")
    assert client.get("/auth/lecturer/profile", headers=student).status_code == 403
    assert client.get("/auth/student/profile", headers=lecturer).status_code == 403
    assert client.get("/auth/lecturer/profile", headers=admin).status_code == 403
    assert client.get("/auth/student/profile", headers=admin).status_code == 403
    assert client.patch("/auth/lecturer/profile", headers=student, json={"fullName": "Hack"}).status_code == 403


def test_get_keeps_codes_the_old_routes_returned(client, basic_schema):
    lecturer = client.get("/auth/lecturer/profile", headers=token(basic_schema, "giang_vien", "gv@example.com")).json
    assert lecturer["lecturer_code"] == "GV001"
    assert lecturer["fullName"] == "GV Test" and lecturer["loginEmail"] == "gv@example.com"
    assert lecturer["extended"] is False and lecturer["contactEmail"] is None
    student = client.get("/auth/student/profile", headers=token(basic_schema, "sinh_vien", "sv@example.com")).json
    assert student["student_code"] == "SV001" and student["full_name"] == "SV Test" and student["email"] == "sv@example.com"


def test_patch_name_and_avatar_without_new_columns(client, basic_schema):
    headers = token(basic_schema, "sinh_vien", "sv@example.com")
    ok = client.patch("/auth/student/profile", headers=headers, json={"fullName": "  Tên Mới  ", "avatar": AVATAR})
    assert ok.status_code == 200 and ok.json["fullName"] == "Tên Mới" and ok.json["avatar"] == AVATAR
    # Chưa áp migration 020: trường mới bị từ chối rõ ràng, không lỗi 500.
    blocked = client.patch("/auth/student/profile", headers=headers, json={"gender": "male"})
    assert blocked.status_code == 409 and blocked.json == {"code": "profile_schema_unavailable"}


def test_patch_extended_fields_and_validation(client, extended_schema):
    headers = token(extended_schema, "giang_vien", "gv@example.com")
    path = "/auth/lecturer/profile"
    ok = client.patch(path, headers=headers, json={"contactEmail": "Real@Example.com", "birthDate": "1990-05-17", "gender": "female"})
    assert ok.status_code == 200
    assert ok.json["contactEmail"] == "real@example.com" and ok.json["birthDate"] == "1990-05-17"
    assert ok.json["gender"] == "female" and ok.json["extended"] is True and ok.json["lecturer_code"] == "GV001"
    assert client.get(path, headers=headers).json["contactEmail"] == "real@example.com"
    # Đăng nhập vẫn bằng email gốc, không bị đổi bởi email liên hệ.
    assert client.get(path, headers=headers).json["loginEmail"] == "gv@example.com"
    for bad in ({}, {"role": "admin"}, {"fullName": ""}, {"fullName": "x" * 101}, {"contactEmail": "không-phải-email"},
                {"birthDate": "17/05/1990"}, {"birthDate": "1800-01-01"}, {"birthDate": "2999-01-01"},
                {"gender": "robot"}, {"avatar": "data:image/png;base64,AAAA"}, {"avatar": "http://evil/x.png"},
                {"avatar": "data:image/svg+xml;base64," + base64.b64encode(b"<svg onload=1>").decode()}):
        response = client.patch(path, headers=headers, json=bad)
        assert response.status_code == 400, bad
        assert response.json["code"] == "invalid_profile_field"
    assert client.patch(path, headers=headers, json={"birthDate": "", "contactEmail": "", "gender": None}).status_code == 200
    assert client.get(path, headers=headers).json["birthDate"] is None


def test_students_cannot_touch_each_others_profile(client, extended_schema):
    """PATCH chỉ sửa tài khoản trong token; không nhận mã/email đích từ body."""
    with extended_schema.app_context():
        before = db.session.execute(text("SELECT email, full_name FROM students ORDER BY student_id")).all()
    headers = token(extended_schema, "sinh_vien", "sv@example.com")
    assert client.patch("/auth/student/profile", headers=headers, json={"fullName": "Tôi", "email": "khac@example.com"}).status_code == 400
    assert client.patch("/auth/student/profile", headers=headers, json={"fullName": "Tôi"}).status_code == 200
    with extended_schema.app_context():
        after = dict(db.session.execute(text("SELECT email, full_name FROM students")).all())
    assert after["sv@example.com"] == "Tôi"
    assert all(after[email] == name for email, name in before if email != "sv@example.com")
