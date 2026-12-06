"""Thời khóa biểu theo tuần học: sinh buổi học, bỏ tuần hủy, lịch bổ sung, kiểm tra đầu vào, phân quyền."""
from datetime import date, datetime
from types import SimpleNamespace

import pytest
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from timetable_service import (
    TimetableError,
    _months_before,
    expand_sessions,
    parse_timetable,
)
from routes.giangvien.classes import timetable as timetable_route
import timetable_service


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch):
    class FixedDatetime(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 9, 1, tzinfo=tz)

    monkeypatch.setattr(timetable_service, "datetime", FixedDatetime)


def payload(**overrides):
    body = {
        "courseCode": "CMU-IS 482 CIS",
        "name": "Business Value & Relationship Management",
        "courseType": "lec",
        "semesterStart": "2026-08-31",
        "weekFrom": 1,
        "weekTo": 18,
        "slots": [
            {"weekday": "TU", "startTime": "09:15", "endTime": "11:15", "room": "1001A",
             "location": "254 Nguyễn Văn Linh", "mode": "OFFLINE", "cancelledWeeks": []},
            {"weekday": "TH", "startTime": "09:15", "endTime": "11:15", "room": "1001A",
             "cancelledWeeks": [9, 10, 18]},
        ],
        "extraSessions": [
            {"date": "2026-10-04", "startTime": "07:00", "endTime": "10:15", "room": "P.216"},
        ],
    }
    body.update(overrides)
    return body


def test_expand_skips_cancelled_weeks_and_adds_extras():
    sessions = expand_sessions(parse_timetable(payload()))
    assert len(sessions) == 18 + 15 + 1
    assert sessions[0]["start"].date() == date(2026, 9, 1)  # tuần 1, thứ Ba
    assert sessions[0]["start"].utcoffset().total_seconds() == 7 * 3600
    assert all(s["week"] != 9 for s in sessions if s["slotIndex"] == 1)
    assert [s["slotIndex"] for s in sessions if s["week"] is None] == [None]
    assert sessions == sorted(sessions, key=lambda s: s["start"])


def test_semester_start_is_normalised_to_monday():
    parsed = parse_timetable(payload(semesterStart="2026-09-02"))
    assert parsed["semester_start"] == date(2026, 8, 31)
    assert parsed["course_type"] == "LEC"


def test_week_one_start_cannot_be_older_than_three_months():
    assert _months_before(date(2024, 5, 31), 3) == date(2024, 2, 29)
    with pytest.raises(TimetableError, match="3 tháng"):
        parse_timetable(payload(semesterStart="2000-01-03"))


def test_only_extra_sessions_is_valid():
    sessions = expand_sessions(parse_timetable(payload(slots=[])))
    assert len(sessions) == 1


def test_custom_course_type_is_required_only_for_other():
    parsed = parse_timetable(payload(courseType="OTHER", customCourseType="  XYZ  "))
    assert parsed["course_type"] == "OTHER"
    assert parsed["custom_course_type"] == "XYZ"
    with pytest.raises(TimetableError, match="Mã loại hình khác là bắt buộc"):
        parse_timetable(payload(courseType="OTHER"))
    assert parse_timetable(payload(courseType="LEC", customCourseType="XYZ"))["custom_course_type"] == ""
    with pytest.raises(TimetableError, match="30 ký tự"):
        parse_timetable(payload(courseType="OTHER", customCourseType="X" * 31))


@pytest.mark.parametrize("start,end,conflict", [
    ("09:00", "09:30", True),
    ("09:30", "10:00", True),
    ("08:00", "12:00", True),
    ("10:00", "11:00", False),
    ("08:00", "09:00", False),
])
def test_same_day_intervals_independent_of_room(start, end, conflict):
    body = payload(extraSessions=[], slots=[
        {"weekday": "MO", "startTime": "09:00", "endTime": "10:00", "room": "A"},
        {"weekday": "MO", "startTime": start, "endTime": end, "room": "B", "location": "khác"},
    ])
    if conflict:
        with pytest.raises(TimetableError, match="trùng"):
            parse_timetable(body)
    else:
        assert len(expand_sessions(parse_timetable(body))) == 36


@pytest.mark.parametrize("cancelled,conflict", [
    ([2, 4], False),  # each slot is active in a different week within 2-3
    ([4], True),  # week 2 is active in both; cancellation outside the range is irrelevant
])
def test_overlapping_weekly_slots_require_a_common_active_week(cancelled, conflict):
    body = payload(weekFrom=2, weekTo=3, extraSessions=[], slots=[
        {"weekday": "MO", "startTime": "09:00", "endTime": "10:00", "cancelledWeeks": [3]},
        {"weekday": "MO", "startTime": "09:30", "endTime": "10:30", "cancelledWeeks": cancelled},
    ])
    if conflict:
        with pytest.raises(TimetableError, match="trùng"):
            parse_timetable(body)
    else:
        sessions = expand_sessions(parse_timetable(body))
        assert [(session["slotIndex"], session["week"]) for session in sessions] == [(0, 2), (1, 3)]


def test_overlapping_weekly_slots_identify_conflicting_session_and_week():
    body = payload(weekFrom=2, weekTo=3, extraSessions=[], slots=[
        {"weekday": "MO", "startTime": "09:00", "endTime": "10:00"},
        {"weekday": "MO", "startTime": "09:30", "endTime": "10:30"},
    ])

    with pytest.raises(TimetableError) as error:
        parse_timetable(body)

    assert str(error.value) == "Lịch trùng với buổi 1 (Thứ 2 09:00-10:00, tuần 2)."
    assert "tuần 2" in str(error.value)
    assert "09:00-10:00" in str(error.value)


def test_extra_sessions_cannot_overlap_weekly_or_other_extras():
    slot = {"weekday": "TU", "startTime": "09:00", "endTime": "10:00"}
    extra = {"date": "2026-09-01", "startTime": "09:30", "endTime": "10:30"}
    with pytest.raises(TimetableError, match="trùng"):
        expand_sessions(parse_timetable(payload(slots=[slot], extraSessions=[extra])))
    with pytest.raises(TimetableError, match="trùng"):
        expand_sessions(parse_timetable(payload(slots=[], extraSessions=[extra, extra])))
    slot["cancelledWeeks"] = [1]
    assert len(expand_sessions(parse_timetable(payload(slots=[slot], extraSessions=[extra])))) == 18
    extra["startTime"] = "10:00"
    slot["cancelledWeeks"] = []
    assert len(expand_sessions(parse_timetable(payload(slots=[slot], extraSessions=[extra])))) == 19


def test_overlapping_extra_sessions_on_the_same_date_are_rejected():
    extras = [
        {"date": "2026-09-01", "startTime": "09:00", "endTime": "10:00"},
        {"date": "2026-09-01", "startTime": "09:30", "endTime": "10:30"},
    ]
    with pytest.raises(TimetableError, match="trùng"):
        expand_sessions(parse_timetable(payload(slots=[], extraSessions=extras)))


def test_extra_session_overlapping_uncancelled_weekly_slot_is_rejected():
    slot = {"weekday": "TU", "startTime": "09:00", "endTime": "10:00"}
    extra = {"date": "2026-09-08", "startTime": "09:30", "endTime": "10:30"}
    with pytest.raises(TimetableError, match="trùng"):
        expand_sessions(
            parse_timetable(payload(
                weekFrom=2,
                weekTo=3,
                slots=[slot],
                extraSessions=[extra],
            ))
        )


@pytest.mark.parametrize(
    "extra_date,cancelled_weeks",
    [
        ("2026-09-08", [2]),  # matching Tuesday is cancelled in week 2
        ("2026-09-09", []),  # same week, but Wednesday
        ("2026-09-29", []),  # Tuesday, but outside weeks 2-3
    ],
)
def test_extra_session_does_not_conflict_without_matching_active_weekly_slot(
    extra_date, cancelled_weeks
):
    slot = {
        "weekday": "TU",
        "startTime": "09:00",
        "endTime": "10:00",
        "cancelledWeeks": cancelled_weeks,
    }
    extra = {"date": extra_date, "startTime": "09:30", "endTime": "10:30"}
    sessions = expand_sessions(
        parse_timetable(
            payload(
                weekFrom=2,
                weekTo=3,
                slots=[slot],
                extraSessions=[extra],
            )
        )
    )
    assert sum(session["slotIndex"] is None for session in sessions) == 1


def test_week_limit_and_time_ranges():
    body = payload(weekTo=60, slots=[{"weekday": "MO", "startTime": "09:00", "endTime": "10:00"}], extraSessions=[])
    assert len(expand_sessions(parse_timetable(body))) == 60
    for start, end in [("07:00", "05:00"), ("07:00", "07:00")]:
        for key in ("slots", "extraSessions"):
            item = {"weekday": "MO", "date": "2026-09-01", "startTime": start, "endTime": end}
            changes = {"slots": [], "extraSessions": []}
            changes[key] = [item]
            with pytest.raises(TimetableError, match="giờ kết thúc"):
                parse_timetable(payload(**changes))


def test_custom_type_is_persisted_and_missing_migration_fails(client, make_token, monkeypatch):
    headers = make_token("giang_vien")
    statements = []

    class FakeSession:
        def execute(self, statement, params):
            statements.append((str(statement), params))
            return SimpleNamespace(scalar_one=lambda: "test-id")

        def commit(self):
            pass

        def rollback(self):
            pass

    monkeypatch.setattr(timetable_route, "current_lecturer_id", lambda: "lecturer")
    monkeypatch.setattr(timetable_route, "db", SimpleNamespace(session=FakeSession()))
    monkeypatch.setattr(timetable_route, "has_column", lambda table, column: True)
    monkeypatch.setattr(timetable_route, "find_conflicting_schedule", lambda *args, **kwargs: None)
    monkeypatch.setattr(timetable_route, "find_conflicting_schedule", lambda *args, **kwargs: None)
    body = payload(courseType="OTHER", customCourseType="XYZ")
    response = client.post("/auth/lecturer/classes/timetable", json=body, headers=headers)
    assert response.status_code == 201
    class_sql, class_params = next((sql, params) for sql, params in statements if "INSERT INTO classes" in sql)
    assert "custom_course_type" in class_sql
    assert class_params["course_type"] == "OTHER"
    assert class_params["custom_course_type"] == "XYZ"

    statements.clear()
    monkeypatch.setattr(timetable_route, "has_column", lambda table, column: column != "custom_course_type")
    response = client.post("/auth/lecturer/classes/timetable", json=body, headers=headers)
    assert response.status_code == 503
    assert "migration 007" in response.get_json()["message"]
    assert not statements


@pytest.mark.parametrize("change", [
    {"courseCode": " "},
    {"name": None},
    {"semesterStart": "x"},
    {"weekFrom": 5, "weekTo": 3},
    {"weekTo": 99},
    {"slots": [], "extraSessions": []},
    {"slots": [{"weekday": "XX", "startTime": "09:00", "endTime": "10:00"}]},
    {"slots": [{"weekday": "MO", "startTime": "10:00", "endTime": "09:00"}]},
    {"slots": [{"weekday": "MO", "startTime": "09:00", "endTime": "10:00"},
               {"weekday": "MO", "startTime": "09:00", "endTime": "11:00"}]},
    {"extraSessions": [{"date": "bad", "startTime": "07:00", "endTime": "08:00"}]},
])
def test_invalid_input_rejected(change):
    with pytest.raises(TimetableError):
        expand_sessions(parse_timetable(payload(**change)))


def test_all_weeks_cancelled_has_no_sessions():
    body = payload(weekFrom=1, weekTo=2, extraSessions=[],
                   slots=[{"weekday": "MO", "startTime": "09:00", "endTime": "10:00", "cancelledWeeks": [1, 2]}])
    with pytest.raises(TimetableError):
        expand_sessions(parse_timetable(body))


def test_endpoint_requires_lecturer_and_validates(client, make_token):
    assert client.post("/auth/lecturer/classes/timetable", json={}).status_code == 401
    for role in ("sinh_vien", "admin"):
        r = client.post("/auth/lecturer/classes/timetable", json=payload(), headers=make_token(role))
        assert r.status_code == 403
    r = client.post("/auth/lecturer/classes/timetable", json={"courseCode": "X"}, headers=make_token("giang_vien"))
    assert r.status_code == 400
    r = client.post(
        "/auth/lecturer/classes/timetable",
        json=payload(extraSessions=[], slots=[
            {"weekday": "MO", "startTime": "09:00", "endTime": "10:00", "room": "A"},
            {"weekday": "MO", "startTime": "09:30", "endTime": "10:30", "room": "B"},
        ]),
        headers=make_token("giang_vien"),
    )
    assert r.status_code == 400


def test_endpoint_reports_conflicting_existing_class(client, make_token, monkeypatch):
    class FakeSession:
        def rollback(self):
            pass

    monkeypatch.setattr(timetable_route, "current_lecturer_id", lambda: "lecturer")
    monkeypatch.setattr(timetable_route, "db", SimpleNamespace(session=FakeSession()))
    monkeypatch.setattr(timetable_route, "has_column", lambda _table, _column: True)
    monkeypatch.setattr(
        timetable_route,
        "find_conflicting_schedule",
        lambda *_args, **_kwargs: {
            "code": "schedule_conflict",
            "message": "Trùng với lịch Thứ 2 2026-09-07 10:00-12:00 của lớp ABC-123 - Lớp A.",
            "message_en": "Overlaps with class ABC-123 - Lớp A on Monday, 2026-09-07 10:00-12:00.",
        },
    )

    response = client.post(
        "/auth/lecturer/classes/timetable",
        json=payload(
            semesterStart="2026-09-07",
            weekTo=1,
            slots=[{"weekday": "MO", "startTime": "09:00", "endTime": "11:00"}],
            extraSessions=[],
        ),
        headers=make_token("giang_vien"),
    )

    assert response.status_code == 409
    assert response.get_json()["code"] == "schedule_conflict"
    assert response.get_json()["message"] == (
        "Trùng với lịch Thứ 2 2026-09-07 10:00-12:00 của lớp ABC-123 - Lớp A."
    )
    assert response.get_json()["message_en"] == (
        "Overlaps with class ABC-123 - Lớp A on Monday, 2026-09-07 10:00-12:00."
    )


def test_internal_sync_remains_registered(app):
    assert "internal_sync" in app.blueprints


def test_endpoint_reports_database_constraint_without_leaking_details(client, make_token, monkeypatch):
    class DatabaseError(Exception):
        pgcode = "23503"

    def fail(*args):
        raise IntegrityError("SQL with sensitive data", {}, DatabaseError("internal detail"))

    monkeypatch.setattr(timetable_route, "current_lecturer_id", lambda: "lecturer")
    monkeypatch.setattr(timetable_route, "has_column", fail)
    response = client.post("/auth/lecturer/classes/timetable", json=payload(), headers=make_token("giang_vien"))
    assert response.status_code == 409
    message = response.get_json()["message"]
    assert "liên kết" in message and "Mã lỗi:" in message
    assert "sensitive" not in message and "internal detail" not in message


def test_endpoint_reports_schema_problem(client, make_token, monkeypatch):
    class DatabaseError(Exception):
        pgcode = "42703"

    # SQLAlchemy attaches the driver exception as orig on wrapped DBAPI errors.
    def fail_wrapped(*args):
        error = SQLAlchemyError()
        error.orig = DatabaseError()
        raise error

    monkeypatch.setattr(timetable_route, "current_lecturer_id", lambda: "lecturer")
    monkeypatch.setattr(timetable_route, "has_column", fail_wrapped)
    response = client.post("/auth/lecturer/classes/timetable", json=payload(), headers=make_token("giang_vien"))
    assert response.status_code == 500
    assert "migration" in response.get_json()["message"]
