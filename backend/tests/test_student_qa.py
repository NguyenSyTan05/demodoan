"""Focused tests for the student Q&A feed: access control and response shaping."""
from datetime import datetime, timezone
from importlib import import_module

from sqlalchemy.exc import SQLAlchemyError


class FakeResult:
    def __init__(self, rows=()):
        self.rows = rows

    def mappings(self):
        return self

    def all(self):
        return self.rows


class RecordingSession:
    def __init__(self, respond):
        self.respond = respond
        self.calls = []
        self.rolled_back = False

    def execute(self, statement, params=None):
        sql = str(statement)
        self.calls.append((sql, params or {}))
        return self.respond(sql, params or {})

    def rollback(self):
        self.rolled_back = True


class FakeDB:
    def __init__(self, session):
        self.session = session


def _feed_rows():
    time = datetime(2026, 11, 29, 10, 0, tzinfo=timezone.utc)
    class_row = {
        "classId": "class-1", "classCode": "C-1", "className": "Class One",
        "courseName": "Course", "lecturerName": "Lecturer One",
        "sessionId": "session-1", "sessionTitle": "Lesson 1",
        "sessionStatus": "LIVE", "sessionTime": time,
    }
    question_row = {
        **class_row,
        "clientRef": "student-question-ref", "questionId": "question-uuid",
        "questionText": "What is a pointer?", "questionTime": time,
        "isAnonymous": True, "questionStatus": "ANSWERED", "isOwn": True,
        "groupId": "group-1", "groupTitle": "Pointers", "topicLabel": None,
        "groupSummary": None, "groupQuestionCount": 2, "groupStudentCount": 2,
        "answerId": "answer-1", "answerEn": "An address.", "answerVi": "",
        "answeredAt": time, "answerRespondent": "Lecturer One",
    }
    return class_row, question_row


def test_student_qa_feed_returns_enrolled_class_group_and_private_own_ref(
    client, make_token, monkeypatch
):
    routes = import_module("routes.student_classes")
    class_row, question_row = _feed_rows()

    def respond(sql, params):
        assert params == {"student_id": "student-1"}
        if "FROM questions q" in sql:
            assert "upper(cm.status) = 'ACTIVE'" in sql
            assert "q.status <> 'CLOSED'" in sql
            assert "own_session.student_id = cm.student_id" in sql
            other_question = {
                **question_row,
                "clientRef": None,
                "questionId": "other-question-uuid",
                "questionText": "What is another pointer?",
                "isOwn": False,
            }
            return FakeResult([question_row, other_question])
        assert "upper(cm.status) = 'ACTIVE'" in sql
        assert "c.status = 'ACTIVE'" in sql
        return FakeResult([class_row])

    session = RecordingSession(respond)
    monkeypatch.setattr(routes, "db", FakeDB(session))
    monkeypatch.setattr(routes, "_current_student", lambda: {"id": "student-1"})

    response = client.get(
        "/auth/student/classes/qa", headers=make_token("sinh_vien", "sv@example.com")
    )
    assert response.status_code == 200
    data = response.get_json()
    assert data["classes"] == [{
        "id": "class-1", "code": "C-1", "name": "Class One",
        "courseName": "Course", "lecturerName": "Lecturer One",
        "sessions": [{
            "id": "session-1", "title": "Lesson 1", "status": "LIVE",
            "time": "2026-11-29T10:00:00+00:00",
        }],
    }]
    [group] = data["groups"]
    assert group["id"] == "group-1"
    assert group["questions"] == [
        {
            "id": "student-question-ref", "text": "What is a pointer?",
            "createdAt": "2026-11-29T10:00:00+00:00", "isOwn": True,
            "isAnonymous": True, "status": "ANSWERED",
        },
        {
            "id": "other-question-uuid", "text": "What is another pointer?",
            "createdAt": "2026-11-29T10:00:00+00:00", "isOwn": False,
            "isAnonymous": True, "status": "ANSWERED",
        },
    ]
    assert group["questionCount"] == 2 and group["studentCount"] == 2
    assert group["answer"] == {
        "id": "answer-1", "vi": "", "en": "An address.",
        "respondent": "Lecturer One", "answeredAt": "2026-11-29T10:00:00+00:00",
    }
    assert len(session.calls) == 2


def test_student_qa_feed_requires_student_role(client, make_token):
    url = "/auth/student/classes/qa"
    assert client.get(url).status_code == 401
    for role in ("giang_vien", "admin"):
        assert client.get(url, headers=make_token(role)).status_code == 403


def test_student_qa_feed_returns_database_error_without_leaking_data(
    client, make_token, monkeypatch
):
    routes = import_module("routes.student_classes")
    session = RecordingSession(lambda *_: (_ for _ in ()).throw(SQLAlchemyError("db failure")))
    monkeypatch.setattr(routes, "db", FakeDB(session))
    monkeypatch.setattr(routes, "_current_student", lambda: {"id": "student-1"})

    response = client.get(
        "/auth/student/classes/qa", headers=make_token("sinh_vien", "sv@example.com")
    )
    assert response.status_code == 500
    assert response.get_json() == {"message": "Không thể tải danh sách hỏi đáp."}
    assert session.rolled_back is True
