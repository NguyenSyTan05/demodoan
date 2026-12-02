"""Endpoint /internal (ai-service -> Flask): xác thực service token, lưu câu hỏi / trả lời / phụ đề.

SQLite in-memory: các bảng dưới đây là phần con của db.sql (id là TEXT thay vì UUID, không có
gen_random_uuid); SQL của route được viết trung tính (CAST ... AS TEXT, ON CONFLICT) nên chạy cả hai.
"""
import time
import uuid

import jwt
import pytest
from sqlalchemy import text

from conftest import TEST_SECRET_KEY
from extensions import db

SID = "11111111-1111-1111-1111-111111111111"      # LIVE, class c1 (lecturer 1, student 1 member)
ENDED = "22222222-2222-2222-2222-222222222222"    # ENDED
GHOST = "99999999-9999-9999-9999-999999999999"    # không tồn tại

EXTRA_SCHEMA = [
    """CREATE TABLE questions (question_id TEXT PRIMARY KEY, student_session_id TEXT NOT NULL,
       session_id TEXT NOT NULL, slide_id TEXT, original_text TEXT NOT NULL, language TEXT NOT NULL,
       translated_text TEXT, normalized_text TEXT, status TEXT NOT NULL DEFAULT 'PENDING',
       is_anonymous BOOLEAN NOT NULL DEFAULT 1, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
       client_ref TEXT)""",
    "CREATE UNIQUE INDEX uq_q_ref ON questions(session_id, client_ref) WHERE client_ref IS NOT NULL",
    """CREATE TABLE question_groups (group_id TEXT PRIMARY KEY, session_id TEXT NOT NULL, slide_id TEXT,
       representative_question_id TEXT, group_title TEXT, status TEXT NOT NULL DEFAULT 'OPEN',
       created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""",
    """CREATE TABLE question_group_members (group_member_id TEXT PRIMARY KEY, group_id TEXT NOT NULL,
       question_id TEXT NOT NULL, assigned_by TEXT NOT NULL DEFAULT 'AI', is_current BOOLEAN NOT NULL DEFAULT 1,
       UNIQUE (group_id, question_id))""",
    """CREATE TABLE answers (answer_id TEXT PRIMARY KEY, group_id TEXT NOT NULL, lecturer_id TEXT NOT NULL,
       answer_en TEXT NOT NULL, answer_vi TEXT NOT NULL, total_count INTEGER NOT NULL DEFAULT 1,
       source_type TEXT NOT NULL DEFAULT 'LECTURER', created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
       updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""",
    """CREATE TABLE answer_recipients (
       answer_recipient_id TEXT, answer_id TEXT NOT NULL,
       student_session_id TEXT NOT NULL, delivered_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
       is_read BOOLEAN NOT NULL DEFAULT 0, read_at TEXT,
       UNIQUE (answer_id, student_session_id))""",
    """CREATE TABLE transcripts (transcript_id TEXT PRIMARY KEY, session_id TEXT NOT NULL, lecturer_id TEXT,
       chunk_index INTEGER NOT NULL CHECK (chunk_index >= 0), start_seconds NUMERIC, end_seconds NUMERIC,
       original_text TEXT NOT NULL, language TEXT NOT NULL DEFAULT 'EN', source_type TEXT NOT NULL DEFAULT 'STT',
       created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, UNIQUE (session_id, chunk_index))""",
    """CREATE TABLE transcript_translations (translation_id TEXT PRIMARY KEY, transcript_id TEXT NOT NULL,
       source_language TEXT NOT NULL, target_language TEXT NOT NULL, translated_text TEXT NOT NULL,
       provider TEXT, processing_time_ms INTEGER, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
       UNIQUE (transcript_id, target_language))""",
]
EXTRA_TABLES = ("questions", "question_groups", "question_group_members", "answers", "transcripts",
                "transcript_translations", "answer_recipients")


def service_token(**overrides):
    now = int(time.time())
    claims = {"sub": "ai-service", "role": "service", "type": "internal", "jti": str(uuid.uuid4()),
              "iat": now, "nbf": now, "exp": now + 300}
    claims.update(overrides)
    return jwt.encode({k: v for k, v in claims.items() if v is not None}, TEST_SECRET_KEY, algorithm="HS256")


@pytest.fixture()
def svc():
    return {"Authorization": "Bearer " + service_token()}


@pytest.fixture()
def seeded(app):
    with app.app_context():
        for stmt in EXTRA_SCHEMA:
            db.session.execute(text(stmt))
        for stmt in (
            "INSERT INTO classes VALUES ('c1', 1, 'C1', 'Lop 1', 'ACTIVE')",
            f"INSERT INTO sessions (session_id, class_id, join_code, status, started_at) "
            f"VALUES ('{SID}', 'c1', 'J1', 'LIVE', '2026-01-01 08:00:00')",
            f"INSERT INTO sessions (session_id, class_id, join_code, status) VALUES ('{ENDED}', 'c1', 'J2', 'ENDED')",
            "INSERT INTO class_members (class_id, student_id, status) VALUES ('c1', 1, 'ACTIVE')",
        ):
            db.session.execute(text(stmt))
        db.session.commit()
    yield app
    with app.app_context():
        db.session.remove()
        for t in EXTRA_TABLES:
            db.session.execute(text(f"DROP TABLE IF EXISTS {t}"))
        db.session.commit()


def count(app, table, where="1=1"):
    with app.app_context():
        return db.session.execute(text(f"SELECT COUNT(*) FROM {table} WHERE {where}")).scalar()


def q(client, svc, client_id="q-1", body=None, sid=SID):
    payload = {"client_id": client_id, "text": "What is a pointer?", "timestamp": "2026-01-01T08:05:00Z",
               "author_email": "sv@example.com", "author_role": "student"}
    payload.update(body or {})
    return client.post(f"/internal/sessions/{sid}/questions", json=payload, headers=svc)


# ---- xác thực ---------------------------------------------------------------

def test_internal_requires_token(client, seeded):
    assert client.post(f"/internal/sessions/{SID}/questions", json={}).status_code == 401
    assert client.get(f"/internal/sessions/{SID}/qa").status_code == 401


@pytest.mark.parametrize("role,email", [("sinh_vien", "sv@example.com"), ("giang_vien", "gv@example.com"),
                                        ("admin", "admin@example.com"), ("student", "sv@example.com")])
def test_internal_rejects_user_tokens(client, make_token, seeded, role, email):
    headers = make_token(role, email)
    assert client.get(f"/internal/sessions/{SID}/qa", headers=headers).status_code == 403
    assert client.post(f"/internal/sessions/{SID}/transcripts", json={}, headers=headers).status_code == 403
    assert client.delete(f"/internal/sessions/{SID}/answers/x", headers=headers).status_code == 403


def test_internal_rejects_bad_signature_expired_and_wrong_claims(client, seeded):
    bad_key = {"Authorization": "Bearer " + jwt.encode(
        {"sub": "x", "role": "service", "type": "internal", "exp": int(time.time()) + 60}, "k" * 40, algorithm="HS256")}
    assert client.get(f"/internal/sessions/{SID}/qa", headers=bad_key).status_code in (401, 422)
    expired = {"Authorization": "Bearer " + service_token(exp=int(time.time()) - 10)}
    assert client.get(f"/internal/sessions/{SID}/qa", headers=expired).status_code == 401
    # role service nhưng type access, hoặc type internal nhưng role người dùng -> 403
    for overrides in ({"type": "access"}, {"role": "giang_vien"}):
        headers = {"Authorization": "Bearer " + service_token(**overrides)}
        assert client.get(f"/internal/sessions/{SID}/qa", headers=headers).status_code == 403


def test_service_token_not_accepted_by_normal_routes(client, svc, seeded):
    assert client.get(f"/auth/sessions/{SID}/access", headers=svc).status_code in (400, 401)  # claims verification failed


# ---- câu hỏi ----------------------------------------------------------------

def test_question_saved_once_and_idempotent(client, svc, seeded):
    r = q(client, svc)
    assert r.status_code == 201 and r.get_json()["persisted"] is True
    qid = r.get_json()["question_id"]
    uuid.UUID(qid)  # id client không phải UUID -> Flask sinh UUID
    again = q(client, svc)
    assert again.status_code == 200 and again.get_json()["duplicate"] is True
    assert again.get_json()["question_id"] == qid
    assert count(seeded, "questions") == 1 and count(seeded, "student_sessions") == 1
    with seeded.app_context():
        row = db.session.execute(text("SELECT client_ref, is_anonymous, language, status FROM questions")).first()
        attendance = db.session.execute(text("SELECT is_active, left_at FROM student_sessions")).first()
    assert tuple(row) == ("q-1", 1, "EN", "PENDING")
    assert tuple(attendance) == (False, None)


def test_question_uuid_client_id_is_used_as_primary_key(client, svc, seeded):
    cid = str(uuid.uuid4())
    r = q(client, svc, client_id=cid, body={"text": "Con trỏ là gì?"})
    assert r.get_json()["question_id"] == cid
    with seeded.app_context():
        assert db.session.execute(text("SELECT language FROM questions")).scalar() == "VI"


def test_question_not_persisted_for_lecturer_unknown_student_or_bad_input(client, svc, seeded):
    assert q(client, svc, "a", {"author_role": "lecturer"}).get_json() == {"persisted": False, "reason": "author_not_student"}
    assert q(client, svc, "b", {"author_email": "dev"}).get_json()["reason"] == "author_not_member"
    assert q(client, svc, "c", {"author_email": "off@example.com"}).get_json()["reason"] == "author_not_member"
    assert q(client, svc, "d", {"text": "   "}).status_code == 422
    assert q(client, svc, "e" * 101).status_code == 422
    assert q(client, svc, sid=GHOST).status_code == 404
    assert q(client, svc, sid="not-a-uuid").status_code == 400
    assert count(seeded, "questions") == 0


def test_close_question_hides_it_from_snapshot(client, svc, seeded):
    q(client, svc, "q-1")
    q(client, svc, "q-2", {"text": "Second one"})
    assert client.delete(f"/internal/sessions/{SID}/questions/q-1", headers=svc).status_code == 200
    assert client.delete(f"/internal/sessions/{SID}/questions/nope", headers=svc).status_code == 404
    snap = client.get(f"/internal/sessions/{SID}/qa", headers=svc).get_json()
    assert [x["id"] for x in snap["questions"]] == ["q-2"]
    assert count(seeded, "questions") == 2  # xoá mềm


# ---- trả lời ----------------------------------------------------------------

def answer(client, svc, rep="q-1", body=None):
    payload = {"representative_text": "What is a pointer?", "total_count": 3, "answer_text": "A pointer holds an address."}
    payload.update(body or {})
    return client.put(f"/internal/sessions/{SID}/answers/{rep}", json=payload, headers=svc)


def test_answer_upsert_maps_to_group_and_round_trips(client, svc, seeded):
    q(client, svc, "q-1")
    assert answer(client, svc).status_code == 200
    assert answer(client, svc, body={"answer_text": "Edited answer."}).status_code == 200  # ghi đè
    assert count(seeded, "answers") == 1 and count(seeded, "question_groups") == 1
    assert count(seeded, "question_group_members") == 1
    assert count(seeded, "question_groups", "status = 'ANSWERED'") == 1
    assert count(seeded, "questions", "status = 'ANSWERED'") == 1
    with seeded.app_context():
        lecturer = db.session.execute(text("SELECT lecturer_id FROM answers")).scalar()
    assert lecturer == "1"  # giảng viên sở hữu lớp của phiên

    snap = client.get(f"/internal/sessions/{SID}/qa", headers=svc).get_json()
    assert snap["answers"] == [{
        "representative_id": "q-1", "representative_text": "What is a pointer?", "total_count": 3,
        "answer_text": "Edited answer.", "answered_at": snap["answers"][0]["answered_at"],
    }]
    assert snap["questions"][0]["id"] == "q-1"


def test_vietnamese_answer_goes_to_answer_vi(client, svc, seeded):
    q(client, svc, "q-1")
    answer(client, svc, body={"answer_text": "Con trỏ lưu địa chỉ."})
    with seeded.app_context():
        en, vi = db.session.execute(text("SELECT answer_en, answer_vi FROM answers")).first()
    assert (en, vi) == ("", "Con trỏ lưu địa chỉ.")


def test_answer_requires_known_question_and_text(client, svc, seeded):
    assert answer(client, svc, rep="ghost").status_code == 404
    q(client, svc, "q-1")
    assert answer(client, svc, body={"answer_text": " "}).status_code == 422
    assert client.put(f"/internal/sessions/{GHOST}/answers/q-1", json={"answer_text": "x"}, headers=svc).status_code == 404


def test_answer_group_persists_all_recipients_and_resets_read_state(client, svc, seeded):
    """An answer to a grouped question is delivered to each represented student
    session, and an edited answer becomes unread again without duplicate rows."""
    with seeded.app_context():
        db.session.execute(text(
            "INSERT INTO students (student_id,full_name,email,password_hash,is_active) "
            "VALUES (3,'SV Two','sv2@example.com','unused',1)"
        ))
        db.session.execute(text(
            "INSERT INTO class_members (class_id,student_id,status) VALUES ('c1',3,'ACTIVE')"
        ))
        db.session.commit()

    q(client, svc, "q-1", {"author_email": "sv@example.com"})
    q(client, svc, "q-2", {"author_email": "sv2@example.com", "text": "Another pointer question"})
    response = answer(client, svc, "q-1", {"question_ids": ["q-2"]})
    assert response.status_code == 200
    assert count(seeded, "question_group_members") == 2
    assert count(seeded, "answer_recipients") == 2

    with seeded.app_context():
        db.session.execute(text("UPDATE answer_recipients SET is_read = TRUE, read_at = '2026-01-02'"))
        db.session.commit()

    assert answer(client, svc, "q-1", {"question_ids": ["q-2"], "answer_text": "Updated."}).status_code == 200
    with seeded.app_context():
        recipients = db.session.execute(text(
            "SELECT student_session_id, is_read, read_at FROM answer_recipients ORDER BY student_session_id"
        )).all()
    assert len(recipients) == 2
    assert all(not row.is_read and row.read_at is None for row in recipients)


@pytest.mark.parametrize("question_ids", [None, "q-2", [""], ["x" * 101], ["q-" + str(i) for i in range(2001)]])
def test_answer_rejects_invalid_question_ids(client, svc, seeded, question_ids):
    q(client, svc, "q-1")
    response = answer(client, svc, "q-1", {"question_ids": question_ids})
    assert response.status_code == 422
    assert count(seeded, "answers") == 0


def test_delete_answer_reopens_group(client, svc, seeded):
    q(client, svc, "q-1")
    answer(client, svc)
    assert client.delete(f"/internal/sessions/{SID}/answers/q-1", headers=svc).status_code == 200
    assert count(seeded, "answers") == 0
    assert count(seeded, "question_groups", "status = 'OPEN'") == 1
    assert count(seeded, "questions", "status = 'PENDING'") == 1
    assert client.delete(f"/internal/sessions/{SID}/answers/q-1", headers=svc).status_code == 200  # idempotent
    assert client.delete(f"/internal/sessions/{SID}/answers/ghost", headers=svc).status_code == 404
    assert client.get(f"/internal/sessions/{SID}/qa", headers=svc).get_json()["answers"] == []


# ---- phụ đề -----------------------------------------------------------------

def tr(client, svc, chunk=1, body=None, sid=SID):
    payload = {"chunk_index": chunk, "original_text": "Hello class", "source_lang": "en", "target_lang": "vi",
               "translated_text": "Xin chào lớp", "start_seconds": 1.5, "end_seconds": 3.25, "processing_time_ms": 420}
    payload.update(body or {})
    return client.post(f"/internal/sessions/{sid}/transcripts", json=payload, headers=svc)


def test_transcript_saved_with_translation_and_idempotent(client, svc, seeded):
    assert tr(client, svc).status_code == 201
    assert tr(client, svc, body={"translated_text": "Chào cả lớp"}).status_code == 201  # gửi lại cùng chunk
    assert count(seeded, "transcripts") == 1 and count(seeded, "transcript_translations") == 1
    with seeded.app_context():
        row = db.session.execute(text(
            "SELECT t.chunk_index, t.start_seconds, t.end_seconds, t.language, tt.target_language, tt.translated_text "
            "FROM transcripts t JOIN transcript_translations tt ON tt.transcript_id = t.transcript_id")).first()
    assert tuple(row) == (1, 1.5, 3.25, "EN", "VI", "Chào cả lớp")


def test_transcript_without_translation_then_translation_added_later(client, svc, seeded):
    tr(client, svc, body={"translated_text": None})
    assert count(seeded, "transcript_translations") == 0
    tr(client, svc)
    assert count(seeded, "transcripts") == 1 and count(seeded, "transcript_translations") == 1


def test_transcript_validation_and_session_checks(client, svc, seeded):
    assert tr(client, svc, sid=GHOST).status_code == 404
    assert tr(client, svc, sid=ENDED).status_code == 409
    assert tr(client, svc, sid="nope").status_code == 400
    assert tr(client, svc, chunk=-1).status_code == 422
    assert tr(client, svc, body={"source_lang": "fr"}).status_code == 422
    assert tr(client, svc, body={"original_text": ""}).status_code == 422
    assert tr(client, svc, body={"end_seconds": 0.5}).status_code == 201  # end < start được kẹp
    assert count(seeded, "transcripts") == 1


def test_transcript_history_for_rehydrating_rooms(client, svc, seeded):
    for i in (1, 2, 3):
        tr(client, svc, chunk=i, body={"original_text": f"line {i}"})
    data = client.get(f"/internal/sessions/{SID}/transcripts?limit=2", headers=svc).get_json()
    assert data["max_chunk_index"] == 3 and data["status"] == "LIVE"
    assert [x["chunk_index"] for x in data["items"]] == [2, 3]
    assert data["items"][0]["translated_text"] == "Xin chào lớp" and data["items"][0]["source_lang"] == "en"
    assert data["session_started_at"] == pytest.approx(1767254400.0)  # 2026-01-01 08:00 UTC
    empty = client.get(f"/internal/sessions/{ENDED}/transcripts", headers=svc).get_json()
    assert empty["max_chunk_index"] is None and empty["items"] == []


# ---- tên người hỏi (chỉ giảng viên, qua ai-service) -----------------------------

def test_question_authors_maps_client_id_to_student_name(client, svc, seeded):
    assert q(client, svc, "q-1").status_code == 201
    r = client.get(f"/internal/sessions/{SID}/question-authors", headers=svc)
    assert r.status_code == 200
    assert r.get_json() == {"authors": {"q-1": {"name": "SV Test"}}}


def test_question_authors_excludes_closed_and_unknown_session(client, svc, seeded):
    q(client, svc, "q-1")
    client.delete(f"/internal/sessions/{SID}/questions/q-1", headers=svc)
    assert client.get(f"/internal/sessions/{SID}/question-authors", headers=svc).get_json() == {"authors": {}}
    assert client.get(f"/internal/sessions/{GHOST}/question-authors", headers=svc).status_code == 404
    assert client.get("/internal/sessions/not-a-uuid/question-authors", headers=svc).status_code == 400


def test_question_authors_requires_service_token(client, make_token, seeded):
    assert client.get(f"/internal/sessions/{SID}/question-authors").status_code == 401
    assert client.get(f"/internal/sessions/{SID}/question-authors",
                      headers=make_token("giang_vien", "gv@example.com")).status_code == 403


def test_question_authors_email_only_when_requested(client, svc, seeded):
    """?include=email chỉ để ai-service kiểm quyền sở hữu (xóa câu hỏi của chính mình); mặc định không trả email."""
    assert q(client, svc, "q-1").status_code == 201
    plain = client.get(f"/internal/sessions/{SID}/question-authors", headers=svc).get_json()["authors"]
    with_email = client.get(f"/internal/sessions/{SID}/question-authors?include=email", headers=svc).get_json()["authors"]
    assert plain == {"q-1": {"name": "SV Test"}}
    assert with_email == {"q-1": {"name": "SV Test", "email": "sv@example.com"}}


def test_kicked_student_question_is_not_saved(app, client, seeded):
    """Sinh viên bị giảng viên mời ra khỏi buổi (migration 010): câu hỏi gửi trễ không được lưu vào DB."""
    svc = {"Authorization": "Bearer " + service_token()}
    with app.app_context():
        db.session.execute(text(
            f"INSERT INTO student_sessions (student_id, session_id, is_active, kicked_at, kick_reason) "
            f"VALUES (1, '{SID}', 0, CURRENT_TIMESTAMP, 'Làm ồn')"))
        db.session.commit()
    r = q(client, svc)
    assert r.status_code == 200 and r.get_json() == {"persisted": False, "reason": "author_not_member"}
    assert count(app, "questions") == 0
