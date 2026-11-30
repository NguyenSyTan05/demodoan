"""Class and exact-session uploads use the existing lecture-file conventions."""
from importlib import import_module
from io import BytesIO

import pytest

from test_class_edit import FakeDB, FakeResult, RecordingSession, class_id, schedule_id


session_id = "00000000-0000-0000-0000-000000000789"


@pytest.fixture
def routes():
    return import_module("routes.giangvien.classes.class")


def url(session=None):
    base = f"/auth/lecturer/classes/{class_id}"
    return f"{base}/session-materials/{session}" if session else f"{base}/materials"


def upload(name="slides.pdf", content=b"pdf"):
    return {"file": (BytesIO(content), name)}


@pytest.mark.parametrize("endpoint", [url(), url(session_id)])
def test_upload_requires_lecturer_jwt(client, make_token, endpoint):
    assert client.post(endpoint).status_code == 401
    for role in ("sinh_vien", "admin"):
        assert client.post(endpoint, headers=make_token(role)).status_code == 403


@pytest.mark.parametrize("endpoint", [url(), url(session_id)])
def test_upload_hides_unowned_class(client, make_token, monkeypatch, routes, endpoint):
    db_session = RecordingSession(lambda *_: pytest.fail("Unexpected query"))
    monkeypatch.setattr(routes, "db", FakeDB(db_session))
    monkeypatch.setattr(routes, "_lecturer_id", lambda: "lecturer-1")
    monkeypatch.setattr(routes, "_class_or_404", lambda *_: None)
    response = client.post(endpoint, data=upload(), headers=make_token("giang_vien"))
    assert response.status_code == 404
    assert not db_session.calls and not db_session.committed


@pytest.mark.parametrize("target", [None, session_id])
def test_upload_stores_exact_class_and_session(client, make_token, monkeypatch, routes, target):
    def respond(sql, params):
        if "FROM sessions s" in sql:
            assert params == {"class_id": class_id, "session_id": session_id}
            assert "s.class_id = CAST(:class_id AS uuid)" in sql
            return FakeResult(first={"session_id": session_id})
        assert "INSERT INTO lecture_files" in sql
        assert "'BYTEA'" in sql and "'LECTURE', 'CLASS'" in sql
        assert params["class_id"] == class_id
        assert params["session_id"] == target
        assert params["lecturer_id"] == "lecturer-1"
        assert params["file_data"] == b"pdf"
        assert params["original_file_name"] == "slides.pdf"
        return FakeResult()

    db_session = RecordingSession(respond)
    monkeypatch.setattr(routes, "db", FakeDB(db_session))
    monkeypatch.setattr(routes, "_lecturer_id", lambda: "lecturer-1")
    monkeypatch.setattr(routes, "_class_or_404", lambda *_: {"class_id": class_id})
    response = client.post(
        url(target), data=upload("private/slides.pdf"), headers=make_token("giang_vien")
    )
    assert response.status_code == 201
    assert db_session.committed
    assert "private" not in response.get_data(as_text=True)
    assert len(db_session.calls) == (2 if target else 1)


def test_rejects_other_class_or_invalid_session(client, make_token, monkeypatch, routes):
    db_session = RecordingSession(lambda *_: FakeResult(first=None))
    monkeypatch.setattr(routes, "db", FakeDB(db_session))
    monkeypatch.setattr(routes, "_lecturer_id", lambda: "lecturer-1")
    monkeypatch.setattr(routes, "_class_or_404", lambda *_: {"class_id": class_id})
    headers = make_token("giang_vien")
    assert client.post(url("not-a-uuid"), data=upload(), headers=headers).status_code == 400
    assert not db_session.calls
    assert client.post(url(session_id), data=upload(), headers=headers).status_code == 404
    assert len(db_session.calls) == 1
    assert not db_session.committed


def test_missing_file_and_database_failure(client, make_token, monkeypatch, routes):
    def fail_insert(*_):
        raise RuntimeError("database failure")

    db_session = RecordingSession(fail_insert)
    monkeypatch.setattr(routes, "db", FakeDB(db_session))
    monkeypatch.setattr(routes, "_lecturer_id", lambda: "lecturer-1")
    monkeypatch.setattr(routes, "_class_or_404", lambda *_: {"class_id": class_id})
    headers = make_token("giang_vien")
    assert client.post(url(), headers=headers).status_code == 400
    assert not db_session.calls
    response = client.post(url(), data=upload(), headers=headers)
    assert response.status_code == 500
    assert db_session.rolled_back and not db_session.committed
    assert "database failure" not in response.get_data(as_text=True)


@pytest.mark.parametrize(
    "name,content,status",
    [("bad.exe", b"pdf", 400), ("empty.pdf", b"", 400), ("large.pdf", b"12345", 413)],
)
def test_rejects_invalid_files(client, make_token, monkeypatch, routes, name, content, status):
    db_session = RecordingSession(lambda *_: pytest.fail("Unexpected insert"))
    monkeypatch.setattr(routes, "db", FakeDB(db_session))
    monkeypatch.setattr(routes, "_lecturer_id", lambda: "lecturer-1")
    monkeypatch.setattr(routes, "_class_or_404", lambda *_: {"class_id": class_id})
    monkeypatch.setattr(routes, "MAX_LECTURE_FILE_SIZE", 4)
    response = client.post(url(), data=upload(name, content), headers=make_token("giang_vien"))
    assert response.status_code == status
    assert not db_session.committed


def test_existing_schedule_upload_resolves_schedule_to_session(client, make_token, monkeypatch, routes):
    def respond(sql, params):
        if "FROM class_schedules cs" in sql:
            assert params == {"class_id": class_id, "schedule_id": schedule_id}
            assert "s.class_id = cs.class_id" in sql
            return FakeResult(first={"schedule_id": schedule_id, "session_id": session_id})
        assert "INSERT INTO lecture_files" in sql
        assert params["session_id"] == session_id
        assert params["class_id"] == class_id
        return FakeResult()

    db_session = RecordingSession(respond)
    monkeypatch.setattr(routes, "db", FakeDB(db_session))
    monkeypatch.setattr(routes, "_lecturer_id", lambda: "lecturer-1")
    monkeypatch.setattr(routes, "_class_or_404", lambda *_: {"class_id": class_id})
    response = client.post(
        f"/auth/lecturer/classes/{class_id}/sessions/{schedule_id}/upload-slides",
        data=upload(), headers=make_token("giang_vien")
    )
    assert response.status_code == 201
    assert db_session.committed


def test_existing_schedule_upload_rejects_missing_or_foreign_schedule(
    client, make_token, monkeypatch, routes
):
    def respond(sql, params):
        assert "FROM class_schedules cs" in sql
        assert params == {"class_id": class_id, "schedule_id": schedule_id}
        assert "cs.class_id = CAST(:class_id AS uuid)" in sql
        assert "cs.schedule_type = 'CLASS'" in sql
        assert "cs.status <> 'CANCELLED'" in sql
        return FakeResult(first=None)

    db_session = RecordingSession(respond)
    monkeypatch.setattr(routes, "db", FakeDB(db_session))
    monkeypatch.setattr(routes, "_lecturer_id", lambda: "lecturer-1")
    monkeypatch.setattr(routes, "_class_or_404", lambda *_: {"class_id": class_id})

    response = client.post(
        f"/auth/lecturer/classes/{class_id}/sessions/{schedule_id}/upload-slides",
        data=upload(),
        headers=make_token("giang_vien"),
    )

    assert response.status_code == 404
    assert not db_session.committed
    assert len(db_session.calls) == 1
