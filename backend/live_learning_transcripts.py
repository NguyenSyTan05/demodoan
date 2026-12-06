"""Find new saved lecturer STT in the learning worker, outside the Room write path."""
from sqlalchemy import text

from extensions import db

TRANSCRIPT_SETTLE_SECONDS = 30
LIVE_CHECK_SECONDS = 30
LIVE_BUNDLE_SIZE = 3
LIVE_FLUSH_SECONDS = 120
LIVE_JOB_COOLDOWN_SECONDS = 90

# Check a few oldest unprocessed transcripts per lesson, including any changed passage.
# Neither a running lease nor a quota/backoff deadline may be reset by this scheduler.
LIVE_JOBS = """
    WITH due AS (
        SELECT s.session_id
        FROM sessions s JOIN classes c USING (class_id)
        LEFT JOIN learning_content_jobs j ON j.kind=:kind AND j.target_id=s.session_id
        JOIN LATERAL (
            SELECT count(*) AS total,min(saved.created_at) AS oldest FROM (
                SELECT t.created_at
                FROM transcripts t LEFT JOIN lecture_files f ON f.file_id=t.file_id
                WHERE t.session_id=s.session_id AND t.lecturer_id=c.lecturer_id
                  AND t.source_type='STT' AND length(t.original_text)>=8
                  AND t.created_at<=statement_timestamp()-make_interval(secs=>:settle)
                  AND (:automatic OR t.file_id IS NULL OR t.file_id::text=ANY(:files))
                  AND ((t.file_id IS NULL AND t.keyword_bound_file_id IS NULL) OR (
                      f.visibility IN ('CLASS','PUBLIC') AND (f.class_id IS NULL OR f.class_id=c.class_id)
                      AND (f.session_id=s.session_id OR (f.session_id IS NULL AND f.class_id=c.class_id))))
                  AND EXISTS (
                      SELECT 1 FROM generate_series(1,length(t.original_text),1000) AS p(part)
                      WHERE NOT EXISTS (SELECT 1 FROM {completed} done
                          WHERE done.kind=:kind AND done.target_id=s.session_id AND done.source_type='transcript'
                            AND done.source_id=t.transcript_id AND done.part=p.part
                            AND done.content_hash=md5(substr(t.original_text,p.part,1150))))
                ORDER BY t.created_at,t.chunk_index LIMIT :batch_size
            ) saved
        ) backlog ON backlog.total>=:batch_size
            OR backlog.oldest<=statement_timestamp()-make_interval(secs=>:flush)
        WHERE s.status='LIVE' AND c.status='ACTIVE'
          AND (:automatic OR (s.session_id::text=ANY(:sessions) AND c.class_id::text=ANY(:classes)))
          AND (j.kind IS NULL OR (j.status='complete'
               AND j.available_at<=statement_timestamp()-make_interval(secs=>:cooldown)))
    )
    INSERT INTO learning_content_jobs(kind,target_id)
    SELECT :kind,session_id FROM due
    ON CONFLICT (kind,target_id) DO UPDATE SET status='pending',attempts=0,
        available_at=EXCLUDED.available_at,error_code=NULL
    WHERE learning_content_jobs.status='complete'
      AND learning_content_jobs.available_at<=statement_timestamp()-make_interval(secs=>:cooldown)
"""


def schedule_live_transcripts(kinds, config):
    automatic = config.source_policy == "eligible"
    if not automatic and not config.transcript_sessions:
        return
    for kind, completed in (("session","keyword_processed_passages"),
                            ("notebook_session","learning_notebook_passages")):
        if kind not in kinds:
            continue
        db.session.execute(text(LIVE_JOBS.format(completed=completed)),dict(
            kind=kind,automatic=automatic,files=list(config.files),classes=list(config.classes),
            sessions=list(config.transcript_sessions),settle=TRANSCRIPT_SETTLE_SECONDS,
            batch_size=LIVE_BUNDLE_SIZE,flush=LIVE_FLUSH_SECONDS,cooldown=LIVE_JOB_COOLDOWN_SECONDS))
    db.session.commit()
