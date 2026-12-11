"""/internal summary + notes (ai-service -> Flask): tóm tắt, phiên bản và ghi chú sinh viên vào DB như tài liệu C1SE.38
(lesson_summaries, lesson_summary_versions, student_notes). SQLite: CAST(... AS jsonb) được bỏ như CAST AS uuid."""
import json
import re
import uuid

import pytest
from sqlalchemy import event, text

from extensions import db
from test_internal_sync import ENDED, GHOST, SID, count, seeded, svc  # noqa: F401 (fixture)

SUMMARY_SCHEMA = [
    """CREATE TABLE lesson_summaries (summary_id TEXT PRIMARY KEY, session_id TEXT NOT NULL,
       generated_by_lecturer_id TEXT, lesson_title TEXT, detected_subject TEXT, overview TEXT,
       lecture_structure TEXT NOT NULL DEFAULT '[]', key_concepts TEXT NOT NULL DEFAULT '[]',
       vocabulary TEXT NOT NULL DEFAULT '[]', examples TEXT NOT NULL DEFAULT '[]',
       key_takeaways TEXT NOT NULL DEFAULT '[]', further_clarification TEXT NOT NULL DEFAULT '[]',
       model_name TEXT, generation_status TEXT NOT NULL DEFAULT 'COMPLETED', error_message TEXT,
       created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""",
    """CREATE TABLE lesson_summary_versions (version_id TEXT PRIMARY KEY, summary_id TEXT NOT NULL,
       version_number INTEGER NOT NULL CHECK (version_number > 0), summary_data TEXT NOT NULL,
       created_by_lecturer_id TEXT, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
       UNIQUE (summary_id, version_number))""",
    """CREATE TABLE student_notes (note_id TEXT PRIMARY KEY, student_id INTEGER NOT NULL, session_id TEXT,
       summary_id TEXT, title TEXT NOT NULL, content TEXT NOT NULL DEFAULT '', source_type TEXT NOT NULL
       DEFAULT 'PERSONAL', is_pinned BOOLEAN NOT NULL DEFAULT 0,
       created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""",
]


@pytest.fixture()
def tables(seeded):  # noqa: F811
    def strip_jsonb(conn, cursor, statement, parameters, context, executemany):
        return re.sub(r"CAST\((\?|:\w+) AS jsonb\)", r"\1", statement, flags=re.IGNORECASE), parameters

    with seeded.app_context():
        event.listen(db.engine, "before_cursor_execute", strip_jsonb, retval=True)
        for stmt in SUMMARY_SCHEMA:
            db.session.execute(text(stmt))
        db.session.commit()
    yield seeded
    with seeded.app_context():
        db.session.remove()
        for t in ("lesson_summaries", "lesson_summary_versions", "student_notes"):
            db.session.execute(text(f"DROP TABLE IF EXISTS {t}"))
        db.session.commit()
        event.remove(db.engine, "before_cursor_execute", strip_jsonb)


def record(**over):
    base = {
        "session_id": SID, "lesson_title": "Deadlock", "detected_subject": "Hệ điều hành",
        "overview": "Bài về bế tắc.", "lecture_structure": [{"title": "Mở đầu"}],
        "key_concepts": [{"term": "deadlock"}], "vocabulary": [], "examples": [],
        "key_takeaways": ["Bốn điều kiện Coffman"], "further_clarification": [],
        "version_number": 1, "model_name": "hybrid-minilm-nllb-v1", "generation_status": "COMPLETED",
        "updated_at": "2026-12-12T08:00:00Z",
    }
    base.update(over)
    return base


def put_summary(client, svc, rec, sid=SID):  # noqa: F811
    return client.put(f"/internal/sessions/{sid}/summary", json={"summary": rec}, headers=svc)


def test_requires_service_token(client, tables):
    nid = str(uuid.uuid4())
    assert client.put(f"/internal/sessions/{SID}/summary", json={"summary": record()}).status_code == 401
    assert client.get(f"/internal/sessions/{SID}/summary").status_code == 401
    assert client.put(f"/internal/sessions/{SID}/notes/{nid}", json={}).status_code == 401
    assert client.delete(f"/internal/sessions/{SID}/notes/{nid}", json={}).status_code == 401


def test_summary_upserts_one_row_and_appends_versions(client, svc, tables):  # noqa: F811
    first = put_summary(client, svc, record())
    assert first.status_code == 200 and first.get_json()["version_number"] == 1
    # ai-service mất file cục bộ -> lại gửi version_number=1: DB vẫn cấp số 2, không đụng UNIQUE
    second = put_summary(client, svc, record(overview="Bản giảng viên sửa", version_number=1))
    assert second.get_json() == {**second.get_json(), "persisted": True, "version_number": 2}
    assert first.get_json()["summary_id"] == second.get_json()["summary_id"]
    assert count(tables, "lesson_summaries") == 1
    assert count(tables, "lesson_summary_versions") == 2
    with tables.app_context():
        row = db.session.execute(text("SELECT overview, key_takeaways, generated_by_lecturer_id FROM lesson_summaries")).one()
    assert row[0] == "Bản giảng viên sửa" and json.loads(row[1]) == ["Bốn điều kiện Coffman"] and str(row[2]) == "1"

    loaded = client.get(f"/internal/sessions/{SID}/summary", headers=svc).get_json()
    assert loaded["summary"]["overview"] == "Bản giảng viên sửa" and loaded["notes"] == []


def test_lecturer_focus_row_is_left_alone(client, svc, tables):  # noqa: F811
    with tables.app_context():
        db.session.execute(text(
            "INSERT INTO lesson_summaries (summary_id, session_id, key_takeaways, model_name) "
            f"VALUES ('focus-1', '{SID}', '[\"trọng tâm\"]', 'lecturer-focus')"))
        db.session.commit()
    put_summary(client, svc, record())
    assert count(tables, "lesson_summaries") == 2
    assert count(tables, "lesson_summaries", "summary_id='focus-1' AND key_takeaways='[\"trọng tâm\"]'") == 1
    assert put_summary(client, svc, record(model_name="lecturer-focus")).status_code == 422


@pytest.mark.parametrize("bad", [
    "not-a-dict", record(key_concepts="x"), record(overview="a" * 1_000_001),
])
def test_invalid_summary_rejected(client, svc, tables, bad):  # noqa: F811
    assert put_summary(client, svc, bad).status_code == 422
    assert count(tables, "lesson_summaries") == 0


def test_empty_summary_not_persisted_and_unknown_session_404(client, svc, tables):  # noqa: F811
    assert put_summary(client, svc, record(generation_status="EMPTY")).get_json() == {
        "persisted": False, "reason": "not_completed"}
    assert put_summary(client, svc, record(), sid=GHOST).status_code == 404
    assert client.get(f"/internal/sessions/{GHOST}/summary", headers=svc).status_code == 404
    assert put_summary(client, svc, record(), sid="nope").status_code == 400


def test_summary_saved_after_session_ended(client, svc, tables):  # noqa: F811
    # Tóm tắt được tạo/sửa sau khi buổi học kết thúc (router ai-service dùng allow_closed=True)
    assert put_summary(client, svc, record(session_id=ENDED), sid=ENDED).get_json()["persisted"] is True


def note(client, svc, nid, **over):  # noqa: F811
    body = {"owner_email": "sv@example.com", "title": "Ghi chú", "content": "Nội dung", "source_type": "PERSONAL",
            "is_pinned": False}
    body.update(over)
    return client.put(f"/internal/sessions/{SID}/notes/{nid}", json=body, headers=svc)


def test_student_note_upsert_reload_delete(client, svc, tables):  # noqa: F811
    put_summary(client, svc, record())
    nid = str(uuid.uuid4())
    assert note(client, svc, nid).get_json() == {"persisted": True, "note_id": nid}
    assert note(client, svc, nid, title="Sửa", is_pinned=True).get_json()["persisted"] is True
    assert count(tables, "student_notes") == 1
    with tables.app_context():
        row = db.session.execute(text("SELECT title, is_pinned, student_id, summary_id FROM student_notes")).one()
    assert row[0] == "Sửa" and row[1] is True and row[2] == 1 and row[3]

    loaded = client.get(f"/internal/sessions/{SID}/summary", headers=svc).get_json()["notes"]
    assert [(n["note_id"], n["owner_email"], n["title"], n["is_pinned"]) for n in loaded] == [
        (nid, "sv@example.com", "Sửa", True)]

    other = client.delete(f"/internal/sessions/{SID}/notes/{nid}", json={"owner_email": "gv@example.com"}, headers=svc)
    assert other.status_code == 404 and count(tables, "student_notes") == 1
    ok = client.delete(f"/internal/sessions/{SID}/notes/{nid}", json={"owner_email": "SV@example.com"}, headers=svc)
    assert ok.status_code == 200 and count(tables, "student_notes") == 0


def test_lecturer_or_outsider_note_not_persisted(client, svc, tables):  # noqa: F811
    # student_notes.student_id NOT NULL: ghi chú giảng viên chỉ ở ai-service
    assert note(client, svc, str(uuid.uuid4()), owner_email="gv@example.com").get_json() == {
        "persisted": False, "reason": "owner_not_student"}
    assert note(client, svc, str(uuid.uuid4()), owner_email="x@other.com").get_json()["persisted"] is False
    assert count(tables, "student_notes") == 0


@pytest.mark.parametrize("over", [
    {"title": ""}, {"title": None}, {"content": 5}, {"content": "a" * 50_001},
    {"source_type": "HACK"}, {"is_pinned": "yes"},
])
def test_invalid_note_rejected(client, svc, tables, over):  # noqa: F811
    assert note(client, svc, str(uuid.uuid4()), **over).status_code == 422


def test_note_id_must_be_uuid_and_owned(client, svc, tables):  # noqa: F811
    assert note(client, svc, "not-uuid").status_code == 400
    nid = str(uuid.uuid4())
    note(client, svc, nid)
    with tables.app_context():
        db.session.execute(text("UPDATE student_notes SET student_id = 99"))
        db.session.commit()
    assert note(client, svc, nid, title="cướp").status_code == 409
