"""Extract and publish vocabulary from bounded batches of real source passages."""
from datetime import datetime, timedelta, timezone

from sqlalchemy import text

from extensions import db
from gemini_learning import GEMINI_BATCH_SIZE, provider_pending, select_inference
from gemini_learning_quota import GeminiDeferred
from keyword_language_models import ModelUnavailable
from learning_content_queue import finish, lock_current, yield_job
from live_learning_transcripts import TRANSCRIPT_SETTLE_SECONDS

BATCH_SIZE = 1
SCOPE = """
    SELECT c.class_id,c.course_id,c.class_name,co.course_name,s.session_id,s.session_title,s.status
    FROM classes c LEFT JOIN courses co ON co.course_id=c.course_id
    LEFT JOIN sessions s ON :kind='session' AND s.session_id=:target_id AND s.class_id=c.class_id
    WHERE c.status='ACTIVE' AND (
        (:kind='class' AND c.class_id=:target_id)
        OR s.status<>'CANCELLED'
    )
"""

UNPROCESSED = """
    WITH sources AS (
        SELECT 'document' AS source_type,lc.chunk_id AS source_id,f.file_id,lc.chunk_text AS content,f.uploaded_at,lc.chunk_index AS position
        FROM lecture_files f JOIN lecture_chunks lc USING(file_id)
        WHERE keyword_document_candidate(f)
          AND (f.session_id IS NULL AND f.class_id=:cid AND CAST(:sid AS uuid) IS NULL
               OR f.session_id=:sid AND (f.class_id IS NULL OR f.class_id=:cid))
          AND lc.slide_id IS NULL AND lc.transcript_id IS NULL AND length(lc.chunk_text)>=8
        UNION ALL
        SELECT 'transcript',t.transcript_id,t.file_id,t.original_text,NULL::timestamptz,t.chunk_index
        FROM transcripts t LEFT JOIN lecture_files f ON f.file_id=t.file_id
        WHERE t.session_id=:sid AND t.source_type='STT' AND (
            :session_status='ENDED' OR (:allow_live AND :session_status='LIVE'
                AND t.lecturer_id=(SELECT lecturer_id FROM classes WHERE class_id=:cid)
                AND t.created_at<=statement_timestamp()-make_interval(secs=>:settle)))
          AND length(t.original_text)>=8 AND ((t.file_id IS NULL AND t.keyword_bound_file_id IS NULL) OR (
              f.visibility IN ('CLASS','PUBLIC')
              AND (f.class_id IS NULL OR f.class_id=:cid)
              AND (f.session_id=:sid OR (f.session_id IS NULL AND f.class_id=:cid))))
    ), parts AS (
        SELECT source_type,source_id,file_id,uploaded_at,position,p.part,substr(content,p.part,1150) AS passage
        FROM sources CROSS JOIN LATERAL generate_series(1,length(content),1000) p(part)
    )
    SELECT p.*,md5(p.passage) AS content_hash
    FROM parts p LEFT JOIN keyword_processed_passages done
       ON done.kind=:kind AND done.target_id=:target_id AND done.source_type=p.source_type
           AND done.source_id=p.source_id AND done.part=p.part AND done.content_hash=md5(p.passage)
    WHERE done.source_id IS NULL
    ORDER BY p.part,p.source_type,p.source_id LIMIT :limit
"""

VOCABULARY_UNPROCESSED = UNPROCESSED.replace(
    "ORDER BY p.part,p.source_type,p.source_id",
    "ORDER BY p.uploaded_at DESC NULLS LAST,p.position,p.part,p.source_id",
)

DOCUMENT_CONTEXT = """
    SELECT left(lc.chunk_text,500)
    FROM lecture_files f JOIN lecture_chunks lc USING(file_id)
    WHERE keyword_document_candidate(f) AND lc.chunk_text<>''
      AND (f.session_id IS NULL AND f.class_id=:cid OR f.session_id=:sid
           AND (f.class_id IS NULL OR f.class_id=:cid))
    ORDER BY (f.session_id IS NOT NULL) DESC, f.uploaded_at DESC,lc.chunk_index LIMIT 3
"""


def schedule_indexed_scope(cid, sid):
    db.session.execute(text("SELECT queue_learning_content(:kind,:target,interval '2 seconds')"),
                       dict(kind="session" if sid else "class", target=sid or cid))


def process_vocabulary(job, models, gemini=None):
    scope = db.session.execute(text(SCOPE), job).mappings().first()
    if scope is None:
        finish(job)
        return
    batch_size = GEMINI_BATCH_SIZE if gemini else BATCH_SIZE
    params = dict(job, cid=scope["class_id"], sid=scope["session_id"],
                  session_status=scope["status"], allow_live=gemini is not None,
                  settle=TRANSCRIPT_SETTLE_SECONDS, limit=batch_size + 1)
    query, approvals = provider_pending(gemini,VOCABULARY_UNPROCESSED,scope)
    pending = db.session.execute(text(query), dict(params,**approvals)).mappings().all()
    context = []
    if not gemini or gemini.config.fallback:
        context = db.session.execute(text(DOCUMENT_CONTEXT), params).scalars().all()
    if (not gemini or gemini.config.fallback) and scope["status"] == "ENDED":
        context.extend(db.session.execute(text("""
            SELECT left(original_text,500) FROM transcripts
            WHERE session_id=:sid AND source_type='STT' AND file_id IS NULL
                AND keyword_bound_file_id IS NULL AND length(original_text)>=8
            ORDER BY chunk_index DESC LIMIT 2
        """), params).scalars())
    db.session.commit()
    if not pending:
        if gemini and db.session.execute(text(VOCABULARY_UNPROCESSED),dict(params,limit=1)).first():
            raise GeminiDeferred(datetime.now(timezone.utc)+timedelta(minutes=15),"gemini_waiting_approval")
        finish(job)
        return

    topic = " / ".join(dict.fromkeys(filter(None, (scope["course_name"], scope["class_name"], scope["session_title"]))))
    batch = [row for row in pending[:batch_size] if len(row["passage"].strip()) >= 8]

    def local():
        config = models.check_qwen()
        return [((row["source_id"],row["part"]),models.extract(config,topic,row["passage"]))
                for row,similarities in models.rank(topic,batch,context)
                if max(similarities,default=0.0)>=0.12] if batch else []

    try:
        results = dict(select_inference(gemini,lambda: gemini.vocabulary(scope,batch,topic),local))
    except ModelUnavailable as error:
        finish(job, error.code)
        return

    if not lock_current(job):
        db.session.rollback()
        return
    for row in pending[:batch_size]:
        for term in results.get((row["source_id"], row["part"]), []):
            publish_term(scope, row, term)
        db.session.execute(text("""
            INSERT INTO keyword_processed_passages(kind,target_id,source_type,source_id,part,content_hash)
            VALUES (:kind,:target_id,:source_type,:source_id,:part,:content_hash)
            ON CONFLICT (kind,target_id,source_type,source_id,part) DO UPDATE
                SET content_hash=EXCLUDED.content_hash
        """), dict(job, **row))
    if len(pending) > batch_size:
        yield_job(job)
    else:
        finish(job)


def publish_term(scope, row, term):
    values = dict(term, cid=scope["class_id"], course=scope["course_id"], sid=scope["session_id"],
                  chunk=row["source_id"] if row["source_type"] == "document" else None,
                  transcript=row["source_id"] if row["source_type"] == "transcript" else None,
                  file=row["file_id"])
    conflict = ("(session_id,term_key) WHERE session_id IS NOT NULL AND term_key IS NOT NULL"
                if scope["session_id"] else "(class_id,term_key) WHERE session_id IS NULL AND term_key IS NOT NULL")
    kid = db.session.execute(text(f"""
        INSERT INTO domain_keywords(course_id,class_id,session_id,term_en,term_vi,term_key,
                                    definition_en,explanation_vi,example_text,evidence_count)
        VALUES (:course,:cid,:sid,:en,:vi,:key,:definition,:explanation,:example,1)
        ON CONFLICT {conflict} DO UPDATE SET term_vi=EXCLUDED.term_vi,
            definition_en=EXCLUDED.definition_en,explanation_vi=EXCLUDED.explanation_vi,
            example_text=EXCLUDED.example_text,evidence_count=1
        RETURNING keyword_id
    """), values).scalar_one()
    # The explanation is generated from the same passage as its citation. Replacing both
    # atomically ensures a revoked document cannot influence an otherwise visible term.
    db.session.execute(text("DELETE FROM domain_keyword_sources WHERE keyword_id=:kid"), {"kid": kid})
    db.session.execute(text("""
        INSERT INTO domain_keyword_sources(keyword_id,chunk_id,transcript_id,file_id,quotation)
        VALUES (:kid,:chunk,:transcript,:file,:quote)
    """), dict(values, kid=kid))
