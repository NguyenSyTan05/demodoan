"""Student vocabulary scoped to active membership and current source visibility."""
from uuid import UUID

from flask import abort, jsonify, request
from sqlalchemy import text

from auth_utils import STUDENT_ROLES, role_required
from extensions import db
from gemini_keyword_explanations import schedule_detail, signature
from routes.lesson_materials import materials_bp, send_learning_file
from user_lookup import current_student_id


STUDENT_CLASSES = """
    SELECT c.class_id, c.class_code, c.class_name, c.course_id, co.course_name
    FROM classes c LEFT JOIN courses co ON co.course_id=c.course_id
    WHERE c.status='ACTIVE' AND EXISTS (
        SELECT 1 FROM class_members m WHERE m.class_id=c.class_id
        AND m.student_id=:uid AND m.status='ACTIVE'
    )
"""

ACCESSIBLE = """
    SELECT k.keyword_id AS id, k.term_en AS en, k.term_vi AS vi,
           k.definition_en AS "definitionEn", k.explanation_vi AS "definitionVi",
           k.example_text AS example, k.source_type AS source,
           c.class_id AS "classId", c.class_code AS "classCode", c.class_name AS "className",
           c.course_id AS "courseId", c.course_name AS "courseName",
           s.session_id AS "sessionId", s.session_title AS "sessionTitle",
           k.evidence_count
    FROM student_classes c
    JOIN domain_keywords k ON k.class_id=c.class_id
        OR (k.class_id IS NULL AND k.course_id=c.course_id)
        OR (k.class_id IS NULL AND k.summary_id IS NOT NULL)
    LEFT JOIN lesson_summaries ls ON ls.summary_id=k.summary_id
    LEFT JOIN sessions s ON s.class_id=c.class_id AND s.status<>'CANCELLED'
        AND s.session_id=COALESCE(k.session_id, ls.session_id)
    WHERE ((k.session_id IS NULL AND k.summary_id IS NULL) OR s.session_id IS NOT NULL)
"""

SOURCE_QUERY = """
    SELECT p.source_id AS id, p.quotation AS quote,
           CASE WHEN t.transcript_id IS NULL THEN 'document' ELSE 'transcript' END AS kind,
           lc.chunk_id AS "chunkId", t.transcript_id AS "transcriptId", t.chunk_index AS "chunkIndex",
           t.start_seconds::float AS "startSeconds", t.end_seconds::float AS "endSeconds",
           f.file_id AS "fileId", COALESCE(f.original_file_name,f.file_name) AS "fileName",
           lower(COALESCE(NULLIF(f.file_extension,''),substring(f.file_name FROM '[.]([^.]*)$'))) AS extension,
           lc.page_number AS page
    FROM domain_keyword_sources p
    LEFT JOIN lecture_chunks lc ON lc.chunk_id=p.chunk_id
    LEFT JOIN transcripts t ON t.transcript_id=p.transcript_id
    LEFT JOIN lecture_files f ON f.file_id=COALESCE(lc.file_id,t.file_id)
    WHERE p.keyword_id=a.id
      AND strpos(COALESCE(t.original_text,lc.chunk_text),p.quotation)>0
      AND p.file_id IS NOT DISTINCT FROM f.file_id
      AND (t.transcript_id IS NULL OR (t.session_id=a."sessionId"
           AND (t.file_id IS NOT NULL OR t.keyword_bound_file_id IS NULL)))
      AND (lc.chunk_id IS NULL OR f.file_id IS NOT NULL)
      AND (f.file_id IS NULL OR (
          f.visibility IN ('CLASS','PUBLIC')
          AND (f.class_id IS NULL OR f.class_id=a."classId")
          AND (f.session_id=a."sessionId" OR (f.session_id IS NULL AND f.class_id=a."classId"))
      ))
    ORDER BY kind, "fileName", page, "chunkIndex", p.source_id
"""


def filters():
    values = {"uid": current_student_id()}
    for key in ("courseId", "classId", "sessionId"):
        if value := request.args.get(key):
            try:
                values[key] = str(UUID(value))
            except ValueError:
                abort(400)
    return values


def scoped_keywords(values):
    clauses = [f'a."{field}" = :{field}' for field in ("courseId", "classId", "sessionId") if field in values]
    if "keyword" in values:
        clauses.append("a.id=:keyword")
    if "q" in values:
        clauses.append("(strpos(lower(a.en),lower(:q))>0 OR strpos(lower(a.vi),lower(:q))>0)")
    sql = f"""
        WITH student_classes AS ({STUDENT_CLASSES}), a AS ({ACCESSIBLE}),
        visible AS (
            SELECT a.*, COALESCE(proof.sources,'[]'::jsonb) AS sources
            FROM a
            LEFT JOIN LATERAL (
                SELECT jsonb_agg(to_jsonb(src)) AS sources, count(*) AS n FROM ({SOURCE_QUERY}) src
            ) proof ON a.evidence_count>0
            WHERE (a.evidence_count=0 OR proof.n=a.evidence_count)
            {" AND " + " AND ".join(clauses) if clauses else ""}
        )
    """
    return sql


LEARNING_JOB_PROGRESS = """
    count(*) AS total,
    count(*) FILTER (WHERE j.status='complete' OR j.error_code='no_searchable_text') AS completed,
    COALESCE(bool_or(j.status IN ('pending','running')),false) AS processing,
    COALESCE(bool_or(j.status='failed' AND j.error_code IS DISTINCT FROM 'no_searchable_text'),false) AS failed,
    COALESCE(bool_or(j.status='pending' AND j.error_code IN
        ('gemini_rate_limit','gemini_daily_quota','gemini_minute_quota')),false) AS "waitingForQuota",
    COALESCE(bool_or(j.status='pending' AND j.error_code='gemini_waiting_approval'),false) AS "waitingForApproval",
    COALESCE(bool_or(j.status='pending' AND j.error_code NOT IN
        ('gemini_rate_limit','gemini_daily_quota','gemini_minute_quota','gemini_waiting_approval','gemini_in_flight')),
        false) AS retrying
"""

def processing_status(values):
    scope = [f'c.{column}=:{field}' for field, column in
             (("courseId", "course_id"), ("classId", "class_id")) if field in values]
    if "sessionId" in values:
        scope.append("s.session_id=:sessionId")
    extra = " AND " + " AND ".join(scope) if scope else ""
    result = db.session.execute(text(f"""
        WITH student_classes AS ({STUDENT_CLASSES}),
        visible_jobs AS (
            SELECT j.status,j.error_code
            FROM learning_content_jobs j
            LEFT JOIN lecture_files f ON j.kind='file' AND f.file_id=j.target_id
            LEFT JOIN sessions s ON s.status<>'CANCELLED' AND (
                j.kind='session' AND s.session_id=j.target_id OR s.session_id=f.session_id)
            JOIN student_classes c ON c.class_id=COALESCE(s.class_id,f.class_id,
                CASE WHEN j.kind='class' THEN j.target_id END)
            WHERE ((j.kind='file' AND keyword_document_candidate(f)
                    AND (f.class_id IS NULL OR f.class_id=c.class_id)
                    AND (f.session_id IS NULL OR s.session_id IS NOT NULL))
                OR j.kind IN ('class','session') AND (
                    EXISTS (SELECT 1 FROM lecture_files d
                        WHERE keyword_document_candidate(d)
                        AND (d.class_id IS NULL OR d.class_id=c.class_id)
                        AND (d.session_id=s.session_id OR (s.session_id IS NULL AND d.session_id IS NULL)))
                    OR EXISTS (SELECT 1 FROM transcripts t LEFT JOIN lecture_files tf ON tf.file_id=t.file_id
                        WHERE t.session_id=s.session_id AND t.source_type='STT'
                        AND (t.file_id IS NULL AND t.keyword_bound_file_id IS NULL OR (
                            tf.visibility IN ('CLASS','PUBLIC') AND (tf.class_id IS NULL OR tf.class_id=c.class_id)
                            AND (tf.session_id=s.session_id OR (tf.session_id IS NULL AND tf.class_id=c.class_id))
                        )))
                ))
                {extra}
        )
        SELECT {LEARNING_JOB_PROGRESS}
        FROM visible_jobs j
    """), values).mappings().one()
    return dict(result)


@materials_bp.get("/keywords")
@role_required(*STUDENT_ROLES)
def student_keywords():
    values = filters()
    try:
        page = int(request.args.get("page", "1"))
        page_size = int(request.args.get("pageSize", "25"))
    except ValueError:
        abort(400)
    query = request.args.get("q", "").strip()
    if not 1 <= page <= 100000 or not 1 <= page_size <= 100 or len(query) > 120:
        abort(400)
    if query:
        values["q"] = query
    sql = scoped_keywords(values)
    total = db.session.execute(text(sql + "SELECT count(*) FROM visible"), values).scalar_one()
    rows = db.session.execute(text(sql + """
        SELECT * FROM visible ORDER BY lower(en), "classCode", "sessionId", id
        LIMIT :size OFFSET :offset
    """), dict(values, size=page_size, offset=(page - 1) * page_size)).mappings()
    classes = db.session.execute(text(f"""
        SELECT class_id AS "classId",class_code AS "classCode",class_name AS "className",
            course_id AS "courseId",course_name AS "courseName"
        FROM ({STUDENT_CLASSES}) c ORDER BY class_name,class_id
    """), values).mappings()
    return jsonify(items=[serialize(row) for row in rows], total=total, page=page,
                   pageSize=page_size, classes=[dict(row) for row in classes],
                   processing=processing_status(values))


@materials_bp.get("/keywords/<uuid:keyword_id>", strict_slashes=False)
@role_required(*STUDENT_ROLES)
def student_keyword_detail(keyword_id):
    values = dict(filters(), keyword=str(keyword_id))
    row = db.session.execute(text(scoped_keywords(values) + """
        SELECT * FROM visible ORDER BY "classCode", "classId" LIMIT 1
    """), values).mappings().first()
    if row is None:
        abort(404)
    item = serialize(row)
    enriched = db.session.execute(text("""
        SELECT e.explanation,e.provider_model FROM keyword_openai_explanations e JOIN domain_keywords k USING(keyword_id)
        WHERE e.keyword_id=:keyword AND e.term_en=k.term_en AND e.term_vi IS NOT DISTINCT FROM k.term_vi
    """), values).mappings().first()
    payload = enriched["explanation"] if enriched else None
    item["openAIExplanation"] = payload if enriched and enriched["provider_model"]!="gemini" else None
    if enriched and enriched["provider_model"]=="gemini" and payload.get("fingerprint")==signature(item):
        item["explanation"] = {key:value for key,value in payload.items() if key not in {"fingerprint","related"}}
        labels = [label.lower() for label in payload.get("related",[])]
    else:
        labels = []
        item["explanationStatus"] = schedule_detail(item)
    if item["sources"]:
        related_scope = dict(uid=values["uid"],classId=row["classId"])
        evidence = " ".join([item["definitionEn"] or "",*(source["quote"] for source in item["sources"])])
        item["relatedTerms"] = [dict(term) for term in db.session.execute(text(scoped_keywords(related_scope) + """
            SELECT id,en,vi FROM visible WHERE id<>:current
              AND ("sessionId" IS NULL OR "sessionId"=CAST(:sessionId AS uuid))
              AND (lower(en)=ANY(:labels) OR strpos(
                  ' '||regexp_replace(lower(:evidence),'[^[:alnum:]]+',' ','g')||' ',
                  ' '||regexp_replace(lower(en),'[^[:alnum:]]+',' ','g')||' ')>0)
            ORDER BY (lower(en)=ANY(:labels)) DESC, "sessionId" NULLS LAST,length(en) DESC,en LIMIT 8
        """),dict(related_scope,current=keyword_id,sessionId=row["sessionId"],labels=labels,evidence=evidence)).mappings()]
    return jsonify(item=item)


def serialize(row):
    item = dict(row)
    item["legacy"] = item.pop("evidence_count") == 0
    return item


@materials_bp.get("/keywords/<uuid:keyword_id>/sources/<uuid:source_id>/file")
@role_required(*STUDENT_ROLES)
def student_keyword_source_file(keyword_id, source_id):
    values = dict(filters(), keyword=str(keyword_id), source=str(source_id))
    file = db.session.execute(text(scoped_keywords(values) + '''
        SELECT f.file_data,f.file_url,f.file_name,f.original_file_name,f.mime_type
        FROM visible v
        CROSS JOIN LATERAL jsonb_array_elements(v.sources) src
        JOIN lecture_files f ON f.file_id=CAST(src->>'fileId' AS uuid)
        WHERE src->>'id'=:source
        LIMIT 1
    '''), values).mappings().first()
    return send_learning_file(file)
