from importlib import import_module

import pytest

from test_class_edit import FakeDB, FakeResult, RecordingSession, class_id


@pytest.fixture
def routes():
    return import_module("routes.giangvien.classes.class")


def test_detail_requires_lecturer(client, make_token):
    url = f"/auth/lecturer/classes/{class_id}/detail"
    assert client.get(url).status_code == 401
    for role in ("sinh_vien", "admin"):
        assert client.get(url, headers=make_token(role)).status_code == 403


def test_detail_hides_unowned_class(client, make_token, monkeypatch, routes):
    session = RecordingSession(lambda *_: pytest.fail("Unexpected query"))
    monkeypatch.setattr(routes, "db", FakeDB(session))
    monkeypatch.setattr(routes, "_lecturer_id", lambda: "lecturer-1")
    monkeypatch.setattr(routes, "_class_or_404", lambda *_: None)
    response = client.get(
        f"/auth/lecturer/classes/{class_id}/detail", headers=make_token("giang_vien")
    )
    assert response.status_code == 404
    assert session.calls == []


def test_class_ownership_query_checks_lecturer_and_valid_id(monkeypatch, routes):
    session = RecordingSession(lambda *_: FakeResult(first=None))
    monkeypatch.setattr(routes, "db", FakeDB(session))
    assert routes._class_or_404("not-a-uuid", "lecturer-1") is None
    assert session.calls == []
    assert routes._class_or_404(class_id, "lecturer-1") is None
    sql, params = session.calls[0]
    assert "lecturer_id = CAST(:lecturer_id AS uuid)" in sql
    assert "status = 'ACTIVE'" in sql
    assert params == {"class_id": class_id, "lecturer_id": "lecturer-1"}


def test_detail_scopes_linked_records_and_excludes_private_data(
    client, make_token, monkeypatch, routes
):
    def respond(sql, params):
        assert params["class_id"] == class_id
        if "FROM classes c" in sql:
            assert "c.lecturer_id" in sql
            return FakeResult(first={"name": "Lớp"})
        assert "CAST(:class_id AS uuid)" in sql
        assert "c.lecturer_id = CAST(:lecturer_id AS uuid)" in sql
        if "SELECT q.question_id" in sql:
            assert "q.original_text" in sql
            assert "a.answer_en" in sql and "a.answer_vi" in sql
            assert "student_id" not in sql
        if "FROM transcripts t" in sql:
            assert "transcript_translations" in sql
        if "FROM lecture_slides ls" in sql:
            assert "ls.extracted_text" in sql
        if "FROM lecture_files f" in sql:
            assert "f.uploaded_by_student_id IS NULL OR f.visibility <> 'PRIVATE'" in sql
            assert "s.class_id = CAST(:class_id AS uuid)" in sql
            assert "f.visibility <> 'PRIVATE'" in sql
            assert "file_url" not in sql and "file_data" not in sql
        return FakeResult(rows=[])

    session = RecordingSession(respond)
    monkeypatch.setattr(routes, "db", FakeDB(session))
    monkeypatch.setattr(routes, "_lecturer_id", lambda: "lecturer-1")
    monkeypatch.setattr(routes, "_class_or_404", lambda *_: {"class_id": class_id})
    monkeypatch.setattr(routes, "has_column", lambda *_: True)
    response = client.get(
        f"/auth/lecturer/classes/{class_id}/detail", headers=make_token("giang_vien")
    )
    assert response.status_code == 200
    assert response.get_json() == {
        "class": {"name": "Lớp"}, "schedules": [], "sessions": [], "members": [], "files": [],
        "slides": [], "transcripts": [], "summaries": [], "questions": [], "quickQuestions": [],
    }
    assert len(session.calls) == 10
