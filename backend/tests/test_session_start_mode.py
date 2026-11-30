from importlib import import_module

import pytest

from test_class_edit import FakeDB, RecordingSession


SESSION_ID = "00000000-0000-0000-0000-000000000123"


@pytest.fixture
def session_routes():
    return import_module("routes.giangvien.classroom.chitiet")


@pytest.fixture
def setup_session(monkeypatch, session_routes):
    def setup(mode):
        row = {
            "id": SESSION_ID,
            "title": "Session",
            "status": "SCHEDULED",
            "deliveryMode": mode,
            "joinCode": "CODE",
            "classCode": "CLASS",
            "className": "Class",
            "startsAt": None,
            "endsAt": None,
            "startedAt": None,
            "endedAt": None,
            "studentCount": 0,
            "totalQuestions": 0,
            "unansweredQuestions": 0,
        }

        def execute(_sql, params):
            row["status"] = "LIVE"
            if "delivery_mode" in params:
                row["deliveryMode"] = params["delivery_mode"]

        db_session = RecordingSession(execute)
        monkeypatch.setattr(session_routes, "db", FakeDB(db_session))
        monkeypatch.setattr(session_routes, "_lecturer_id", lambda: "lecturer-1")
        monkeypatch.setattr(session_routes, "_get_owned_session", lambda *_args, **_kwargs: row)
        return db_session

    return setup


@pytest.mark.parametrize("mode", ["ONLINE", "OFFLINE"])
def test_start_uses_scheduled_mode(client, make_token, setup_session, mode):
    db_session = setup_session(mode)
    response = client.post(
        f"/auth/lecturer/sessions/{SESSION_ID}/start",
        headers=make_token("giang_vien"),
        json={"deliveryMode": mode},
    )
    assert response.status_code == 200
    assert response.json["session"]["deliveryMode"] == mode
    assert response.json["session"]["status"] == "live"
    assert db_session.committed


def test_start_rejects_stale_schedule_mode(client, make_token, setup_session):
    db_session = setup_session("OFFLINE")
    response = client.post(
        f"/auth/lecturer/sessions/{SESSION_ID}/start",
        headers=make_token("giang_vien"),
        json={"deliveryMode": "ONLINE"},
    )
    assert response.status_code == 409
    assert response.json["message"]
    assert db_session.rolled_back
    assert not db_session.calls


@pytest.mark.parametrize("chosen", ["ONLINE", "OFFLINE"])
def test_start_without_saved_mode_uses_the_lecturer_choice(client, make_token, setup_session, chosen):
    """Lớp tạo bằng giao diện cũ chưa đặt hình thức cho lịch: không bắt sửa lịch, nhận lựa chọn lúc bắt đầu."""
    db_session = setup_session(None)
    response = client.post(
        f"/auth/lecturer/sessions/{SESSION_ID}/start",
        headers=make_token("giang_vien"),
        json={"deliveryMode": chosen},
    )
    assert response.status_code == 200
    assert response.json["session"]["deliveryMode"] == chosen
    assert response.json["session"]["status"] == "live"
    assert db_session.committed
    assert db_session.calls[-1][1]["delivery_mode"] == chosen


def test_start_without_any_mode_is_rejected(client, make_token, setup_session):
    db_session = setup_session(None)
    response = client.post(
        f"/auth/lecturer/sessions/{SESSION_ID}/start",
        headers=make_token("giang_vien"),
        json={"deliveryMode": "HYBRID"},
    )
    assert response.status_code == 400
    assert not db_session.committed
