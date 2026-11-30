from datetime import datetime, timezone
from importlib import import_module
from io import BytesIO
from zipfile import ZipFile

import pytest
from sqlalchemy.exc import SQLAlchemyError

from test_class_edit import FakeDB, FakeResult, RecordingSession


SESSION_ID = "00000000-0000-0000-0000-000000000789"
URL = f"/auth/lecturer/sessions/{SESSION_ID}/summaries"


class SummaryResult(FakeResult):
    def scalar_one_or_none(self):
        return self.scalar


@pytest.fixture
def routes():
    return import_module("routes.giangvien.classroom.chitiet")


def test_summaries_require_lecturer(client, make_token):
    assert client.get(URL).status_code == 401
    for role in ("sinh_vien", "admin"):
        assert client.get(URL, headers=make_token(role)).status_code == 403


@pytest.mark.parametrize("owned", [False, True])
def test_summaries_scope_and_empty(client, make_token, monkeypatch, routes, owned):
    def respond(sql, params):
        assert params == {"session_id": SESSION_ID, "lecturer_id": "lecturer-1"}
        assert "c.lecturer_id = CAST(:lecturer_id AS uuid)" in sql
        assert "c.status = 'ACTIVE'" in sql
        if "SELECT 1 FROM sessions" in sql:
            return SummaryResult(scalar=1 if owned else None)
        assert "ls.session_id = CAST(:session_id AS uuid)" in sql
        return SummaryResult(rows=[])

    db_session = RecordingSession(respond)
    monkeypatch.setattr(routes, "db", FakeDB(db_session))
    monkeypatch.setattr(routes, "_lecturer_id", lambda: "lecturer-1")
    response = client.get(URL, headers=make_token("giang_vien"))

    assert response.status_code == (200 if owned else 404)
    if owned:
        assert response.get_json() == {"summaries": []}
    assert len(db_session.calls) == (2 if owned else 1)


def test_returns_saved_summary_and_datetime(client, make_token, monkeypatch, routes):
    timestamp = datetime(2026, 11, 29, tzinfo=timezone.utc)
    row = {
        "id": "summary-1", "sessionId": SESSION_ID, "overview": "Nội dung",
        "keyConcepts": [{"title": "Khái niệm"}], "generationStatus": "COMPLETED",
        "createdAt": timestamp, "updatedAt": timestamp,
    }

    def respond(sql, _params):
        if "SELECT 1 FROM sessions" in sql:
            return SummaryResult(scalar=1)
        return SummaryResult(rows=[row])

    monkeypatch.setattr(routes, "db", FakeDB(RecordingSession(respond)))
    monkeypatch.setattr(routes, "_lecturer_id", lambda: "lecturer-1")
    response = client.get(URL, headers=make_token("giang_vien"))

    assert response.status_code == 200
    assert response.get_json()["summaries"] == [{
        **row, "createdAt": timestamp.isoformat(), "updatedAt": timestamp.isoformat(),
    }]


def test_invalid_id_and_database_failure(client, make_token, monkeypatch, routes):
    def fail(*_args):
        raise SQLAlchemyError("database failure")

    db_session = RecordingSession(fail)
    monkeypatch.setattr(routes, "db", FakeDB(db_session))
    monkeypatch.setattr(routes, "_lecturer_id", lambda: "lecturer-1")
    headers = make_token("giang_vien")
    assert client.get("/auth/lecturer/sessions/invalid/summaries", headers=headers).status_code == 400
    assert not db_session.calls
    response = client.get(URL, headers=headers)
    assert response.status_code == 500
    assert db_session.rolled_back
    assert "database failure" not in response.get_data(as_text=True)


FILE_ID = "00000000-0000-0000-0000-000000000999"
FILE_URL = f"/auth/lecturer/sessions/{SESSION_ID}/summary-file"


def docx_bytes():
    data = BytesIO()
    with ZipFile(data, "w") as archive:
        archive.writestr("[Content_Types].xml", "")
        archive.writestr("word/document.xml", "")
    return data.getvalue()


@pytest.mark.parametrize(
    "filename,content,status",
    [
        ("summary.pdf", b"%PDF-1.4", "SCHEDULED"),
        ("summary.doc", b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1", "LIVE"),
        ("summary.docx", docx_bytes(), "ENDED"),
        ("summary.txt", b"\xff\xfeA\x00", "ENDED"),
    ],
)
def test_upload_summary_file(client, make_token, monkeypatch, routes, filename, content, status):
    def respond(sql, params):
        assert "'SUMMARY_EXPORT'" in sql and "'PRIVATE'" in sql
        assert params["session_id"] == SESSION_ID
        assert params["data"] == content
        return FakeResult()

    db_session = RecordingSession(respond)
    monkeypatch.setattr(routes, "db", FakeDB(db_session))
    monkeypatch.setattr(routes, "_lecturer_id", lambda: "lecturer-1")
    monkeypatch.setattr(routes, "_get_owned_session", lambda *_args, **_kwargs: {"status": status})
    row = {"fileId": FILE_ID, "fileName": filename, "storageType": "BYTEA"}
    monkeypatch.setattr(routes, "_get_summary_file", lambda *_args, **_kwargs: row)
    response = client.post(
        FILE_URL, headers=make_token("giang_vien"),
        data={"file": (BytesIO(content), filename)},
    )
    assert response.status_code == 201
    assert response.get_json()["file"] == row
    assert db_session.committed


@pytest.mark.parametrize(
    "filename,content,expected",
    [("bad.exe", b"file", 400), ("bad.pdf", b"bad", 400), ("empty.txt", b"", 400), ("large.txt", b"large", 413)],
)
def test_upload_summary_rejects_bad_file(client, make_token, monkeypatch, routes, filename, content, expected):
    db_session = RecordingSession(lambda *_args: pytest.fail("Unexpected insert"))
    monkeypatch.setattr(routes, "db", FakeDB(db_session))
    monkeypatch.setattr(routes, "_lecturer_id", lambda: "lecturer-1")
    monkeypatch.setattr(routes, "_get_owned_session", lambda *_args, **_kwargs: {"status": "ENDED"})
    monkeypatch.setattr(routes, "MAX_LECTURE_FILE_SIZE", 4)
    response = client.post(
        FILE_URL, headers=make_token("giang_vien"),
        data={"file": (BytesIO(content), filename)},
    )
    assert response.status_code == expected
    assert not db_session.committed


def test_summary_file_requires_ownership_and_role(client, make_token, monkeypatch, routes):
    assert client.get(FILE_URL).status_code == 401
    for role in ("sinh_vien", "admin"):
        assert client.get(FILE_URL, headers=make_token(role)).status_code == 403
        assert client.post(FILE_URL, headers=make_token(role)).status_code == 403
    monkeypatch.setattr(routes, "_lecturer_id", lambda: "lecturer-1")
    monkeypatch.setattr(routes, "_get_owned_session", lambda *_args, **_kwargs: None)
    headers = make_token("giang_vien")
    assert client.get(FILE_URL, headers=headers).status_code == 404
    assert client.post(FILE_URL, headers=headers).status_code == 404
    assert client.get(f"{FILE_URL}/{FILE_ID}/content", headers=headers).status_code == 404


def test_download_summary_file(client, make_token, monkeypatch, routes):
    monkeypatch.setattr(routes, "_lecturer_id", lambda: "lecturer-1")
    monkeypatch.setattr(routes, "_get_owned_session", lambda *_args, **_kwargs: {"status": "ENDED"})
    row = {"fileId": FILE_ID, "fileName": "summary.txt", "storageType": "BYTEA", "extension": "txt", "file_data": b"summary"}
    monkeypatch.setattr(routes, "_get_summary_file", lambda *_args, **_kwargs: row)
    headers = make_token("giang_vien")
    response = client.get(f"{FILE_URL}/{FILE_ID}/content", headers=headers)
    assert response.status_code == 200
    assert response.data == b"summary"
    assert "attachment" in response.headers["Content-Disposition"]
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert client.get(f"{FILE_URL}/{SESSION_ID}/content", headers=headers).status_code == 409
