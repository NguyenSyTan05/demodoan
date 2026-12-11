"""Tóm tắt + ghi chú sinh viên lưu bền qua Flask /internal (tài liệu C1SE.38: lesson_summaries,
lesson_summary_versions, student_notes) và nạp lại khi máy không có file cục bộ."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

from modules.summary import router as summary_router
from modules.summary.schema import LessonSummaryRecord, StudentNoteRequest
from modules.summary.summary_store import DiskBackedSummaryStore

ROOM = "11111111-1111-1111-1111-111111111111"
SAVED = {
    "session_id": ROOM, "lesson_title": "Deadlock", "detected_subject": "Hệ điều hành", "overview": "Bài từ DB",
    "version_number": 3,
    "generation_status": "COMPLETED", "updated_at": "2026-12-12T08:00:00Z",
}
NOTE = {"note_id": "22222222-2222-2222-2222-222222222222", "owner_email": "sv@example.com", "title": "Ghi chú",
        "content": "Nội dung", "source_type": "PERSONAL", "is_pinned": True, "updated_at": "2026-12-12T08:05:00Z"}


class _Stores:
    def __init__(self, tmp_path):
        self.tmp_path, self.items = tmp_path, {}

    def get(self, session):
        if session not in self.items:
            self.items[session] = DiskBackedSummaryStore(session=session, base_dir=self.tmp_path)
        return self.items[session]


def _request(tmp_path, sync):
    return SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(summary_stores=_Stores(tmp_path), flask_sync=sync)))


def _record(**over):
    return LessonSummaryRecord(**{**SAVED, "overview": "Bản mới", "version_number": 1, **over})


def test_saved_summary_is_sent_to_flask_and_empty_is_not(tmp_path, make_sync, internal_flask):
    async def scenario():
        sync = make_sync()
        await sync.start()
        req = _request(tmp_path, sync)
        store = req.app.state.summary_stores.get(ROOM)
        summary_router._save_summary(req, store, ROOM, _record())
        summary_router._save_summary(req, store, ROOM, _record(generation_status="EMPTY"))
        await sync.flush()
        await sync.stop()

    asyncio.run(scenario())
    writes = internal_flask.writes()
    assert [(c["method"], c["path"]) for c in writes] == [("PUT", f"/internal/sessions/{ROOM}/summary")]
    assert writes[0]["json"]["summary"]["overview"] == "Bản mới"
    assert writes[0]["claims"]["role"] == "service"


def test_store_is_restored_from_db_once(tmp_path, make_sync, internal_flask):
    internal_flask.responses[("GET", "/summary")] = (200, {"summary": SAVED, "notes": [NOTE]})

    async def scenario():
        sync = make_sync()
        await sync.start()
        req = _request(tmp_path, sync)
        first = await summary_router._store(req, ROOM)
        again = await summary_router._store(req, ROOM)
        await sync.stop()
        return first, again

    first, again = asyncio.run(scenario())
    assert first is again and len(internal_flask.reads()) == 1
    assert first.get_summary().overview == "Bài từ DB" and first.get_summary().version_number == 3
    notes = first.list_notes("sv@example.com")
    assert [(n.note_id, n.title, n.is_pinned) for n in notes] == [(NOTE["note_id"], "Ghi chú", True)]
    # đã ghi bộ đệm cục bộ: khởi động lại không cần Flask
    assert DiskBackedSummaryStore(session=ROOM, base_dir=tmp_path).get_summary().overview == "Bài từ DB"


def test_flask_error_keeps_local_and_retries_later(tmp_path, make_sync, internal_flask):
    internal_flask.fail_next = 1

    async def scenario():
        sync = make_sync()
        await sync.start()
        req = _request(tmp_path, sync)
        store = await summary_router._store(req, ROOM)
        assert store.get_summary() is None and not getattr(store, "_db_hydrated", False)
        internal_flask.responses[("GET", "/summary")] = (200, {"summary": SAVED, "notes": []})
        await summary_router._store(req, ROOM)
        await sync.stop()
        return store

    store = asyncio.run(scenario())
    assert len(internal_flask.reads()) == 2 and store.get_summary().overview == "Bài từ DB"


def test_local_summary_not_overwritten_by_db(tmp_path):
    store = DiskBackedSummaryStore(session=ROOM, base_dir=tmp_path)
    store.save_summary(_record(overview="Bản cục bộ"))
    store.restore(SAVED, [NOTE, {"bad": 1}])
    assert store.get_summary().overview == "Bản cục bộ"
    assert len(store.list_notes("sv@example.com")) == 1


def test_notes_sent_and_deleted_with_owner(tmp_path, make_sync, internal_flask):
    async def scenario():
        sync = make_sync()
        await sync.start()
        req = _request(tmp_path, sync)
        access = SimpleNamespace(session=ROOM, user=SimpleNamespace(sub="sv@example.com"))
        note = await summary_router.save_personal_note(
            StudentNoteRequest(title="T", content="C", is_pinned=True), req, access)
        await summary_router.delete_personal_note(note.note_id, req, access)
        await sync.flush()
        await sync.stop()
        return note

    note = asyncio.run(scenario())
    writes = internal_flask.writes()
    assert [(c["method"], c["path"]) for c in writes] == [
        ("PUT", f"/internal/sessions/{ROOM}/notes/{note.note_id}"),
        ("DELETE", f"/internal/sessions/{ROOM}/notes/{note.note_id}"),
    ]
    assert writes[0]["json"] == {"owner_email": "sv@example.com", "title": "T", "content": "C",
                                 "source_type": "PERSONAL", "is_pinned": True}
    assert writes[1]["json"] == {"owner_email": "sv@example.com"}


def test_persistence_off_uses_local_file_only(tmp_path):
    req = _request(tmp_path, SimpleNamespace(enabled=False))
    store = asyncio.run(summary_router._store(req, ROOM))
    saved = summary_router._save_summary(req, store, ROOM, _record())
    assert saved.version_number == 1 and (tmp_path / f"{ROOM}.json").is_file()
