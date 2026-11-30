"""Focused coverage for lecturer class edit/detail and schedule handling."""
from importlib import import_module

import pytest


class FakeResult:
    def __init__(self, *, first=None, rows=None, scalar=None):
        self.first_row = first
        self.rows = rows or []
        self.scalar = scalar

    def mappings(self):
        return self

    def first(self):
        return self.first_row

    def all(self):
        return self.rows

    def scalar_one(self):
        return self.scalar


class RecordingSession:
    def __init__(self, respond):
        self.respond = respond
        self.calls = []
        self.committed = False
        self.rolled_back = False

    def execute(self, statement, params=None):
        sql = str(statement)
        self.calls.append((sql, params or {}))
        return self.respond(sql, params or {})

    def commit(self):
        self.committed = True

    def rollback(self):
        self.rolled_back = True


class FakeDB:
    def __init__(self, session):
        self.session = session


class_id = "00000000-0000-0000-0000-000000000123"
schedule_id = "00000000-0000-0000-0000-000000000456"


def class_edit_body(*, schedules=None):
    body = {
        "name": "  Edited class  ",
        "description": "Class description",
        "classCode": "CODE-123",
        "courseCode": "COURSE-123",
        "courseName": "Course name",
        "courseType": "LEC",
    }
    if schedules is not None:
        body["schedules"] = schedules
    return body


def schedule(*, date="2026-11-30", start="09:00", end="10:00", **changes):
    value = {
        "date": date,
        "startTime": start,
        "endTime": end,
        "room": "A-101",
        "location": "",
        "meetingUrl": "",
        "mode": "OFFLINE",
        "active": True,
    }
    value.update(changes)
    return value


@pytest.fixture
def class_routes():
    return import_module("routes.giangvien.classes.class")


def test_edit_detail_returns_class_and_schedule_fields(
    client, make_token, monkeypatch, class_routes
):
    class_row = {
        "id": class_id,
        "classCode": "CODE-123",
        "name": "Edited class",
        "description": "Description",
        "courseCode": "COURSE-123",
        "courseName": "Course name",
        "courseType": "LEC",
        "customCourseType": None,
    }
    schedule_row = {
        "id": schedule_id,
        "date": "2026-11-30",
        "startTime": "09:00",
        "endTime": "10:00",
        "room": "A-101",
        "location": "",
        "meetingUrl": "",
        "status": "SCHEDULED",
        "sessionId": "session-1",
        "sessionStatus": "SCHEDULED",
        "mode": "OFFLINE",
    }

    def respond(sql, _params):
        if "FROM classes c" in sql and "LEFT JOIN courses" in sql:
            return FakeResult(first=class_row)
        assert "FROM class_schedules cs" in sql
        return FakeResult(rows=[schedule_row])

    session = RecordingSession(respond)
    monkeypatch.setattr(class_routes, "db", FakeDB(session))
    monkeypatch.setattr(class_routes, "_lecturer_id", lambda: "lecturer-1")
    monkeypatch.setattr(
        class_routes, "_class_or_404", lambda _class_id, _lecturer_id: {"class_id": class_id}
    )
    monkeypatch.setattr(class_routes, "has_column", lambda _table, _column: True)

    response = client.get(
        f"/auth/lecturer/classes/{class_id}/edit", headers=make_token("giang_vien")
    )

    assert response.status_code == 200
    assert response.get_json() == {"class": class_row, "schedules": [schedule_row]}
    assert len(session.calls) == 2


def test_edit_detail_hides_unowned_class(client, make_token, monkeypatch, class_routes):
    session = RecordingSession(lambda _sql, _params: pytest.fail("DB should not be queried"))
    monkeypatch.setattr(class_routes, "db", FakeDB(session))
    monkeypatch.setattr(class_routes, "_lecturer_id", lambda: "lecturer-1")
    monkeypatch.setattr(class_routes, "_class_or_404", lambda *_args: None)

    response = client.get(
        f"/auth/lecturer/classes/{class_id}/edit", headers=make_token("giang_vien")
    )

    assert response.status_code == 404
    assert session.calls == []


def test_edit_detail_requires_lecturer_role(client, make_token):
    url = f"/auth/lecturer/classes/{class_id}/edit"
    assert client.get(url).status_code == 401
    for role in ("sinh_vien", "admin"):
        assert client.get(url, headers=make_token(role)).status_code == 403


def test_update_hides_unowned_class(client, make_token, monkeypatch, class_routes):
    session = RecordingSession(lambda _sql, _params: pytest.fail("DB should not be queried"))
    monkeypatch.setattr(class_routes, "db", FakeDB(session))
    monkeypatch.setattr(class_routes, "_lecturer_id", lambda: "lecturer-1")
    monkeypatch.setattr(class_routes, "_class_or_404", lambda *_args: None)

    response = client.put(
        f"/auth/lecturer/classes/{class_id}",
        json=class_edit_body(schedules=[schedule()]),
        headers=make_token("giang_vien"),
    )

    assert response.status_code == 404
    assert session.calls == []


@pytest.mark.parametrize(
    "schedules",
    [
        [],
        [schedule(start="10:00", end="10:00")],
        [schedule(start="11:00", end="10:00")],
        [schedule(date="not-a-date")],
        [schedule(start="not-a-time")],
        [schedule(mode="HYBRID")],
        [schedule(active="yes")],
        [schedule(id="not-a-uuid")],
        [schedule(id=schedule_id), schedule(id=schedule_id, date="2026-12-01")],
        [schedule(room="R" * 101)],
    ],
)
def test_update_rejects_malformed_schedule_data_without_database_access(
    client, make_token, monkeypatch, class_routes, schedules
):
    session = RecordingSession(lambda _sql, _params: pytest.fail("DB should not be queried"))
    monkeypatch.setattr(class_routes, "db", FakeDB(session))

    response = client.put(
        f"/auth/lecturer/classes/{class_id}",
        json=class_edit_body(schedules=schedules),
        headers=make_token("giang_vien"),
    )

    assert response.status_code == 400
    assert session.calls == []


def test_update_requires_at_least_one_active_schedule(
    client, make_token, class_routes
):
    response = client.put(
        f"/auth/lecturer/classes/{class_id}",
        json=class_edit_body(schedules=[schedule(active=False)]),
        headers=make_token("giang_vien"),
    )
    assert response.status_code == 400
    assert "ít nhất một lịch học" in response.get_json()["message"]


def test_update_rejects_overlapping_active_schedules(
    client, make_token, class_routes
):
    response = client.put(
        f"/auth/lecturer/classes/{class_id}",
        json=class_edit_body(
            schedules=[
                schedule(),
                schedule(start="09:30", end="10:30", room="B-202"),
            ]
        ),
        headers=make_token("giang_vien"),
    )
    assert response.status_code == 400
    message = response.get_json()["message"]
    assert message == "Lịch trùng với buổi 1 (2026-11-30 09:00-10:00)."


def test_update_allows_overlapping_inactive_schedule_and_does_not_insert_it(
    client, make_token, monkeypatch, class_routes
):
    def respond(sql, params):
        if "SELECT cs.schedule_id::text AS id" in sql:
            return FakeResult(rows=[])
        if "SELECT course.course_id::text AS id" in sql:
            return FakeResult(
                first={"id": "course-1", "code": "COURSE-123", "name": "Course name", "usage_count": 1}
            )
        if "RETURNING schedule_id::text" in sql:
            return FakeResult(scalar="new-schedule")
        return FakeResult()

    session = RecordingSession(respond)
    monkeypatch.setattr(class_routes, "db", FakeDB(session))
    monkeypatch.setattr(class_routes, "_lecturer_id", lambda: "lecturer-1")
    monkeypatch.setattr(
        class_routes, "_class_or_404", lambda *_args: {"class_id": class_id}
    )
    monkeypatch.setattr(class_routes, "has_column", lambda _table, _column: True)

    response = client.put(
        f"/auth/lecturer/classes/{class_id}",
        json=class_edit_body(
            schedules=[
                schedule(),
                schedule(start="09:30", end="10:30", active=False, room="B-202"),
            ]
        ),
        headers=make_token("giang_vien"),
    )

    assert response.status_code == 200
    inserts = [(sql, params) for sql, params in session.calls if "INSERT INTO class_schedules" in sql]
    assert len(inserts) == 1
    assert inserts[0][1]["room"] == "A-101"
    assert session.committed


def test_update_requires_location_migration_when_location_is_submitted(
    client, make_token, monkeypatch, class_routes
):
    session = RecordingSession(lambda _sql, _params: FakeResult())
    monkeypatch.setattr(class_routes, "db", FakeDB(session))
    monkeypatch.setattr(class_routes, "_lecturer_id", lambda: "lecturer-1")
    monkeypatch.setattr(
        class_routes, "_class_or_404", lambda *_args: {"class_id": class_id}
    )
    monkeypatch.setattr(
        class_routes,
        "has_column",
        lambda table, column: not (table == "class_schedules" and column == "location"),
    )

    response = client.put(
        f"/auth/lecturer/classes/{class_id}",
        json=class_edit_body(schedules=[schedule(location="Room 4")]),
        headers=make_token("giang_vien"),
    )

    assert response.status_code == 503
    assert "migration 006" in response.get_json()["message"]
    assert session.calls == []  # no database mutation or schedule query


def test_update_rejects_a_schedule_set_that_is_no_longer_current(
    client, make_token, monkeypatch, class_routes
):
    def respond(sql, _params):
        assert "SELECT cs.schedule_id::text AS id" in sql
        return FakeResult(
            rows=[
                {
                    "id": schedule_id,
                    "start_time": None,
                    "end_time": None,
                    "schedule_status": "SCHEDULED",
                    "session_id": None,
                    "session_status": None,
                }
            ]
        )

    session = RecordingSession(respond)
    monkeypatch.setattr(class_routes, "db", FakeDB(session))
    monkeypatch.setattr(class_routes, "_lecturer_id", lambda: "lecturer-1")
    monkeypatch.setattr(
        class_routes, "_class_or_404", lambda *_args: {"class_id": class_id}
    )
    monkeypatch.setattr(class_routes, "has_column", lambda _table, _column: True)

    response = client.put(
        f"/auth/lecturer/classes/{class_id}",
        json=class_edit_body(schedules=[schedule()]),
        headers=make_token("giang_vien"),
    )

    assert response.status_code == 409
    assert "Danh sách lịch học đã thay đổi" in response.get_json()["message"]
    assert len(session.calls) == 1


def test_schedule_update_denies_other_roles(client, make_token):
    url = f"/auth/lecturer/classes/{class_id}"
    body = class_edit_body(schedules=[schedule()])
    assert client.put(url, json=body).status_code == 401
    for role in ("sinh_vien", "admin"):
        response = client.put(url, json=body, headers=make_token(role))
        assert response.status_code == 403


def test_class_progress_response_exposes_elapsed_and_total_occurrences(
    client, make_token, monkeypatch, class_routes
):
    monkeypatch.setattr(class_routes, "has_column", lambda *_: True)
    row = {
        "id": class_id,
        "name": "Class",
        "courseCode": "COURSE-123",
        "courseName": "Course",
        "classCode": "CODE-123",
        "description": None,
        "studentCount": 4,
        "hours": 30.0,
        "hoursLearned": 12.0,
        "totalOccurrences": 10,
        "elapsedOccurrences": 4,
        "classTime": "Thứ 2 09:00 - 10:30",
        "startTime": "09:00",
        "endTime": "10:30",
        "weekday": "Thứ 2",
    }
    session = RecordingSession(lambda _sql, _params: FakeResult(rows=[row]))
    monkeypatch.setattr(class_routes, "db", FakeDB(session))
    monkeypatch.setattr(class_routes, "_lecturer_id", lambda: "lecturer-1")

    response = client.get(
        "/auth/lecturer/classes", headers=make_token("giang_vien")
    )

    assert response.status_code == 200
    assert response.get_json()["classes"] == [row]
    sql = session.calls[0][0]
    assert 'AS "hoursLearned"' in sql
    assert 'AS "totalOccurrences"' in sql
    assert 'AS "elapsedOccurrences"' in sql
    assert "WHERE patterns.end_at <= CURRENT_TIMESTAMP" in sql
    assert "cs.status <> 'CANCELLED'" in sql
    assert "s.status = 'CANCELLED'" in sql
