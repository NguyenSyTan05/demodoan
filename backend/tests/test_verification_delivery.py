from verification_service import (
    EmailValidationServiceError,
    email_validation_cache,
    send_password_reset_email,
    send_verification_email,
    verification_challenges,
    verification_send_times,
)
import verification_service
import routes.send_verification as send_verification_route


def test_verification_emails_use_english_and_include_the_code(app, monkeypatch):
    sent_messages = []
    monkeypatch.setattr(verification_service, "_send_smtp_message", sent_messages.append)
    monkeypatch.setitem(app.config, "SMTP_FROM", "classbridge@example.com")
    monkeypatch.setitem(app.config, "SMTP_USERNAME", "classbridge@example.com")

    with app.app_context():
        send_verification_email("student@example.com", -11)
        send_password_reset_email("student@example.com", 42)

    assert len(sent_messages) == 2
    registration, password_reset = sent_messages
    assert registration["Subject"] == "ClassBridge registration verification"
    assert registration["To"] == "student@example.com"
    registration_text = registration.get_body(preferencelist=("plain",)).get_content()
    assert "Your registration verification number is:\n\n-11" in registration_text
    registration_html = registration.get_body(preferencelist=("html",)).get_content()
    assert '<html lang="en">' in registration_html
    assert "Your registration verification number is" in registration_html
    assert password_reset["Subject"] == "Reset your ClassBridge password"
    assert password_reset["To"] == "student@example.com"
    reset_text = password_reset.get_body(preferencelist=("plain",)).get_content()
    assert "Your password reset verification number is:\n\n42" in reset_text
    reset_html = password_reset.get_body(preferencelist=("html",)).get_content()
    assert '<html lang="en">' in reset_html
    assert "If you did not request a password reset" in reset_html


def test_registration_code_send_continues_if_email_validation_provider_is_unavailable(
    client, monkeypatch
):
    email_validation_cache.clear()
    verification_challenges.clear()
    verification_send_times.clear()
    sent_recipients = []

    def unavailable_provider(_email):
        raise EmailValidationServiceError("email_validation_unavailable")

    monkeypatch.setattr(
        send_verification_route,
        "validate_email_deliverability",
        unavailable_provider,
    )
    monkeypatch.setattr(
        send_verification_route,
        "send_verification_email",
        lambda email, _code: sent_recipients.append(email),
    )

    response = client.post(
        "/auth/verification/send",
        json={"email": "New-Account@Example.com"},
    )

    assert response.status_code == 200
    payload = response.get_json()
    assert payload["challengeId"]
    assert len(payload["choices"]) == 4
    assert payload["expiresIn"] == 300
    assert sent_recipients == ["new-account@example.com"]
    assert verification_challenges[payload["challengeId"]]["email"] == "new-account@example.com"

    verification_challenges.clear()
    verification_send_times.clear()
    email_validation_cache.clear()
