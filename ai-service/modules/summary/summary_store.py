"""
summary_store.py (modules/summary)
===================================
Kho lưu trữ bản tóm tắt bài giảng (kèm lịch sử phiên bản) và ghi chú học tập
của sinh viên theo từng phiên học. Dữ liệu được ghi bền vững xuống đĩa JSON
(`transcripts/summaries/<session>.json`) nên không bị mất khi khởi động lại
FastAPI server. Bản lưu chính theo tài liệu C1SE.38 là DB: router gửi tóm tắt, phiên bản và ghi chú
sinh viên qua Flask `/internal` (lesson_summaries, lesson_summary_versions, student_notes) và nạp lại
bằng `restore()` khi máy này không có file.
"""

from __future__ import annotations

import json
import logging
import re
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from modules.summary.schema import LessonSummaryRecord, StudentNoteOutput, StudentNoteRequest

logger = logging.getLogger("classbridge.summary_store")

_DEFAULT_SUMMARY_DIR = Path(__file__).resolve().parents[2] / "transcripts" / "summaries"


def _safe_filename(session: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_\-]", "_", session or "default")[:80] or "default"


class DiskBackedSummaryStore:
    """Lưu trữ an toàn đa luồng cho 1 phiên học, đồng bộ bền vững xuống file JSON."""

    def __init__(self, session: str = "", base_dir: Path | None = None) -> None:
        self._session = session
        self._dir = base_dir or _DEFAULT_SUMMARY_DIR
        self._lock = threading.Lock()
        self._summary: LessonSummaryRecord | None = None
        self._versions: list[dict[str, Any]] = []
        self._notes: dict[str, StudentNoteOutput] = {}
        self._loaded = False

    def _path(self) -> Path:
        return self._dir / f"{_safe_filename(self._session)}.json"

    def _ensure_loaded(self) -> None:
        if self._loaded:
            return
        self._loaded = True
        p = self._path()
        if not p.is_file():
            return
        try:
            raw = json.loads(p.read_text(encoding="utf-8"))
            if raw.get("summary"):
                self._summary = LessonSummaryRecord(**raw["summary"])
            self._versions = list(raw.get("versions") or [])
            for n in raw.get("notes") or []:
                note = StudentNoteOutput(**n)
                self._notes[note.note_id] = note
        except Exception:
            logger.warning("Không đọc được file summary cũ %s", p, exc_info=True)

    def _persist(self) -> None:
        try:
            self._dir.mkdir(parents=True, exist_ok=True)
            payload = {
                "summary": self._summary.model_dump() if self._summary else None,
                "versions": self._versions[-20:],
                "notes": [n.model_dump() for n in self._notes.values()],
            }
            self._path().write_text(
                json.dumps(payload, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        except Exception:
            logger.warning("Không ghi được file summary cho phiên '%s'", self._session, exc_info=True)

    def restore(self, summary: dict | None, notes: list[dict]) -> None:
        """Nạp bản đã lưu trong DB (qua Flask) khi máy này không có file: chỉ thêm cái còn thiếu, không đè bản cục bộ."""
        with self._lock:
            self._ensure_loaded()
            changed = False
            if self._summary is None and isinstance(summary, dict):
                try:
                    self._summary = LessonSummaryRecord(**summary)
                    changed = True
                except Exception:
                    logger.warning("Bỏ qua bản tóm tắt hỏng khi nạp lại phiên '%s'", self._session, exc_info=True)
            for raw in notes or []:
                try:
                    if raw["note_id"] in self._notes:
                        continue
                    self._notes[raw["note_id"]] = StudentNoteOutput(
                        note_id=raw["note_id"], owner=raw["owner_email"], session_id=self._session,
                        title=raw["title"], content=raw.get("content") or "",
                        source_type=raw.get("source_type") or "PERSONAL", is_pinned=bool(raw.get("is_pinned")),
                        updated_at=raw.get("updated_at") or datetime.now(timezone.utc).isoformat(),
                    )
                    changed = True
                except Exception:
                    logger.warning("Bỏ qua ghi chú hỏng khi nạp lại phiên '%s'", self._session)
            if changed:
                self._persist()

    def get_summary(self) -> LessonSummaryRecord | None:
        with self._lock:
            self._ensure_loaded()
            return self._summary

    def save_summary(self, record: LessonSummaryRecord) -> LessonSummaryRecord:
        with self._lock:
            self._ensure_loaded()
            next_version = (self._summary.version_number + 1) if self._summary else 1
            updated = record.model_copy(
                update={
                    "version_number": next_version,
                    "updated_at": datetime.now(timezone.utc).isoformat(),
                }
            )
            self._summary = updated
            self._versions.append(
                {
                    "version_number": next_version,
                    "updated_at": updated.updated_at,
                    "summary_data": updated.model_dump(),
                }
            )
            self._persist()
            return updated

    def list_notes(self, owner: str) -> list[StudentNoteOutput]:
        with self._lock:
            self._ensure_loaded()
            items = [n for n in self._notes.values() if n.owner == owner]
            return sorted(items, key=lambda x: (x.is_pinned, x.updated_at), reverse=True)

    def upsert_note(self, owner: str, session_id: str, req: StudentNoteRequest) -> StudentNoteOutput:
        with self._lock:
            self._ensure_loaded()
            note_id = req.note_id if req.note_id and req.note_id in self._notes else str(uuid.uuid4())
            existing = self._notes.get(note_id)
            if existing and existing.owner != owner:
                note_id = str(uuid.uuid4())
            note = StudentNoteOutput(
                note_id=note_id,
                owner=owner,
                session_id=session_id,
                title=req.title.strip(),
                content=req.content,
                source_type=req.source_type,
                is_pinned=req.is_pinned,
                updated_at=datetime.now(timezone.utc).isoformat(),
            )
            self._notes[note_id] = note
            self._persist()
            return note

    def delete_note(self, owner: str, note_id: str) -> bool:
        with self._lock:
            self._ensure_loaded()
            existing = self._notes.get(note_id)
            if not existing or existing.owner != owner:
                return False
            del self._notes[note_id]
            self._persist()
            return True
