"""Notebook reads and personal notes with student membership and live source ACLs."""
import hashlib
import json
import re

from flask import abort, jsonify, request
from sqlalchemy import text

from auth_utils import STUDENT_ROLES, role_required
from extensions import db
from notebook_editions import clean_edition, visible_edition
from routes.lesson_materials import materials_bp, send_learning_file
from routes.specialized_keywords import LEARNING_JOB_PROGRESS, STUDENT_CLASSES, filters, scoped_keywords, serialize
from user_lookup import current_student_id

NOTEBOOK_FROM = """
    FROM learning_notebook_passages n
    JOIN student_classes c ON c.class_id=n.class_id
    LEFT JOIN sessions s ON s.session_id=n.session_id AND s.class_id=c.class_id AND s.status<>'CANCELLED'
    LEFT JOIN lecture_chunks lc ON lc.chunk_id=n.chunk_id
    LEFT JOIN transcripts t ON t.transcript_id=n.transcript_id
    LEFT JOIN lecture_files f ON f.file_id=COALESCE(lc.file_id,t.file_id)
    WHERE n.section IS NOT NULL AND (n.session_id IS NULL OR s.session_id IS NOT NULL)
      AND strpos(COALESCE(t.original_text,lc.chunk_text),n.quotation)>0
      AND n.file_id IS NOT DISTINCT FROM f.file_id
      AND (lc.chunk_id IS NULL OR f.file_id IS NOT NULL)
      AND (t.transcript_id IS NULL OR (t.session_id=n.session_id
           AND (f.file_id IS NOT NULL OR t.keyword_bound_file_id IS NULL)))
      AND (f.file_id IS NULL OR (
          f.visibility IN ('CLASS','PUBLIC') AND (f.class_id IS NULL OR f.class_id=c.class_id)
          AND (f.session_id=n.session_id OR (f.session_id IS NULL AND f.class_id=c.class_id))
      ))
"""


def notebook_scope(values):
    clauses = []
    for key, column in (("courseId", "c.course_id"), ("classId", "c.class_id"), ("sessionId", "n.session_id"),
                        ("note", "n.note_id")):
        if key in values:
            clauses.append(f"{column}=:{key}")
    if "q" in values:
        clauses.append("""(strpos(lower(CAST(n.section AS text)),lower(:q))>0
            OR strpos(lower(n.quotation),lower(:q))>0
            OR strpos(lower(COALESCE(s.session_title,c.class_name)),lower(:q))>0)""")
    return f"WITH student_classes AS ({STUDENT_CLASSES})", "".join(f" AND {c}" for c in clauses)


def notebook_processing(values):
    scope = []
    if "courseId" in values:
        scope.append("c.course_id=:courseId")
    if "classId" in values:
        scope.append("c.class_id=:classId")
    if "sessionId" in values:
        scope.append("s.session_id=:sessionId")
    extra = "".join(f" AND {clause}" for clause in scope)
    return dict(db.session.execute(text(f"""
        WITH student_classes AS ({STUDENT_CLASSES})
        SELECT {LEARNING_JOB_PROGRESS}
        FROM learning_content_jobs j
        LEFT JOIN lecture_files f ON j.kind='file' AND j.target_id=f.file_id AND keyword_document_candidate(f)
        LEFT JOIN sessions s ON s.status<>'CANCELLED'
            AND (j.kind='notebook_session' AND j.target_id=s.session_id OR s.session_id=f.session_id)
        JOIN student_classes c ON c.class_id=COALESCE(s.class_id,f.class_id,
            CASE WHEN j.kind='notebook_class' THEN j.target_id END)
        WHERE (j.kind IN ('notebook_session','notebook_class') OR (
            f.file_id IS NOT NULL AND (f.class_id IS NULL OR f.class_id=c.class_id)
            AND (f.session_id IS NULL OR s.session_id IS NOT NULL)
        )) {extra}
    """), values).mappings().one())


@materials_bp.get("/notebooks")
@role_required(*STUDENT_ROLES)
def student_notebooks():
    values = filters()
    query = request.args.get("q", "").strip()
    page = request.args.get("page", 1, type=int)
    if not 1 <= page <= 10000 or len(query)>120:
        abort(400)
    if query:
        values["q"] = query
    prefix, conditions = notebook_scope(values)
    total = db.session.execute(text(f"{prefix} SELECT count(*) {NOTEBOOK_FROM} {conditions}"), values).scalar_one()
    items = notebook_entries(values, conditions, prefix, limit=24, offset=(page-1)*24)
    return jsonify(items=items, total=total, page=page, pageSize=24, processing=notebook_processing(values))


def notebook_entries(values, conditions, prefix, limit, offset=0, *, include_terms=True):
    result = db.session.execute(text(f"""
        {prefix}
        SELECT n.note_id AS id,n.section,n.quotation AS quote,c.class_id AS "classId",c.class_code AS "classCode",
            c.class_name AS "className",c.course_id AS "courseId",c.course_name AS "courseName",
            s.session_id AS "sessionId",s.session_title AS "sessionTitle",
            n.source_type AS kind,n.file_id AS "fileId",lc.page_number AS page,
            COALESCE(f.original_file_name,f.file_name) AS "fileName",
            lower(trim(leading '.' from COALESCE(NULLIF(f.file_extension,''),substring(f.file_name FROM '[.]([^.]*)$')))) AS extension,
            t.start_seconds::float AS "startSeconds",t.chunk_index AS "chunkIndex",n.content_hash AS "contentHash",
            (SELECT j.available_at FROM learning_content_jobs j
             WHERE j.kind=n.kind AND j.target_id=n.target_id AND j.status='complete') AS "generatedAt"
        {NOTEBOOK_FROM} {conditions}
        ORDER BY COALESCE(s.started_at,s.created_at) DESC NULLS LAST,c.class_id,n.session_id,
            (n.source_type='transcript'),f.uploaded_at NULLS LAST,n.file_id NULLS LAST,lc.page_number,
            lc.chunk_index,t.start_seconds NULLS LAST,t.chunk_index,n.part,n.note_id
        LIMIT :limit OFFSET :offset
    """), dict(values, limit=limit, offset=offset)).mappings().all()
    items = [dict(row, terms=[]) for row in result]
    if not include_terms:
        return items
    # Match only existing, still-accessible vocabulary entries from the same academic scope.
    for class_id in {row["classId"] for row in items}:
        params = {"uid": values["uid"], "classId": str(class_id)}
        terms = db.session.execute(text(scoped_keywords(params) + """
            SELECT id,en,vi,"sessionId" FROM visible ORDER BY length(en) DESC LIMIT 500
        """), params).mappings().all()
        for item in (row for row in items if row["classId"] == class_id):
            visible_text = json.dumps(item["section"], ensure_ascii=False).casefold()
            item["terms"] = [dict(id=term["id"], en=term["en"], vi=term["vi"]) for term in terms
                if (term["sessionId"] is None or term["sessionId"] == item["sessionId"])
                and any(re.search(r"(?<!\w)" + re.escape(label.casefold()) + r"(?!\w)", visible_text)
                        for label in (term["en"],term["vi"]) if label)][:12]
    return items


@materials_bp.get("/notebooks/sources/<uuid:note_id>/file")
@role_required(*STUDENT_ROLES)
def notebook_source_file(note_id):
    values = {"uid": current_student_id(), "note": str(note_id)}
    prefix, conditions = notebook_scope(values)
    row = db.session.execute(text(f"""
        {prefix} SELECT f.file_data,f.file_url,f.file_name,f.original_file_name,f.mime_type
        {NOTEBOOK_FROM} {conditions} AND f.file_id IS NOT NULL
    """), values).mappings().first()
    return send_learning_file(row)


@materials_bp.get("/notebooks/personal")
@role_required(*STUDENT_ROLES)
def personal_vocabulary_notes():
    values = {"uid": current_student_id()}
    rows = db.session.execute(text(scoped_keywords(values) + """
        SELECT v.*,p.points,p.personal
        FROM student_vocabulary_notes p JOIN visible v ON v.id=p.keyword_id AND v."classId"=p.class_id
        WHERE p.student_id=:uid ORDER BY p.updated_at DESC
    """), values).mappings()
    items = []
    for row in rows:
        term = serialize(row)
        points, personal = term.pop("points"), term.pop("personal")
        term.pop("sources")
        items.append(dict(term=term,points=points,personal=personal))
    return jsonify(items=items)


@materials_bp.put("/notebooks/personal/<uuid:keyword_id>")
@role_required(*STUDENT_ROLES)
def write_personal_vocabulary_note(keyword_id):
    values = dict(filters(), keyword=str(keyword_id))
    if "classId" not in values:
        abort(400)
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        abort(400)
    points = data.get("points")
    personal = data.get("personal")
    if (not isinstance(personal, str) or len(personal)>10000 or "\x00" in personal
            or not isinstance(points,list) or len(points)>60 or not all(
                isinstance(point,dict) and isinstance(point.get("id"),str) and 1<=len(point["id"])<=80
                and "\x00" not in point["id"] and isinstance(point.get("text"),str)
                and 1<=len(point["text"].strip())<=2000 and "\x00" not in point["text"] for point in points)):
        abort(400)
    if len({point["id"] for point in points})!=len(points):
        abort(400)
    conflict = "DO NOTHING" if request.args.get("import") == "1" else """DO UPDATE SET
        points=EXCLUDED.points,personal=EXCLUDED.personal,updated_at=clock_timestamp()"""
    result = db.session.execute(text(scoped_keywords(values) + f"""
        INSERT INTO student_vocabulary_notes(student_id,class_id,keyword_id,points,personal)
        SELECT :uid,v."classId",v.id,CAST(:points AS jsonb),:personal FROM visible v
        ON CONFLICT(student_id,class_id,keyword_id) {conflict}
        RETURNING keyword_id
    """),dict(values, points=json.dumps([{"id":p["id"],"text":p["text"].strip()} for p in points]),
         personal=personal.strip())).scalar()
    if result is None and request.args.get("import")!="1":
        abort(404)
    db.session.commit()
    return jsonify(saved=result is not None)


@materials_bp.delete("/notebooks/personal/<uuid:keyword_id>")
@role_required(*STUDENT_ROLES)
def delete_personal_vocabulary_note(keyword_id):
    values = dict(filters(), keyword=str(keyword_id))
    if "classId" not in values:
        abort(400)
    db.session.execute(text("""DELETE FROM student_vocabulary_notes
        WHERE student_id=:uid AND keyword_id=:keyword AND class_id=:classId"""),values)
    db.session.commit()
    return "",204



def workspace_scope(class_id):
    values = filters()
    values["classId"] = str(class_id)
    values.setdefault("sessionId", None)
    scope = db.session.execute(text(f"""
        WITH student_classes AS ({STUDENT_CLASSES})
        SELECT c.class_id AS "classId",c.class_code AS "classCode",c.class_name AS "className",
               c.course_id AS "courseId",c.course_name AS "courseName",
               s.session_id AS "sessionId",s.session_title AS "sessionTitle"
        FROM student_classes c LEFT JOIN sessions s ON s.class_id=c.class_id
            AND s.session_id=:sessionId AND s.status<>'CANCELLED'
        WHERE c.class_id=:classId AND (CAST(:sessionId AS uuid) IS NULL OR s.session_id IS NOT NULL)
    """), values).mappings().first()
    if scope is None:
        abort(404)
    return values, dict(scope)


def workspace_sources(values, include_items=False):
    prefix, conditions = notebook_scope({key:value for key,value in values.items() if key!="sessionId"})
    conditions += " AND n.session_id IS NOT DISTINCT FROM CAST(:sessionId AS uuid)"
    if include_items:
        return notebook_entries(values, conditions, prefix, limit=None, include_terms=False)
    return {str(row[0]) for row in db.session.execute(text(
        f"{prefix} SELECT n.note_id {NOTEBOOK_FROM} {conditions}"), values)}


@materials_bp.route("/notebooks/workspace/<uuid:class_id>", methods=["GET","PUT"])
@role_required(*STUDENT_ROLES)
def lecture_notebook_workspace(class_id):
    values, scope = workspace_scope(class_id)
    row_filter = """student_id=:uid AND class_id=:classId
        AND scope_id=COALESCE(CAST(:sessionId AS uuid),CAST(:classId AS uuid))"""
    if request.method=="GET":
        original = workspace_sources(values, include_items=True)
        processing = notebook_processing({key:value for key,value in values.items() if value is not None})
        record = db.session.execute(text(f"""
            SELECT revision,saved,draft,updated_at AS "updatedAt" FROM student_lecture_notebooks WHERE {row_filter}
        """),values).mappings().first()
        sources = {str(item["id"]) for item in original}
        for item in original:
            item["fingerprint"] = hashlib.sha256(json.dumps(
                [item.pop("contentHash"),item["section"],item["quote"]],sort_keys=True
            ).encode()).hexdigest()
        terms = [dict(row) for row in db.session.execute(text(
            scoped_keywords(dict(uid=values["uid"],classId=values["classId"])) + """
                SELECT id,en,vi FROM visible WHERE length(en)>1
                  AND ("sessionId" IS NULL OR "sessionId"=CAST(:sessionId AS uuid))
                ORDER BY ("sessionId" IS NOT NULL) DESC,length(en) DESC,id
            """),values).mappings()]
        edition = dict(record) if record else dict(revision=0, saved=None,draft=None,updatedAt=None)
        for field in ("saved","draft"):
            edition[field] = visible_edition(edition[field],sources)
        return jsonify(scope=scope, original=original, terms=terms, limited=False,
                       processing=processing, **edition)

    if request.content_length is not None and request.content_length>2000000:
        abort(413)
    data = request.get_json(silent=True)
    if not isinstance(data,dict):
        abort(400)
    operation, revision = data.get("operation"), data.get("revision")
    if operation not in ("save","draft","cancel","restore") or type(revision) is not int or not 0<=revision<2147483647:
        abort(400)
    new_edition = None
    if operation in ("save","draft"):
        try:
            new_edition = clean_edition(data.get("edition"),workspace_sources(values))
        except (ValueError, TypeError, RecursionError):
            abort(400)
    params = dict(values,revision=revision,edition=json.dumps(new_edition,ensure_ascii=False) if new_edition is not None else None)
    if revision == 0:
        next_revision = db.session.execute(text("""
            INSERT INTO student_lecture_notebooks(student_id,class_id,session_id,saved,draft)
            VALUES(:uid,:classId,:sessionId,CAST(:saved AS jsonb),CAST(:draft AS jsonb))
            ON CONFLICT DO NOTHING RETURNING revision
        """),dict(params,saved=params["edition"] if operation=="save" else None,
                  draft=params["edition"] if operation=="draft" else None)).scalar()
    else:
        assignment = {
            "save": "saved=CAST(:edition AS jsonb),draft=NULL",
            "draft": "draft=CAST(:edition AS jsonb)",
            "cancel": "draft=NULL",
            "restore": "saved=NULL,draft=NULL",
        }[operation]
        next_revision = db.session.execute(text(f"""
            UPDATE student_lecture_notebooks SET {assignment},revision=revision+1,updated_at=clock_timestamp()
            WHERE {row_filter} AND revision=:revision RETURNING revision
        """),params).scalar()
    if next_revision is None:
        return jsonify(error="notebook_revision_conflict"),409
    db.session.commit()
    return jsonify(revision=next_revision)
