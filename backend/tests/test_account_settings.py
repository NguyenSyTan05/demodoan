from sqlalchemy import text
import pytest

from extensions import db
from conftest import PASSWORD


@pytest.fixture
def preferences_schema(app):
    with app.app_context():
        for table in ("students", "lecturers"):
            db.session.execute(text(f"ALTER TABLE {table} ADD COLUMN preferred_language TEXT NOT NULL DEFAULT 'vi'"))
        db.session.commit()
    return app


def token(app, role, email):
    from flask_jwt_extended import create_access_token
    with app.app_context():
        return {"Authorization": "Bearer " + create_access_token(identity=email, additional_claims={"role": role})}


def test_settings_storage_and_permissions(client, preferences_schema):
    path = "/auth/account/settings"
    student = token(preferences_schema, "sinh_vien", "sv@example.com")
    lecturer = token(preferences_schema, "giang_vien", "gv@example.com")
    admin = token(preferences_schema, "admin", "admin@example.com")
    assert client.get(path).status_code == 401
    assert client.get(path, headers=admin).status_code == 403
    assert client.get(path, headers=student).json == {"language": "vi"}
    assert client.patch(path, headers=student, json={"language": "en", "sound": True}).status_code == 400
    assert client.patch(path, headers=student, json={"language": "de"}).status_code == 400
    assert client.patch(path, headers=student, json={"email": "gv@example.com", "language": "en"}).status_code == 400
    assert client.patch(path, headers=student, json={"language": "en"}).json == {"language": "en"}
    assert client.get(path, headers=student).json == {"language": "en"}
    assert client.get(path, headers=lecturer).json == {"language": "vi"}


@pytest.mark.parametrize(("role", "email"), [("sinh_vien", "sv@example.com"), ("giang_vien", "gv@example.com")])
def test_password_validation_and_login(client, preferences_schema, role, email):
    path = "/auth/account/password"
    headers = token(preferences_schema, role, email)
    password = "NewPass-123!"
    assert client.put(path, headers=headers, json={"currentPassword": "wrong", "password": password, "confirmPassword": password}).status_code == 403
    assert client.put(path, headers=headers, json={"currentPassword": PASSWORD, "password": password, "confirmPassword": "other"}).status_code == 400
    assert client.put(path, headers=headers, json={"currentPassword": PASSWORD, "password": PASSWORD, "confirmPassword": PASSWORD}).status_code == 400
    assert client.put(path, headers=headers, json={"currentPassword": PASSWORD, "password": password, "confirmPassword": password}).status_code == 204
    assert client.post("/auth/login", json={"email": email, "password": PASSWORD}).status_code == 401
    assert client.post("/auth/login", json={"email": email, "password": password}).status_code == 200
