"""Read searchable text from stored course files. Keep page/slide boundaries for citations."""
from io import BytesIO
from pathlib import PurePath
import posixpath
import re
from xml.etree import ElementTree
from zipfile import ZipFile
from pypdf import PdfReader
from sqlalchemy import text
from extensions import db

MAX_XML_BYTES = 32 * 1024 * 1024


def presentation_slides(archive):
    presentation = "ppt/presentation.xml"
    relationships = "ppt/_rels/presentation.xml.rels"
    entries = set(archive.namelist())
    slide_parts = {name for name in entries if re.fullmatch(r"ppt/slides/slide\d+\.xml", name)}
    if presentation not in entries or relationships not in entries:
        return sorted(slide_parts,key=lambda name: int(re.search(r"\d+",name)[0]))
    if sum(archive.getinfo(part).file_size for part in (presentation,relationships)) > MAX_XML_BYTES:
        raise ValueError("PowerPoint presentation index is too large")
    targets = {
        entry.get("Id"): posixpath.normpath(entry.get("Target","").lstrip("/") if entry.get("Target","").startswith("/")
                                           else posixpath.join("ppt",entry.get("Target","")))
        for entry in ElementTree.fromstring(archive.read(relationships))
        if entry.get("Type","").endswith("/slide") and entry.get("TargetMode")!="External"
    }
    ordered = []
    for element in ElementTree.fromstring(archive.read(presentation)).iter():
        if element.tag.rsplit("}",1)[-1] != "sldId":
            continue
        relationship = next((value for attr,value in element.attrib.items()
                             if attr.startswith("{") and attr.rsplit("}",1)[-1]=="id"),None)
        target = targets.get(relationship)
        if target not in slide_parts:
            raise ValueError("PowerPoint slide reference is invalid")
        ordered.append(target)
    return ordered


def passages(data, extension, *, presentation_order=False):
    if extension == "pdf":
        reader = PdfReader(BytesIO(data), strict=False)
        if not reader.is_encrypted:
            for number, page in enumerate(reader.pages, 1):
                yield number, page.extract_text() or ""
        return
    if extension == "txt":
        yield 1, data.decode("utf-8-sig", errors="replace")
        return
    with ZipFile(BytesIO(data)) as archive:
        if extension == "pptx":
            parts = presentation_slides(archive) if presentation_order else sorted(
                (name for name in archive.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", name)),
                key=lambda name: int(re.search(r"\d+", name)[0]))
        else:
            parts = ["word/document.xml" if extension == "docx" else "content.xml"]
        if sum(archive.getinfo(part).file_size for part in parts) > MAX_XML_BYTES:
            return
        for number, part in enumerate(parts, 1):
            root = ElementTree.fromstring(archive.read(part))
            paragraphs = []
            for paragraph in root.iter():
                if paragraph.tag.rsplit("}", 1)[-1] in ("p", "h"):
                    paragraphs.append("".join(paragraph.itertext()).strip())
            yield number, "\n".join(filter(None, paragraphs))


def index_course_files(class_id):
    # Backfill legacy uploads on first use; row locks serialize simultaneous first questions.
    eligible = """FROM lecture_files f LEFT JOIN sessions s ON s.session_id=f.session_id
        WHERE (f.class_id IS NULL OR f.class_id=:cid)
          AND ((f.session_id IS NULL AND f.class_id=:cid) OR (s.class_id=:cid AND s.status<>'CANCELLED'))
          AND f.visibility IN ('CLASS','PUBLIC') AND f.storage_type='BYTEA'
          AND f.file_category IN ('LECTURE','SLIDE','SUMMARY_EXPORT','TRANSCRIPT')
          AND lower(f.file_name) ~ '\\.(docx|pptx|pdf|txt|odt|odp)$'
          AND NOT EXISTS (SELECT 1 FROM lecture_chunks k WHERE k.file_id=f.file_id)"""
    ids = db.session.execute(text("SELECT f.file_id " + eligible + " ORDER BY f.file_id"), {"cid": class_id}).scalars().all()
    for file_id in ids:
        params = {"cid": class_id, "fid": file_id}
        row = db.session.execute(text("SELECT f.file_name,f.file_data,f.session_id " + eligible +
                                      " AND f.file_id=:fid FOR UPDATE OF f"), params).mappings().first()
        if not row or db.session.execute(text("SELECT 1 FROM lecture_chunks WHERE file_id=:fid LIMIT 1"),params).scalar():
            continue
        try:
            pages = list(passages(bytes(row["file_data"]), PurePath(row["file_name"]).suffix.lower()[1:]))
        except Exception:
            # An unreadable attachment remains downloadable; no answer can cite its contents.
            pages = []
        chunks = []
        for number, content in pages:
            content = content.replace("\x00","").strip()
            for start in range(0,len(content),4000):
                chunks.append((number, content[start:start+4000]))
        db.session.execute(text("""INSERT INTO lecture_chunks(class_id,session_id,file_id,page_number,chunk_index,chunk_text)
            VALUES (:cid,:sid,:fid,:page,:idx,:content)"""),
            [dict(params,sid=row["session_id"],page=page,idx=i,content=content)
             for i,(page,content) in enumerate(chunks or [(None,"")])])
