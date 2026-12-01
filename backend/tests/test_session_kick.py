"""Giảng viên mời sinh viên ra khỏi buổi học (docs/KE_HOACH_KICK.md, Bước 2).

Dùng lại dữ liệu và bộ chuyển SQL PostgreSQL -> SQLite của test_session_closed.py.
"""
import pytest
from sqlalchemy import text

import session_kick
from extensions import db
from test_session_closed import LIVE_SID, OTHER_ENDED_SID, SCHEDULED_SID, pg_sql_on_sqlite, seeded  # noqa: F401

GV = ("giang_vien", "gv@example.com")
GV_OTHER = ("giang_vien", "gv2@example.com")
SV = ("sinh_vien", "sv@example.com")


@pytest.fixture()
def notified(monkeypatch):
    calls = []
    monkeypatch.setattr(session_kick, "notify_ai_kick", lambda sid, email: calls.append((sid, email)))
    return calls


@pytest.fixture()
def joined(app, client, make_token, pg_sql_on_sqlite):  # noqa: F811
    r = client.post(f"/auth/student/sessions/{LIVE_SID}/join", headers=make_token(*SV))
    assert r.status_code == 200, r.get_json()
    with app.app_context():
        db.session.execute(text("UPDATE students SET student_code = 'SV001' WHERE student_id = 1"))
        db.session.commit()
    return app


def kick(client, make_token, who=GV, sid=LIVE_SID, student="1", reason="Làm ồn"):
    return client.post(f"/auth/lecturer/sessions/{sid}/participants/{student}/kick",
                       json={"reason": reason}, headers=make_token(*who))


def test_lecturer_lists_participants(client, make_token, joined):
    r = client.get(f"/auth/lecturer/sessions/{LIVE_SID}/participants", headers=make_token(*GV))
    assert r.status_code == 200
    body = r.get_json()
    assert body["kickSupported"] is True
    [p] = body["participants"]
    assert p["id"] == "1" and p["fullName"] == "SV Test" and p["studentCode"] == "SV001"
    assert p["inRoom"] is True and p["kicked"] is False
    assert "email" not in p


@pytest.mark.parametrize("who,status", [(GV_OTHER, 404), (SV, 403)])
def test_only_owner_lecturer_can_list_or_kick(client, make_token, joined, notified, who, status):
    assert client.get(f"/auth/lecturer/sessions/{LIVE_SID}/participants", headers=make_token(*who)).status_code == status
    assert kick(client, make_token, who=who).status_code == status
    assert notified == []


def test_requires_token(client, joined):
    assert client.get(f"/auth/lecturer/sessions/{LIVE_SID}/participants").status_code == 401
    assert client.post(f"/auth/lecturer/sessions/{LIVE_SID}/participants/1/kick").status_code == 401
    assert client.post(f"/auth/lecturer/sessions/{LIVE_SID}/participants/1/readmit").status_code == 401


def test_kick_blocks_student_until_readmit(app, client, make_token, joined, notified):
    r = kick(client, make_token)
    assert r.status_code == 200 and r.get_json()["kicked"] is True
    assert notified == [(LIVE_SID, "sv@example.com")]

    listed = client.get(f"/auth/lecturer/sessions/{LIVE_SID}/participants", headers=make_token(*GV)).get_json()
    [p] = listed["participants"]
    assert p["kicked"] is True and p["inRoom"] is False and p["kickReason"] == "Làm ồn"

    token = make_token(*SV)
    for response in (
        client.post(f"/auth/student/sessions/{LIVE_SID}/join", headers=token),
        client.get(f"/auth/student/sessions/{LIVE_SID}", headers=token),
        client.get(f"/auth/sessions/{LIVE_SID}/access", headers=token),
    ):
        assert response.status_code == 403
        assert response.get_json()["code"] == "session_kicked"
        assert response.get_json()["reason"] == "Làm ồn"

    r = client.post(f"/auth/lecturer/sessions/{LIVE_SID}/participants/1/readmit", headers=make_token(*GV))
    assert r.status_code == 200 and r.get_json()["kicked"] is False
    assert client.get(f"/auth/sessions/{LIVE_SID}/access", headers=token).status_code == 200
    assert client.post(f"/auth/student/sessions/{LIVE_SID}/join", headers=token).status_code == 200


def test_kick_only_while_live(app, client, make_token, joined, notified):
    with app.app_context():
        db.session.execute(text("UPDATE sessions SET status = 'ENDED' WHERE session_id = :s"), {"s": LIVE_SID})
        db.session.commit()
    assert kick(client, make_token).status_code == 409
    assert notified == []


def test_kick_unknown_or_bad_student(client, make_token, joined, notified):
    assert kick(client, make_token, student="999").status_code == 404
    assert kick(client, make_token, student="1;drop").status_code == 400
    assert kick(client, make_token, sid="not-a-uuid").status_code == 400
    assert notified == []


def test_reason_is_trimmed_and_capped(client, make_token, joined, notified):
    assert kick(client, make_token, reason="  a  " + "x" * 500).status_code == 200
    [p] = client.get(f"/auth/lecturer/sessions/{LIVE_SID}/participants", headers=make_token(*GV)).get_json()["participants"]
    assert p["kickReason"].startswith("a x") and len(p["kickReason"]) == session_kick.KICK_REASON_MAX


def test_other_students_unaffected(app, client, make_token, joined, notified):
    from werkzeug.security import generate_password_hash
    from conftest import PASSWORD
    with app.app_context():
        db.session.execute(text(
            "INSERT INTO students (student_id, full_name, email, password_hash, is_active) "
            "VALUES (4,'SV Khac','sv4@example.com',:h,1)"), {"h": generate_password_hash(PASSWORD)})
        db.session.execute(text("INSERT INTO class_members (class_id, student_id, status) VALUES ('c1', 4, 'ACTIVE')"))
        db.session.commit()
    assert kick(client, make_token).status_code == 200
    assert client.get(f"/auth/sessions/{LIVE_SID}/access", headers=make_token("sinh_vien", "sv4@example.com")).status_code == 200
