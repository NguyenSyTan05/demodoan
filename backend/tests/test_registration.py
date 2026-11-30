import time

import pytest
from sqlalchemy import text

import routes.register_account_student as registration_route
from verification_service import verification_challenges


PASSWORD = "Safe-Registration-902!"


@pytest.fixture()
def registration_setup(client, monkeypatch):
    """Keep registration tests on the existing in-memory SQLite harness."""
    verification_challenges.clear()
    session = registration_route.db.session()
    original_execute = session.execute

    def sqlite_execute(statement, *args, **kwargs):
        # Production takes a PostgreSQL advisory lock; it is unrelated to these
        # endpoint assertions and is not supported by the SQLite test database.
        if "pg_advisory_xact_lock" in str(statement):
            return None
        return original_execute(statement, *args, **kwargs)

    monkeypatch.setattr(session, "execute", sqlite_execute)

    def add_verified_challenge(challenge_id, email, verified=True):
        verification_challenges[challenge_id] = {
            "email": email,
            "verified": verified,
            "expires_at": time.monotonic() + 600,
        }

    yield client, add_verified_challenge
    verification_challenges.clear()


def registration_payload(**overrides):
    payload = {
        "fullName": "Test Account",
        "email": "new-account@example.com",
        "password": PASSWORD,
        "confirmPassword": PASSWORD,
        "role": "student",
        "studentCode": "12345678901",
        "challengeId": "verified-challenge",
    }
    payload.update(overrides)
    return payload


def test_student_registration_accepts_exactly_11_digit_student_code(registration_setup):
    client, add_challenge = registration_setup
    add_challenge("verified-challenge", "new-account@example.com")

    response = client.post("/auth/register", json=registration_payload())

    assert response.status_code == 201
    assert response.get_json()["role"] == "student"
    saved_code = registration_route.db.session.execute(
        text("SELECT student_code FROM students WHERE email = :email"),
        {"email": "new-account@example.com"},
    ).scalar_one()
    assert saved_code == "12345678901"


@pytest.mark.parametrize("student_code", ["1234567890", "123456789012", "1234567890a"])
def test_student_registration_rejects_non_11_digit_code(registration_setup, student_code):
    client, _ = registration_setup

    response = client.post(
        "/auth/register",
        json=registration_payload(studentCode=student_code),
    )

    assert response.status_code == 400
    assert response.get_json()["message"] == "Student ID must contain exactly 11 digits."


def test_verified_lecturer_can_register_without_lecturer_code_and_returns_lecturer_role(
    registration_setup,
):
    client, add_challenge = registration_setup
    email = "new-lecturer@example.com"
    add_challenge("lecturer-challenge", email)
    payload = registration_payload(
        email=email,
        role="lecturer",
        challengeId="lecturer-challenge",
    )
    payload.pop("studentCode")

    response = client.post("/auth/register", json=payload)

    assert response.status_code == 201
    assert response.get_json()["success"] is True
    assert response.get_json()["role"] == "lecturer"
    assert registration_route.db.session.execute(
        text("SELECT COUNT(*) FROM lecturers WHERE email = :email"),
        {"email": email},
    ).scalar_one() == 1


@pytest.mark.parametrize("challenge_id", [None, "unverified-challenge"])
def test_registration_rejects_missing_or_unverified_email_challenge(
    registration_setup, challenge_id
):
    client, add_challenge = registration_setup
    if challenge_id:
        add_challenge(challenge_id, "new-account@example.com", verified=False)

    response = client.post(
        "/auth/register",
        json=registration_payload(challengeId=challenge_id),
    )

    assert response.status_code == 400
    assert "Verify your email" in response.get_json()["message"]


@pytest.mark.parametrize("role", ["admin", "owner"])
def test_registration_rejects_admin_and_arbitrary_roles(registration_setup, role):
    client, _ = registration_setup

    response = client.post("/auth/register", json=registration_payload(role=role))

    assert response.status_code == 400
    assert response.get_json()["message"] == "Select a valid account role."
