from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import timetable_conflicts


VIETNAM_TZ = timezone(timedelta(hours=7))


class FakeResult:
    def __init__(self, rows):
        self.rows = rows

    def mappings(self):
        return self

    def all(self):
        return self.rows


class FakeSession:
    def __init__(self, rows):
        self.rows = rows
        self.statement = ""
        self.params = {}

    def execute(self, statement, params):
        self.statement = str(statement)
        self.params = params
        return FakeResult(self.rows)


def existing_schedule():
    return {
        "class_code": "MATH-01",
        "class_name": "Lớp Toán A",
        "course_name": "Đại số tuyến tính",
        "start_time": datetime(2026, 9, 1, 9, 0, tzinfo=VIETNAM_TZ),
        "end_time": datetime(2026, 9, 1, 10, 0, tzinfo=VIETNAM_TZ),
        "room_name": "305",
    }


def test_conflict_message_only_identifies_existing_schedule_and_class(monkeypatch):
    session = FakeSession([existing_schedule()])
    monkeypatch.setattr(timetable_conflicts, "db", SimpleNamespace(session=session))
    proposed = [
        {
            "start": datetime(2026, 9, 1, 9, 30, tzinfo=VIETNAM_TZ),
            "end": datetime(2026, 9, 1, 10, 30, tzinfo=VIETNAM_TZ),
            "label": "Buổi 2, tuần 1",
        }
    ]

    message = timetable_conflicts.find_conflicting_schedule(
        "lecturer-id",
        proposed,
    )

    assert message == {
        "code": "schedule_conflict",
        "message": "Trùng với lịch Thứ 3 2026-09-01 09:00-10:00 của lớp MATH-01 - Lớp Toán A.",
        "message_en": "Overlaps with class MATH-01 - Lớp Toán A on Tuesday, 2026-09-01 09:00-10:00.",
    }


def test_conflict_check_excludes_current_class_when_editing(monkeypatch):
    session = FakeSession([existing_schedule()])
    monkeypatch.setattr(timetable_conflicts, "db", SimpleNamespace(session=session))
    proposed = [
        {
            "start": datetime(2026, 9, 1, 9, 30, tzinfo=VIETNAM_TZ),
            "end": datetime(2026, 9, 1, 10, 30, tzinfo=VIETNAM_TZ),
            "label": "Lịch 1",
        }
    ]

    result = timetable_conflicts.find_conflicting_schedule(
        "lecturer-id",
        proposed,
        exclude_class_id="current-class-id",
    )

    assert result is not None
    assert "c.class_id <> CAST(:exclude_class_id AS uuid)" in session.statement
    assert session.params["exclude_class_id"] == "current-class-id"
