"""Danh sách file của buổi học và chọn file PDF đang trình chiếu (Mục 4 kế hoạch Duyên, migration 011).

SQL của hai route mới viết trung tính (CAST ... AS TEXT) nên chạy được trên SQLite. Route tải lên và truy vấn
"file đang chiếu được ưu tiên" dùng LATERAL (chỉ PostgreSQL) nên không chạy ở đây.
"""
import pytest
from sqlalchemy import text

import schema_features
from extensions import db
from test_session_closed import LIVE_SID, OTHER_ENDED_SID, pg_sql_on_sqlite, seeded  # noqa: F401

GV = ("giang_vien", "gv@example.com")
GV_OTHER = ("giang_vien", "gv2@example.com")
SV = ("sinh_vien", "sv@example.com")

PDF_ID = "b1111111-1111-1111-1111-111111111111"
DOCX_ID = "b2222222-2222-2222-2222-222222222222"
PDF2_ID = "b3333333-3333-3333-3333-333333333333"
OTHER_SESSION_PDF_ID = "b4444444-4444-4444-4444-444444444444"

SCHEMA = """CREATE TABLE lecture_files (file_id TEXT PRIMARY KEY, class_id TEXT, session_id TEXT,
    file_name TEXT NOT NULL, original_file_name TEXT, file_extension TEXT, file_size_bytes INTEGER,
    storage_type TEXT NOT NULL DEFAULT 'BYTEA', file_category TEXT NOT NULL DEFAULT 'LECTURE',
    uploaded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)"""


@pytest.fixture()
def files(app, seeded, pg_sql_on_sqlite):  # noqa: F811
    schema_features.clear_cache()
    with app.app_context():
        db.session.execute(text(SCHEMA))
        for fid, sid, name, ext, storage, uploaded in [
            (PDF_ID, LIVE_SID, "bai1.pdf", "pdf", "BYTEA", "2026-12-02 08:00:00"),
            (DOCX_ID, LIVE_SID, "ghichu.docx", "docx", "BYTEA", "2026-12-02 09:00:00"),
            (PDF2_ID, LIVE_SID, "bai2.pdf", "pdf", "BYTEA", "2026-12-02 10:00:00"),
            (OTHER_SESSION_PDF_ID, OTHER_ENDED_SID, "khac.pdf", "pdf", "BYTEA", "2026-12-02 07:00:00"),
        ]:
            db.session.execute(text(
                "INSERT INTO lecture_files (file_id, session_id, file_name, original_file_name, file_extension, "
                "file_size_bytes, storage_type, uploaded_at) VALUES (:f, :s, :n, :n, :e, 1000, :st, :u)"),
                {"f": fid, "s": sid, "n": name, "e": ext, "st": storage, "u": uploaded})
        db.session.commit()
    yield app
    with app.app_context():
        db.session.remove()
        db.session.execute(text("DROP TABLE IF EXISTS lecture_files"))
        db.session.commit()
    schema_features.clear_cache()


def list_files(client, make_token, who=GV, sid=LIVE_SID):
    return client.get(f"/auth/lecturer/sessions/{sid}/materials/files", headers=make_token(*who))


def present(client, make_token, file_id, who=GV, sid=LIVE_SID):
    return client.put(f"/auth/lecturer/sessions/{sid}/presenting", json={"fileId": file_id}, headers=make_token(*who))


def test_list_shows_files_newest_first_with_presentable_flag(client, make_token, files):
    r = list_files(client, make_token)
    assert r.status_code == 200
    body = r.get_json()
    assert body["presentSupported"] is True and body["presentingFileId"] is None
    assert [f["fileName"] for f in body["files"]] == ["bai2.pdf", "ghichu.docx", "bai1.pdf"]  # chỉ file của buổi này
    by_name = {f["fileName"]: f for f in body["files"]}
    assert by_name["bai1.pdf"]["presentable"] is True and by_name["bai1.pdf"]["previewUrl"].endswith("/materials/preview")
    assert by_name["ghichu.docx"]["presentable"] is False and by_name["ghichu.docx"]["previewUrl"] is None
    assert all(f["presenting"] is False for f in body["files"])


def test_present_pdf_marks_it_and_can_be_cleared(client, make_token, files):
    assert present(client, make_token, PDF_ID).get_json() == {"presentingFileId": PDF_ID}
    body = list_files(client, make_token).get_json()
    assert body["presentingFileId"] == PDF_ID
    assert [f["fileName"] for f in body["files"] if f["presenting"]] == ["bai1.pdf"]

    assert present(client, make_token, PDF2_ID).status_code == 200  # đổi sang file khác
    assert list_files(client, make_token).get_json()["presentingFileId"] == PDF2_ID

    assert present(client, make_token, None).get_json() == {"presentingFileId": None}  # bỏ chọn
    assert list_files(client, make_token).get_json()["presentingFileId"] is None


def test_cannot_present_word_or_foreign_file(client, make_token, files):
    r = present(client, make_token, DOCX_ID)
    assert r.status_code == 422 and r.get_json()["code"] == "not_presentable"
    assert present(client, make_token, OTHER_SESSION_PDF_ID).status_code == 404   # file của buổi khác
    assert present(client, make_token, "b9999999-9999-9999-9999-999999999999").status_code == 404
    assert present(client, make_token, "not-a-uuid").status_code == 400
    assert client.put(f"/auth/lecturer/sessions/{LIVE_SID}/presenting", json={}, headers=make_token(*GV)).status_code == 400
    assert list_files(client, make_token).get_json()["presentingFileId"] is None


@pytest.mark.parametrize("who,status", [(GV_OTHER, 404), (SV, 403)])
def test_only_owner_lecturer(client, make_token, files, who, status):
    assert list_files(client, make_token, who=who).status_code == status
    assert present(client, make_token, PDF_ID, who=who).status_code == status
    assert list_files(client, make_token).get_json()["presentingFileId"] is None


def test_requires_token(client, files):
    assert client.get(f"/auth/lecturer/sessions/{LIVE_SID}/materials/files").status_code == 401
    assert client.put(f"/auth/lecturer/sessions/{LIVE_SID}/presenting", json={"fileId": None}).status_code == 401


def test_unavailable_before_migration(app, client, make_token, files):
    """Chưa áp migration 011: danh sách vẫn xem được, chọn file đang chiếu trả 503 (không làm hỏng gì)."""
    with app.app_context():
        db.session.execute(text("ALTER TABLE sessions DROP COLUMN presenting_file_id"))
        db.session.commit()
    schema_features.clear_cache()
    try:
        body = list_files(client, make_token).get_json()
        assert body["presentSupported"] is False and body["presentingFileId"] is None and len(body["files"]) == 3
        r = present(client, make_token, PDF_ID)
        assert r.status_code == 503 and r.get_json()["code"] == "presenting_unavailable"
    finally:
        schema_features.clear_cache()
