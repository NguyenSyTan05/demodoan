"""Quên mật khẩu: mã chỉ nằm trong email, không đoán được, dùng một lần."""

import pytest

from conftest import PASSWORD
from routes import password_reset as pr

NEW_PASSWORD = "Brand-New-Pass-9!"


@pytest.fixture(autouse=True)
def clean_state(monkeypatch):
    pr.password_reset_challenges.clear()
    pr.password_reset_send_times.clear()
    sent = []
    monkeypatch.setattr(pr, "send_password_reset_email", lambda email, code: sent.append((email, code)))
    yield sent
    pr.password_reset_challenges.clear()
    pr.password_reset_send_times.clear()


def forgot(client, email="sv@example.com"):
    return client.post("/auth/password/forgot", json={"email": email})


def verify(client, challenge_id, code):
    return client.post("/auth/password/verify", json={"challengeId": challenge_id, "code": code})


def reset(client, challenge_id, password=NEW_PASSWORD, confirm=None):
    return client.post("/auth/password/reset", json={
        "challengeId": challenge_id, "password": password,
        "confirmPassword": password if confirm is None else confirm,
    })


def login(client, email, password):
    return client.post("/auth/login", json={"email": email, "password": password})


def start(client, sent, email="sv@example.com"):
    r = forgot(client, email)
    assert r.status_code == 202
    return r.get_json()["challengeId"], sent[-1][1]


def test_happy_path_changes_password(client, clean_state):
    cid, code = start(client, clean_state)
    assert verify(client, cid, code).get_json() == {"verified": True}
    assert reset(client, cid).status_code == 200
    assert login(client, "sv@example.com", NEW_PASSWORD).status_code == 200
    assert login(client, "sv@example.com", PASSWORD).status_code == 401


@pytest.mark.parametrize("email", ["sv@example.com", "gv@example.com", "admin@example.com"])
def test_works_for_every_role(client, clean_state, email):
    cid, code = start(client, clean_state, email)
    assert verify(client, cid, code).status_code == 200
    assert reset(client, cid).status_code == 200
    assert login(client, email, NEW_PASSWORD).status_code == 200


def test_response_never_contains_code_or_choices(client, clean_state):
    r = forgot(client)
    body = r.get_json()
    code = clean_state[-1][1]
    assert set(body) == {"challengeId", "expiresIn", "message"}
    assert code not in r.get_data(as_text=True)


def test_unknown_and_inactive_email_look_identical_and_send_nothing(client, clean_state):
    known = forgot(client, "sv@example.com")
    unknown = forgot(client, "nobody@example.com")
    inactive = forgot(client, "off@example.com")
    assert known.status_code == unknown.status_code == inactive.status_code == 202
    assert set(known.get_json()) == set(unknown.get_json()) == set(inactive.get_json())
    assert [e for e, _ in clean_state] == ["sv@example.com"]


def test_unknown_email_can_never_be_verified(client, clean_state):
    cid = forgot(client, "nobody@example.com").get_json()["challengeId"]
    for guess in ("000000", "123456", "999999"):
        assert verify(client, cid, guess).status_code in (400, 429)
    assert reset(client, cid).status_code == 400


def test_wrong_code_is_limited_then_correct_code_is_dead(client, clean_state):
    cid, code = start(client, clean_state)
    wrong = "000000" if code != "000000" else "111111"
    statuses = [verify(client, cid, wrong).status_code for _ in range(pr.MAX_CODE_ATTEMPTS)]
    assert statuses[:-1] == [400] * (pr.MAX_CODE_ATTEMPTS - 1)
    assert statuses[-1] == 429
    assert verify(client, cid, code).status_code == 400  # mã đúng cũng không dùng được nữa
    assert reset(client, cid).status_code == 400
    assert login(client, "sv@example.com", PASSWORD).status_code == 200  # mật khẩu cũ còn nguyên


def test_brute_force_with_all_displayed_style_guesses_fails(client, clean_state):
    """Bản cũ chỉ có 4 đáp án và cho thử 5 lần: thử hết 4 số là chắc chắn đúng. Giờ 4 lần đoán không đủ."""
    cid, code = start(client, clean_state)
    guesses = [f"{n:06d}" for n in range(0, 4)]
    if code in guesses:
        guesses = [f"{n:06d}" for n in range(10, 14)]
    for g in guesses:
        assert verify(client, cid, g).get_json().get("verified") is not True
    assert reset(client, cid).status_code == 400


def test_cannot_reset_without_verifying(client, clean_state):
    cid, _ = start(client, clean_state)
    assert reset(client, cid).status_code == 400
    assert login(client, "sv@example.com", PASSWORD).status_code == 200


def test_challenge_is_one_time(client, clean_state):
    cid, code = start(client, clean_state)
    verify(client, cid, code)
    assert reset(client, cid).status_code == 200
    assert reset(client, cid, "Another-Pass-7!").status_code == 400


def test_new_request_invalidates_old_challenge(client, clean_state):
    cid1, code1 = start(client, clean_state)
    pr.password_reset_send_times.clear()
    cid2, code2 = start(client, clean_state)
    assert cid1 != cid2
    assert verify(client, cid1, code1).status_code == 400
    assert verify(client, cid2, code2).status_code == 200


def test_code_from_another_challenge_is_rejected(client, clean_state):
    cid_a, code_a = start(client, clean_state, "sv@example.com")
    cid_b, _ = start(client, clean_state, "gv@example.com")
    if code_a == clean_state[-1][1]:
        pytest.skip("hai mã trùng ngẫu nhiên")
    assert verify(client, cid_b, code_a).status_code == 400


def test_expired_challenge_rejected(client, clean_state):
    cid, code = start(client, clean_state)
    pr.password_reset_challenges[cid]["expires_at"] = 0
    assert verify(client, cid, code).status_code == 400


@pytest.mark.parametrize("bad", [None, 123456, "12345", "abcdef", "1234567", "", [], {}])
def test_malformed_code_rejected(client, clean_state, bad):
    cid, _ = start(client, clean_state)
    r = client.post("/auth/password/verify", json={"challengeId": cid, "code": bad})
    assert r.status_code in (400, 429)
    assert r.get_json().get("verified") is not True


def test_cooldown_between_requests_for_same_email(client, clean_state):
    assert forgot(client).status_code == 202
    assert forgot(client).status_code == 429


def test_per_email_rate_limit_not_bypassed_by_clearing_cooldown(client, clean_state):
    for _ in range(3):
        pr.password_reset_send_times.clear()
        assert forgot(client).status_code == 202
    pr.password_reset_send_times.clear()
    assert forgot(client).status_code == 429


@pytest.mark.parametrize("body", [None, {}, {"email": 5}, {"email": "not-an-email"}])
def test_forgot_validates_email(client, body):
    assert client.post("/auth/password/forgot", json=body).status_code == 400


def test_weak_or_unchanged_password_rejected(client, clean_state):
    cid, code = start(client, clean_state)
    verify(client, cid, code)
    assert reset(client, cid, "short1!").status_code == 400
    assert reset(client, cid, "alllowercase1!").status_code == 400
    assert reset(client, cid, NEW_PASSWORD, "Different-9!").status_code == 400
    assert reset(client, cid, PASSWORD).get_json()["code"] == "password_unchanged"
    assert reset(client, cid).status_code == 200  # thử thách vẫn dùng được sau các lần sai mật khẩu


def test_account_deactivated_after_verify_cannot_reset(client, app, clean_state):
    from sqlalchemy import text
    from extensions import db

    cid, code = start(client, clean_state)
    verify(client, cid, code)
    with app.app_context():
        db.session.execute(text("UPDATE students SET is_active = 0 WHERE email = 'sv@example.com'"))
        db.session.commit()
    assert reset(client, cid).status_code == 400
