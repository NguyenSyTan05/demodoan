"""Nhà cung cấp kiểm tra email hết hạn mức: chỉ gọi một lần rồi bỏ qua nhanh, không chặn từng yêu cầu đăng ký."""

import pytest

import verification_service as vs


@pytest.fixture(autouse=True)
def reset_breaker():
    vs._provider_blocked.update(until=0.0, code="")
    vs.email_validation_cache.clear()
    yield
    vs._provider_blocked.update(until=0.0, code="")
    vs.email_validation_cache.clear()


def test_quota_error_is_remembered_and_not_retried(monkeypatch):
    calls = []

    def fake_remote(email):
        calls.append(email)
        raise vs.EmailValidationServiceError("email_validation_quota_exceeded")

    monkeypatch.setattr(vs, "_validate_remote", fake_remote)
    for _ in range(3):
        with pytest.raises(vs.EmailValidationServiceError) as exc:
            vs.validate_email_deliverability("a@example.com")
        assert exc.value.code == "email_validation_quota_exceeded"
    assert len(calls) == 1  # hai lần sau bỏ qua nhanh, không gọi mạng


def test_temporary_error_is_not_remembered(monkeypatch):
    calls = []

    def fake_remote(email):
        calls.append(email)
        raise vs.EmailValidationServiceError("email_validation_unavailable")

    monkeypatch.setattr(vs, "_validate_remote", fake_remote)
    for _ in range(2):
        with pytest.raises(vs.EmailValidationServiceError):
            vs.validate_email_deliverability("a@example.com")
    assert len(calls) == 2  # lỗi mạng tạm thời thì vẫn thử lại


def test_breaker_expires(monkeypatch):
    monkeypatch.setattr(vs, "_validate_remote", lambda email: (_ for _ in ()).throw(vs.EmailValidationServiceError("email_validation_rate_limited")))
    with pytest.raises(vs.EmailValidationServiceError):
        vs.validate_email_deliverability("a@example.com")
    vs._provider_blocked["until"] = 0.0  # hết hạn
    monkeypatch.setattr(vs, "_validate_remote", lambda email: "valid")
    assert vs.validate_email_deliverability("a@example.com") == "valid"


def test_success_is_unaffected(monkeypatch):
    monkeypatch.setattr(vs, "_validate_remote", lambda email: "valid")
    assert vs.validate_email_deliverability("a@example.com") == "valid"
