"""Extract source passages from one stored upload without holding locks during parsing."""
from itertools import islice
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile

from pypdf.errors import PdfReadError
from sqlalchemy import text

from extensions import db
from lecture_file_text import passages
from learning_content_queue import finish, lock_current
from schema_features import has_table
from specialized_keyword_worker import schedule_indexed_scope

MAX_DOCUMENT_BYTES = 20 * 1024 * 1024
MAX_PAGES = 600
MAX_CHARACTERS = 1_500_000
LECTURE_EXTENSIONS = frozenset({"ppt", "pptx", "doc", "docx", "pdf"})
UNREADABLE_DOCUMENT = (PdfReadError, ParseError, BadZipFile, KeyError, ValueError, OSError, subprocess.SubprocessError)


class DocumentIndexError(Exception):
    pass


def read_document(data, extension, *, conversion_timeout=90):
    if extension in {"ppt", "doc"}:
        converter = os.getenv("KEYWORD_LIBREOFFICE") or shutil.which("soffice")
        if not converter:
            raise DocumentIndexError("legacy_office_converter_missing")
        target = {"ppt": "pptx", "doc": "docx"}[extension]
        with TemporaryDirectory(prefix="keyword-convert-") as temp:
            directory = Path(temp)
            source = directory / f"input.{extension}"
            source.write_bytes(data)
            subprocess.run([converter, "-env:UserInstallation=" + (directory / "profile").as_uri(),
                            "--headless", "--convert-to", target, "--outdir", temp, str(source)],
                           check=True, timeout=conversion_timeout, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            output = directory / f"input.{target}"
            if not output.is_file() or output.stat().st_size > MAX_DOCUMENT_BYTES:
                raise DocumentIndexError("unreadable_document")
            return read_document(output.read_bytes(), target)

    chunks = []
    remaining = MAX_CHARACTERS
    for number, content in islice(passages(data, extension, presentation_order=True), MAX_PAGES + 1):
        content = content.replace("\x00", "").strip()
        remaining -= len(content)
        if number > MAX_PAGES or remaining < 0:
            raise DocumentIndexError("document_too_large")
        chunks.extend((number, content[offset:offset + 4000]) for offset in range(0, len(content), 4000))
    return chunks


FILE_QUERY = """
    SELECT f.file_name,COALESCE(f.class_id,s.class_id) AS cid,f.session_id AS sid,
        octet_length(f.file_data) AS size, f.file_data
    FROM lecture_files f LEFT JOIN sessions s ON s.session_id=f.session_id
    JOIN classes c ON c.class_id=COALESCE(f.class_id,s.class_id) AND c.status='ACTIVE'
    WHERE f.file_id=:target_id AND keyword_document_candidate(f)
        AND (f.session_id IS NULL OR (s.class_id=c.class_id AND s.status<>'CANCELLED'))
"""


def index_document(job, on_indexed=None):
    row = db.session.execute(text(FILE_QUERY), job).mappings().first()
    existing = db.session.execute(text("""
        SELECT EXISTS (SELECT 1 FROM lecture_chunks WHERE file_id=:target_id
          AND slide_id IS NULL AND transcript_id IS NULL AND chunk_text<>'')
    """), job).scalar()
    db.session.commit()
    if row is None:
        finish(job)
        return
    chunks = []
    if not existing:
        if row["size"] > MAX_DOCUMENT_BYTES:
            finish(job, "document_too_large", retry=False)
            return
        try:
            chunks = read_document(bytes(row["file_data"]), Path(row["file_name"]).suffix.lower()[1:])
        except DocumentIndexError as error:
            finish(job, str(error), retry=False)
            return
        except UNREADABLE_DOCUMENT:
            finish(job, "unreadable_document", retry=False)
            return

    # Same file lock as the existing on-demand indexer. Use file then job lock order,
    # matching the upload trigger, to avoid deadlocks with concurrent file writes.
    current = db.session.execute(text(FILE_QUERY.replace(", f.file_data", "") + " FOR UPDATE OF f"), job).first()
    if not current or not lock_current(job):
        db.session.rollback()
        return
    if chunks:
        _store_document_chunks(job, row["cid"], row["sid"], chunks)
    if on_indexed and (chunks or existing):
        on_indexed(row["cid"], row["sid"])
    finish(job, "no_searchable_text" if not chunks and not existing else None, retry=False)


def index_uploaded_document(file_id, data, extension):
    """Index validated uploads in the upload transaction, before returning success."""
    if not file_id or extension not in LECTURE_EXTENSIONS or not has_table("learning_content_jobs"):
        return
    job = {"target_id": file_id}
    row = db.session.execute(text(FILE_QUERY.replace(", f.file_data", "")), job).mappings().first()
    if row is None:
        return
    try:
        chunks = read_document(data, extension, conversion_timeout=8)
    except (DocumentIndexError, *UNREADABLE_DOCUMENT):
        # Keep the existing queue fallback for slow or unreadable documents.
        return
    if not chunks:
        return
    _store_document_chunks(job, row["cid"], row["sid"], chunks)
    db.session.execute(text("""
        UPDATE learning_content_jobs SET status='complete',error_code=NULL
        WHERE kind='file' AND target_id=:target_id AND status='pending'
    """), job)
    schedule_indexed_scope(row["cid"], row["sid"])


def _store_document_chunks(job, class_id, session_id, chunks):
    db.session.execute(text("""
        DELETE FROM lecture_chunks WHERE file_id=:target_id AND slide_id IS NULL
          AND transcript_id IS NULL AND chunk_text=''
    """), job)
    db.session.execute(text("""
        INSERT INTO lecture_chunks(class_id,session_id,file_id,page_number,chunk_index,chunk_text)
        SELECT :cid,:sid,:target_id,p.page,p.idx,p.content
        FROM jsonb_to_recordset(CAST(:parts AS jsonb)) AS p(page int, idx int, content text)
        WHERE NOT EXISTS (SELECT 1 FROM lecture_chunks
            WHERE file_id=:target_id AND slide_id IS NULL AND transcript_id IS NULL)
    """), dict(job, cid=class_id, sid=session_id, parts=_chunk_json(chunks)))


def _chunk_json(chunks):
    import json
    return json.dumps([dict(page=page, idx=index, content=content)
                       for index, (page, content) in enumerate(chunks)], ensure_ascii=False)
