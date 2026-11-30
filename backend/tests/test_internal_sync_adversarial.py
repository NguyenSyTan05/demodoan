"""Kiểm thử đối kháng cho /internal (ai-service -> Flask): xác thực, ẩn danh, idempotency, đầu vào xấu,
và đối chiếu SQL/migration với db.sql (không có PostgreSQL thật trong test, nên soi tĩnh).

Test đánh dấu xfail(strict) = lỗi sản phẩm đã tìm thấy (xem lý do trong mark); khi coder sửa xong test sẽ XPASS
-> strict làm fail để nhắc bỏ mark.
"""
import json
import re
import time
import uuid
from pathlib import Path

import jwt
import pytest
from sqlalchemy import text

from conftest import TEST_SECRET_KEY
from extensions import db
from routes import internal_sync

# Dùng lại fixture/helper của test coder (cùng schema SQLite con)
from test_internal_sync import (  # noqa: F401
    ENDED, GHOST, SID, answer, count, q, seeded, service_token, svc, tr,
)

ROOT = Path(__file__).resolve().parents[2]
DB_SQL = (ROOT / "db.sql").read_text(encoding="utf-8")
MIGRATION = (ROOT / "backend" / "migrations" / "005_persist_realtime_qa.sql").read_text(encoding="utf-8")
ROUTE_SRC = (ROOT / "backend" / "routes" / "internal_sync.py").read_text(encoding="utf-8")

CANCELLED = "33333333-3333-3333-3333-333333333333"
OTHER_LIVE = "44444444-4444-4444-4444-444444444444"
LIVE_OTHER_CLASS = "55555555-5555-5555-5555-555555555555"


@pytest.fixture()
def more_sessions(seeded):
    """Thêm phiên CANCELLED, một phiên LIVE thứ hai cùng lớp và một phiên LIVE của lớp khác (SV 1 không thuộc)."""
    with seeded.app_context():
        for stmt in (
            "INSERT INTO classes VALUES ('c2', 1, 'C2', 'Lop 2', 'ACTIVE')",
            f"INSERT INTO sessions (session_id, class_id, join_code, status) VALUES ('{CANCELLED}', 'c1', 'J3', 'CANCELLED')",
            f"INSERT INTO sessions (session_id, class_id, join_code, status) VALUES ('{OTHER_LIVE}', 'c1', 'J4', 'LIVE')",
            f"INSERT INTO sessions (session_id, class_id, join_code, status) VALUES ('{LIVE_OTHER_CLASS}', 'c2', 'J5', 'LIVE')",
        ):
            db.session.execute(text(stmt))
        db.session.commit()
    return seeded


def rows(app, sql, **params):
    with app.app_context():
        return [tuple(r) for r in db.session.execute(text(sql), params).all()]


ALL_ENDPOINTS = [
    ("post", f"/internal/sessions/{SID}/questions"),
    ("delete", f"/internal/sessions/{SID}/questions/q-1"),
    ("put", f"/internal/sessions/{SID}/answers/q-1"),
    ("delete", f"/internal/sessions/{SID}/answers/q-1"),
    ("get", f"/internal/sessions/{SID}/qa"),
    ("post", f"/internal/sessions/{SID}/transcripts"),
    ("get", f"/internal/sessions/{SID}/transcripts"),
]


# =====================================================================
# (a) Xác thực
# =====================================================================

@pytest.mark.parametrize("method,path", ALL_ENDPOINTS)
@pytest.mark.parametrize("role", ["sinh_vien", "student", "giang_vien", "admin"])
def test_every_internal_endpoint_forbids_user_tokens(client, make_token, seeded, method, path, role):
    r = getattr(client, method)(path, json={}, headers=make_token(role, "x@example.com"))
    assert r.status_code == 403
    assert db.session is not None and count(seeded, "questions") == 0


@pytest.mark.parametrize("method,path", ALL_ENDPOINTS)
def test_every_internal_endpoint_requires_a_token(client, seeded, method, path):
    assert getattr(client, method)(path, json={}).status_code == 401


@pytest.mark.parametrize("method,path", ALL_ENDPOINTS)
def test_bad_service_tokens_rejected_on_every_endpoint(client, seeded, method, path):
    now = int(time.time())
    base = {"sub": "ai-service", "role": "service", "type": "internal", "jti": "j", "iat": now, "nbf": now, "exp": now + 300}
    forged = jwt.encode(base, "z" * 48, algorithm="HS256")                       # sai chữ ký
    expired = jwt.encode({**base, "exp": now - 5}, TEST_SECRET_KEY, algorithm="HS256")
    not_yet = jwt.encode({**base, "nbf": now + 3600}, TEST_SECRET_KEY, algorithm="HS256")
    alg_none = jwt.encode(base, None, algorithm="none")                           # alg=none
    for token in (forged, expired, not_yet, alg_none, "garbage", ""):
        r = getattr(client, method)(path, json={}, headers={"Authorization": f"Bearer {token}"})
        assert r.status_code in (401, 422), (token[:15], r.status_code)
    assert count(seeded, "questions") == 0


@pytest.mark.parametrize("override", [{"type": "refresh"}, {"type": "access"}, {"type": None}, {"role": "admin"},
                                       {"role": "SERVICE"}, {"role": None}])
def test_service_claims_must_match_exactly(client, seeded, override):
    headers = {"Authorization": "Bearer " + service_token(**override)}
    assert client.get(f"/internal/sessions/{SID}/qa", headers=headers).status_code in (401, 403)


def test_service_token_never_works_outside_internal(app, client, svc, seeded):
    """Mọi route không thuộc /internal đã đòi JWT (401 khi không token) thì token service phải bị từ chối (400/401), không bao giờ qua."""
    checked = 0
    for rule in app.url_map.iter_rules():
        if rule.rule.startswith("/internal") or rule.endpoint == "static":
            continue
        path = re.sub(r"<(?:[^:>]+:)?[^>]+>", SID, rule.rule)
        for method in sorted(rule.methods - {"HEAD", "OPTIONS"}):
            fn = getattr(client, method.lower())
            anon = fn(path, json={})
            if anon.status_code != 401:
                continue  # route công khai hoặc không đòi JWT
            with_service = fn(path, json={}, headers=svc)
            # flask-jwt-extended: token_verification_loader False -> 400 'User claims verification failed'
            assert with_service.status_code in (400, 401), (method, rule.rule, with_service.status_code)
            checked += 1
    assert checked >= 5, "không tìm thấy route JWT nào để kiểm chứng"


def test_service_token_rejected_by_role_required_routes(client, svc, seeded):
    for method, path in (("get", "/admin/accounts"), ("get", "/giangvien/dashboard"), ("get", "/student/classes")):
        r = getattr(client, method)(path, headers=svc)
        assert r.status_code in (401, 404), (path, r.status_code)  # 404: route không tồn tại trong bản này, không phải 200/403


# =====================================================================
# (c) Ẩn danh
# =====================================================================

def test_snapshot_and_post_response_do_not_leak_identity(client, svc, seeded):
    r = q(client, svc, "q-1", {"author_email": "sv@example.com"})
    q(client, svc, "q-2", {"text": "Second?"})
    answer(client, svc, "q-1")
    blobs = [r.get_data(as_text=True),
             client.get(f"/internal/sessions/{SID}/qa", headers=svc).get_data(as_text=True),
             client.get(f"/internal/sessions/{SID}/transcripts", headers=svc).get_data(as_text=True)]
    with seeded.app_context():
        ssid = db.session.execute(text("SELECT student_session_id FROM questions LIMIT 1")).scalar()
    for blob in blobs:
        for secret in ("sv@example.com", "SV Test", "student_session", "author", "anonymous", "student_id", "email"):
            assert secret.lower() not in blob.lower(), secret
        assert len(str(ssid)) < 8 or str(ssid) not in blob


def test_questions_are_flagged_anonymous_and_scoped_to_their_session(client, svc, more_sessions):
    q(client, svc, "q-1")
    assert rows(more_sessions, "SELECT is_anonymous FROM questions") == [(1,)]
    other = client.get(f"/internal/sessions/{OTHER_LIVE}/qa", headers=svc).get_json()
    assert other == {"questions": [], "answers": []}


# =====================================================================
# (d) Thành viên / trạng thái phiên
# =====================================================================

def test_student_of_another_class_cannot_get_question_persisted(client, svc, more_sessions):
    r = q(client, svc, "q-x", sid=LIVE_OTHER_CLASS)           # SV 1 không thuộc lớp c2
    assert r.get_json() == {"persisted": False, "reason": "author_not_member"}
    assert count(more_sessions, "questions") == 0 and count(more_sessions, "student_sessions") == 0


@pytest.mark.parametrize("status", ["INACTIVE", "REMOVED", "ACTIVE"])
def test_membership_status_gate(client, svc, seeded, status):
    with seeded.app_context():
        db.session.execute(text("UPDATE class_members SET status = :s"), {"s": status})
        db.session.commit()
    persisted = q(client, svc).get_json().get("persisted")
    assert persisted is (status == "ACTIVE")


def test_inactive_account_and_email_case_and_whitespace(client, svc, seeded):
    assert q(client, svc, "a", {"author_email": "SV@Example.COM"}).get_json()["persisted"] is True
    assert q(client, svc, "b", {"author_email": " sv@example.com "}).get_json()["persisted"] is False  # không trim: chấp nhận được
    with seeded.app_context():
        db.session.execute(text("UPDATE students SET is_active = 0 WHERE student_id = 1"))
        db.session.commit()
    assert q(client, svc, "c").get_json()["reason"] == "author_not_member"


@pytest.mark.parametrize("email", [None, "", 123, ["sv@example.com"], {"a": 1}])
def test_author_email_wrong_types_never_500(client, svc, seeded, email):
    r = q(client, svc, "a", {"author_email": email})
    assert r.status_code == 200 and r.get_json()["persisted"] is False


@pytest.mark.parametrize("role", ["lecturer", "admin", "", None, 5, "STUDENT"])
def test_non_student_roles_never_persist_question(client, svc, seeded, role):
    assert q(client, svc, "a", {"author_role": role}).get_json()["persisted"] is False
    assert count(seeded, "questions") == 0


def test_question_on_ended_and_cancelled_sessions_does_not_crash(client, svc, more_sessions):
    # Hiện tại câu hỏi vẫn được nhận cho phiên đã đóng (đồng bộ muộn); chỉ yêu cầu không 5xx.
    for sid in (ENDED, CANCELLED):
        assert q(client, svc, "late", sid=sid).status_code in (200, 201, 409)


def test_transcripts_rejected_for_closed_sessions_and_nothing_written(client, svc, more_sessions):
    for sid in (ENDED, CANCELLED):
        assert tr(client, svc, sid=sid).status_code == 409
    assert count(more_sessions, "transcripts") == 0


@pytest.mark.parametrize("status", ["ended", "Cancelled"])
def test_closed_status_is_case_insensitive(client, svc, seeded, status):
    with seeded.app_context():
        db.session.execute(text("UPDATE sessions SET status = :s WHERE session_id = :sid"), {"s": status, "sid": SID})
        db.session.commit()
    assert tr(client, svc).status_code == 409


@pytest.mark.parametrize("bad", ["not-a-uuid", "123", "zzzzzzzz-zzzz-zzzz-zzzz-zzzzzzzzzzzz", "1" * 40, "%20", "--"])
@pytest.mark.parametrize("method,suffix", [
    ("post", "questions"), ("delete", "questions/q"), ("put", "answers/q"), ("delete", "answers/q"),
    ("get", "qa"), ("post", "transcripts"), ("get", "transcripts"),
])
def test_non_uuid_session_ids_get_400(client, svc, seeded, bad, method, suffix):
    r = getattr(client, method)(f"/internal/sessions/{bad}/{suffix}", json={"text": "x"}, headers=svc)
    assert r.status_code == 400 and r.get_json()["code"] == "invalid_session_id"


def test_uppercase_and_braced_uuid_map_to_same_session(client, svc, seeded):
    assert q(client, svc, "a", sid=SID.upper()).status_code == 201
    assert q(client, svc, "a", sid=SID).get_json().get("duplicate") is True
    assert count(seeded, "questions") == 1


# =====================================================================
# (b) Idempotency / race
# =====================================================================

def test_repeat_question_many_times_one_row_even_with_different_text(client, svc, seeded):
    first = q(client, svc, "dup", {"text": "original text"}).get_json()["question_id"]
    for i in range(4):
        r = q(client, svc, "dup", {"text": f"changed {i}"})
        assert r.get_json()["question_id"] == first and r.get_json()["duplicate"] is True
    assert rows(seeded, "SELECT original_text FROM questions") == [("original text",)]
    assert count(seeded, "student_sessions") == 1


def test_uuid_client_id_case_variants_do_not_duplicate(client, svc, seeded):
    cid = str(uuid.uuid4())
    a = q(client, svc, cid).get_json()["question_id"]
    b = q(client, svc, cid.upper()).get_json()["question_id"]
    assert a == b and count(seeded, "questions") == 1


def test_same_uuid_client_id_in_two_sessions_gets_distinct_ids(client, svc, more_sessions):
    cid = str(uuid.uuid4())
    a = q(client, svc, cid, sid=SID).get_json()["question_id"]
    b = q(client, svc, cid, sid=OTHER_LIVE).get_json()["question_id"]
    assert a == cid and b != cid
    assert count(more_sessions, "questions") == 2
    # đọc lại theo từng phiên vẫn ra id client
    assert client.get(f"/internal/sessions/{OTHER_LIVE}/qa", headers=svc).get_json()["questions"][0]["id"] == cid


def test_race_lost_between_lookup_and_insert_is_still_idempotent(client, svc, seeded, monkeypatch):
    """Mô phỏng 2 request cùng qua bước 'chưa có': request 1 đã commit xong trước INSERT của request 2."""
    first = q(client, svc, "race").get_json()["question_id"]
    real = internal_sync._find_question
    calls = {"n": 0}

    def blind_first_lookup(session_id, ref):
        calls["n"] += 1
        return None if calls["n"] == 1 else real(session_id, ref)

    monkeypatch.setattr(internal_sync, "_find_question", blind_first_lookup)
    r = q(client, svc, "race", {"text": "racing duplicate"})
    assert r.status_code == 201 and r.get_json()["question_id"] == first
    assert count(seeded, "questions") == 1 and count(seeded, "student_sessions") == 1


def test_race_on_transcript_insert_keeps_single_row(client, svc, seeded):
    for _ in range(3):
        assert tr(client, svc, chunk=5).status_code == 201
    assert count(seeded, "transcripts") == 1 and count(seeded, "transcript_translations") == 1


def test_closed_question_stays_closed_when_client_resends(client, svc, seeded):
    q(client, svc, "gone")
    client.delete(f"/internal/sessions/{SID}/questions/gone", headers=svc)
    assert q(client, svc, "gone").get_json().get("duplicate") is True
    assert client.get(f"/internal/sessions/{SID}/qa", headers=svc).get_json()["questions"] == []
    assert rows(seeded, "SELECT status FROM questions") == [("CLOSED",)]


def test_answer_on_closed_question_does_not_reopen_it_or_show_in_snapshot(client, svc, seeded):
    q(client, svc, "gone")
    client.delete(f"/internal/sessions/{SID}/questions/gone", headers=svc)
    assert answer(client, svc, "gone").status_code == 200
    assert rows(seeded, "SELECT status FROM questions") == [("CLOSED",)]
    snap = client.get(f"/internal/sessions/{SID}/qa", headers=svc).get_json()
    assert snap == {"questions": [], "answers": []}


def test_answer_language_switch_clears_other_column_and_snapshot_picks_current(client, svc, seeded):
    q(client, svc, "a")
    answer(client, svc, "a", {"answer_text": "English answer"})
    answer(client, svc, "a", {"answer_text": "Câu trả lời tiếng Việt"})
    assert rows(seeded, "SELECT answer_en, answer_vi FROM answers") == [("", "Câu trả lời tiếng Việt")]
    snap = client.get(f"/internal/sessions/{SID}/qa", headers=svc).get_json()
    assert snap["answers"][0]["answer_text"] == "Câu trả lời tiếng Việt"


def test_answer_by_question_uuid_resolves_without_client_ref(client, svc, seeded):
    qid = q(client, svc, "ref-a").get_json()["question_id"]
    assert answer(client, svc, qid).status_code == 200  # tra theo question_id khi id là UUID
    assert count(seeded, "answers") == 1


@pytest.mark.parametrize("total", [None, "3", 0, -4, True, 2.5, [], {}])
def test_answer_total_count_is_coerced_to_one(client, svc, seeded, total):
    q(client, svc, "a")
    assert answer(client, svc, "a", {"total_count": total}).status_code == 200
    assert rows(seeded, "SELECT total_count FROM answers") == [(1,)]


def test_answer_in_unknown_session_or_question_is_404_and_writes_nothing(client, svc, seeded):
    assert answer(client, svc, "nope").status_code == 404
    assert count(seeded, "answers") == 0 and count(seeded, "question_groups") == 0


# =====================================================================
# (h) Dữ liệu người dùng xấu
# =====================================================================

NASTY_TEXTS = [
    "Robert'); DROP TABLE questions;--",
    "' OR '1'='1",
    "{{7*7}} ${jndi:ldap://x} <script>alert(1)</script>",
    "Emoji 🚀👩‍💻 RTL ‮evil‬ tab\t newline\n end",
    "Tiếng Việt có dấu: Ừ, đây là câu hỏi về con trỏ?",
    "\u0000"[:0] + "ok",
    "a" * 5000,
    "%s %d {0} :text :sid",
]


@pytest.mark.parametrize("body", NASTY_TEXTS)
def test_nasty_question_text_is_stored_verbatim_and_tables_survive(client, svc, seeded, body):
    r = q(client, svc, "n", {"text": body})
    assert r.status_code == 201
    assert rows(seeded, "SELECT original_text FROM questions") == [(body.strip(),)]
    snap = client.get(f"/internal/sessions/{SID}/qa", headers=svc).get_json()
    assert snap["questions"][0]["text"] == body.strip()


@pytest.mark.parametrize("body", [None, "", "   ", "\n\t", 7, ["a"], {"a": 1}, True, "a" * 5001])
def test_bad_question_text_is_422(client, svc, seeded, body):
    assert q(client, svc, "n", {"text": body}).status_code == 422
    assert count(seeded, "questions") == 0


@pytest.mark.parametrize("cid", [None, "", 5, ["a"], "x" * 101])
def test_bad_client_id_is_422(client, svc, seeded, cid):
    assert q(client, svc, "ignored", {"client_id": cid}).status_code == 422


def test_client_id_special_characters_roundtrip(client, svc, seeded):
    for cid in ("q/1", "q 2", "q?x=1", "đ-ê", "a" * 100):
        assert q(client, svc, cid).status_code == 201, cid
    ids = {x["id"] for x in client.get(f"/internal/sessions/{SID}/qa", headers=svc).get_json()["questions"]}
    assert ids == {"q/1", "q 2", "q?x=1", "đ-ê", "a" * 100}


@pytest.mark.parametrize("payload", ["not json", "[]", "null", "123", '"str"', ""])
def test_non_object_bodies_are_422_not_500(client, svc, seeded, payload):
    h = {**svc, "Content-Type": "application/json"}
    for method, path in (("post", f"/internal/sessions/{SID}/questions"), ("put", f"/internal/sessions/{SID}/answers/q"),
                         ("post", f"/internal/sessions/{SID}/transcripts")):
        assert getattr(client, method)(path, data=payload, headers=h).status_code in (404, 422)


@pytest.mark.parametrize("stamp", [None, "", "abc", 12345, "2026-13-45T99:00:00Z", "9999-12-31T23:59:59Z",
                                   "0001-01-01T00:00:00Z", "2026-01-01T08:00:00.123456789Z", "2026-01-01 08:00:00+07:00",
                                   {"a": 1}])
def test_weird_timestamps_never_500(client, svc, seeded, stamp):
    r = q(client, svc, "t", {"timestamp": stamp})
    assert r.status_code == 201
    snap = client.get(f"/internal/sessions/{SID}/qa", headers=svc)
    assert snap.status_code == 200 and snap.get_json()["questions"][0]["timestamp"]


def test_snapshot_orders_questions_by_timestamp_not_arrival(client, svc, seeded):
    q(client, svc, "late", {"timestamp": "2026-01-01T09:00:00Z"})
    q(client, svc, "early", {"timestamp": "2026-01-01T08:00:00Z"})
    ids = [x["id"] for x in client.get(f"/internal/sessions/{SID}/qa", headers=svc).get_json()["questions"]]
    assert ids == ["early", "late"]  # câu hỏi luôn đứng trước/được nạp trước câu trả lời tương ứng


def test_transcript_field_validation(client, svc, seeded):
    for body in ({"chunk_index": True}, {"chunk_index": 1.5}, {"chunk_index": "1"}, {"chunk_index": None},
                 {"original_text": " "}, {"original_text": "x" * 20001}, {"source_lang": "MIXED"},
                 {"source_lang": None}, {"source_lang": 5}):
        assert tr(client, svc, body=body).status_code == 422, body
    assert tr(client, svc, chunk=0, body={"original_text": "x" * 20000}).status_code == 201
    # target_lang xấu -> suy ra từ source; số xấu -> NULL, không 500
    assert tr(client, svc, chunk=2, body={"target_lang": "zz", "start_seconds": "a", "end_seconds": -1,
                                           "processing_time_ms": -5, "translated_text": " "}).status_code == 201
    assert rows(seeded, "SELECT start_seconds, end_seconds FROM transcripts WHERE chunk_index = 2") == [(None, None)]
    assert rows(seeded, "SELECT COUNT(*) FROM transcript_translations tt JOIN transcripts t "
                        "ON t.transcript_id = tt.transcript_id WHERE t.chunk_index = 2") == [(0,)]


def test_transcript_nasty_text_roundtrip(client, svc, seeded):
    for i, body in enumerate(NASTY_TEXTS):
        assert tr(client, svc, chunk=i, body={"original_text": body, "translated_text": body}).status_code == 201
    items = client.get(f"/internal/sessions/{SID}/transcripts?limit=200", headers=svc).get_json()["items"]
    assert [x["original_text"] for x in items] == [t.strip() for t in NASTY_TEXTS]


@pytest.mark.parametrize("limit,expected_len", [("abc", 50), ("", 50), ("0", 1), ("-5", 1), ("1", 1), ("999999999", 60),
                                                ("1.5", 50)])
def test_transcript_limit_parsing(client, svc, seeded, limit, expected_len):
    for i in range(60):
        tr(client, svc, chunk=i, body={"original_text": f"l{i}", "translated_text": None})
    r = client.get(f"/internal/sessions/{SID}/transcripts?limit={limit}", headers=svc)
    assert r.status_code == 200
    data = r.get_json()
    assert len(data["items"]) == expected_len and data["max_chunk_index"] == 59
    assert [x["chunk_index"] for x in data["items"]] == sorted(x["chunk_index"] for x in data["items"])
    assert data["items"][-1]["chunk_index"] == 59


def test_transcript_limit_is_capped_at_200(client, svc, seeded):
    with seeded.app_context():
        for i in range(250):
            db.session.execute(text(
                "INSERT INTO transcripts (transcript_id, session_id, chunk_index, original_text, language) "
                "VALUES (:t, :s, :i, 'x', 'EN')"), {"t": str(uuid.uuid4()), "s": SID, "i": i})
        db.session.commit()
    items = client.get(f"/internal/sessions/{SID}/transcripts?limit=100000", headers=svc).get_json()["items"]
    assert len(items) == 200 and items[-1]["chunk_index"] == 249


# =====================================================================
# Lỗi sản phẩm đã tìm thấy (xfail strict)
# =====================================================================

def test_conflicting_chunk_index_must_not_corrupt_existing_translation(client, svc, seeded):
    tr(client, svc, chunk=1, body={"original_text": "Hello class", "translated_text": "Xin chào lớp"})
    r = tr(client, svc, chunk=1, body={"original_text": "Today we study pointers", "translated_text": "Hôm nay học con trỏ"})
    stored = rows(seeded, "SELECT t.original_text, tt.translated_text FROM transcripts t "
                          "JOIN transcript_translations tt ON tt.transcript_id = t.transcript_id")
    # Chấp nhận: từ chối (409) hoặc ghi đúng; không chấp nhận: original cũ + translated mới
    assert stored != [("Hello class", "Hôm nay học con trỏ")], stored
    assert r.status_code in (201, 409)


@pytest.mark.parametrize("value", [1e12, float("inf")])
def test_seconds_outside_numeric_12_3_must_be_rejected_or_clamped(client, svc, seeded, value):
    body = json.dumps({"chunk_index": 1, "original_text": "x", "source_lang": "en", "start_seconds": value})
    r = client.post(f"/internal/sessions/{SID}/transcripts", data=body, headers={**svc, "Content-Type": "application/json"})
    stored = rows(seeded, "SELECT start_seconds FROM transcripts")
    assert r.status_code in (400, 422) or (stored and (stored[0][0] is None or abs(stored[0][0]) < 1e9))


def test_int32_overflow_is_validated(client, svc, seeded):
    q(client, svc, "a")
    r1 = answer(client, svc, "a", {"total_count": 2**31})
    r2 = tr(client, svc, chunk=2**31)
    stored = rows(seeded, "SELECT total_count FROM answers")
    assert (r1.status_code == 422 or stored[0][0] < 2**31) and r2.status_code == 422


def test_nul_character_in_text_is_rejected_or_stripped(client, svc, seeded):
    r = q(client, svc, "nul", {"text": "hello\u0000world"})
    stored = rows(seeded, "SELECT original_text FROM questions")
    assert r.status_code in (400, 422) or all("\u0000" not in s[0] for s in stored)
    r2 = tr(client, svc, chunk=9, body={"original_text": "a\u0000b", "translated_text": "c\u0000d"})
    stored2 = rows(seeded, "SELECT original_text FROM transcripts")
    assert r2.status_code in (400, 422) or all("\u0000" not in s[0] for s in stored2)


def test_history_has_one_item_per_chunk_even_with_two_translations(client, svc, seeded):
    tr(client, svc, chunk=1, body={"target_lang": "vi", "translated_text": "xin chào"})
    tr(client, svc, chunk=1, body={"target_lang": "en", "translated_text": "hello again"})
    items = client.get(f"/internal/sessions/{SID}/transcripts", headers=svc).get_json()["items"]
    assert [x["chunk_index"] for x in items] == [1]


# =====================================================================
# (e) SQL / migration soi tĩnh so với db.sql (Postgres thật không có trong test)
# =====================================================================

def _tables():
    out = {}
    for m in re.finditer(r"CREATE TABLE (\w+) \((.*?)\n\);", DB_SQL, flags=re.S):
        cols = set()
        for line in m.group(2).splitlines():
            line = line.strip()
            cm = re.match(r"(\w+)\s+[A-Za-z]", line)
            if cm and cm.group(1).upper() not in {"UNIQUE", "CHECK", "PRIMARY", "FOREIGN", "CONSTRAINT"}:
                cols.add(cm.group(1))
        out[m.group(1)] = cols
    return out


def test_every_insert_and_update_column_exists_in_db_sql():
    tables = _tables()
    assert {"questions", "answers", "transcripts", "transcript_translations", "question_groups",
            "question_group_members", "student_sessions"} <= set(tables)
    for m in re.finditer(r"INSERT INTO (\w+)\s*\(([^)]*)\)", ROUTE_SRC):
        cols = {c.strip() for c in m.group(2).split(",")}
        assert cols <= tables[m.group(1)], (m.group(1), cols - tables[m.group(1)])
    for m in re.finditer(r"UPDATE (\w+) SET (.*?)(?:WHERE|\"\"\")", ROUTE_SRC, flags=re.S):
        assigned = set(re.findall(r"(\w+)\s*=", m.group(2)))
        assert assigned <= tables[m.group(1)], (m.group(1), assigned - tables[m.group(1)])


def test_on_conflict_targets_match_unique_constraints_in_db_sql():
    """ON CONFLICT (cols) trên PostgreSQL phải khớp đúng một UNIQUE/PK (chỉ mục từng phần cần cả WHERE)."""
    tables = {m.group(1): m.group(2) for m in re.finditer(r"CREATE TABLE (\w+) \((.*?)\n\);", DB_SQL, flags=re.S)}
    expected = {
        "student_sessions": "student_id, session_id",
        "transcripts": "session_id, chunk_index",
        "transcript_translations": "transcript_id, target_language",
        "question_group_members": "group_id, question_id",
        "answer_recipients": "answer_id, student_session_id",
    }
    targets = re.findall(r"INSERT INTO (\w+)(?:(?!INSERT INTO).)*?ON CONFLICT\s*\(([^)]*)\)", ROUTE_SRC, flags=re.S)
    assert targets, "không thấy ON CONFLICT (cột)"
    for table, cols in targets:
        cols = re.sub(r"\s+", " ", cols).strip()
        assert expected[table] == cols
        assert f"UNIQUE ({cols})" in tables[table], (table, cols)
    # ON CONFLICT trần (không đích) là cách duy nhất an toàn với chỉ mục từng phần uq_questions_session_client_ref
    assert "ON CONFLICT (session_id, client_ref)" not in ROUTE_SRC


def test_migration_005_is_idempotent_and_matches_db_sql():
    assert re.search(r"ALTER TABLE questions\s+ADD COLUMN IF NOT EXISTS client_ref VARCHAR\(100\)", MIGRATION)
    assert re.search(r"ALTER TABLE answers\s+ADD COLUMN IF NOT EXISTS total_count INTEGER NOT NULL DEFAULT 1", MIGRATION)
    assert re.search(r"CREATE UNIQUE INDEX IF NOT EXISTS uq_questions_session_client_ref\s+ON questions\(session_id, client_ref\)\s+"
                     r"WHERE client_ref IS NOT NULL", MIGRATION)
    tables = _tables()
    assert "client_ref" in tables["questions"] and "total_count" in tables["answers"]
    assert re.search(r"client_ref VARCHAR\(100\)", DB_SQL)
    assert re.search(r"total_count INTEGER NOT NULL DEFAULT 1", DB_SQL)
    assert re.search(r"CREATE UNIQUE INDEX uq_questions_session_client_ref ON questions\(session_id, client_ref\) "
                     r"WHERE client_ref IS NOT NULL;", DB_SQL)
    for stmt in re.split(r";\s*\n", re.sub(r"--[^\n]*", "", MIGRATION)):
        if stmt.strip():
            assert "IF NOT EXISTS" in stmt, stmt  # chạy lại không lỗi


def test_literals_written_by_routes_satisfy_check_constraints():
    questions_ddl = re.search(r"CREATE TABLE questions \((.*?)\n\);", DB_SQL, flags=re.S).group(1)
    for value in ("PENDING", "ANSWERED", "CLOSED"):
        assert f"'{value}'" in questions_ddl
    groups_ddl = re.search(r"CREATE TABLE question_groups \((.*?)\n\);", DB_SQL, flags=re.S).group(1)
    for value in ("OPEN", "ANSWERED"):
        assert f"'{value}'" in groups_ddl
    assert "'LECTURER'" in DB_SQL and "'STT'" in DB_SQL and "'AI'" in DB_SQL
    # language của câu hỏi chỉ EN/VI (CHECK EN/VI/MIXED); của phụ đề EN/VI (CHECK có thêm MIXED/UNKNOWN)
    assert internal_sync._detect_lang("hello") == "EN" and internal_sync._detect_lang("xin chào đ") == "VI"
    assert internal_sync._lang_code("mixed") is None and internal_sync._lang_code(" en ") == "EN"


def test_sql_uses_only_portable_bind_params_no_string_formatting():
    """Mọi giá trị người dùng phải qua bind param: không f-string/format/% trong text(...)."""
    assert not re.search(r"text\(\s*f[\"']", ROUTE_SRC)
    assert ".format(" not in ROUTE_SRC and not re.search(r"\"\s*%\s*\(", ROUTE_SRC)
