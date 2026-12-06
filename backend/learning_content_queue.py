"""Leased PostgreSQL jobs for the out-of-process learning worker."""
from sqlalchemy import text
from extensions import db


def claim(kinds, *, prefer_recent=False, requested_explanations=False):
    job = db.session.execute(text("""
        WITH next_job AS (
            SELECT waiting.kind,waiting.target_id FROM learning_content_jobs waiting
            WHERE waiting.kind=ANY(:kinds) AND waiting.available_at<=clock_timestamp()
              AND (NOT :requested_explanations OR waiting.kind<>'keyword_explanation'
                   OR waiting.error_code LIKE 'gemini_%' OR waiting.attempts>0)
              AND (waiting.status='pending' OR (waiting.status='running' AND waiting.lease_until<=clock_timestamp()))
            ORDER BY CASE WHEN :prefer_recent AND waiting.status='pending' AND waiting.attempts=0
                          THEN (
                              SELECT max(f.uploaded_at) FROM lecture_files f
                              WHERE f.uploaded_at>=statement_timestamp()-interval '15 minutes'
                                AND keyword_document_candidate(f)
                                AND ((waiting.kind IN ('session','notebook_session') AND f.session_id=waiting.target_id)
                                  OR (waiting.kind IN ('class','notebook_class') AND f.session_id IS NULL
                                      AND f.class_id=waiting.target_id))
                          ) END DESC NULLS LAST,
                     waiting.available_at,waiting.kind,waiting.target_id
            FOR UPDATE OF waiting SKIP LOCKED LIMIT 1
        )
        UPDATE learning_content_jobs j SET status='running', attempts=j.attempts+1,
            lease_until=clock_timestamp()+interval '15 minutes', lease_token=gen_random_uuid()
        FROM next_job n WHERE j.kind=n.kind AND j.target_id=n.target_id
        RETURNING j.*
    """), {"kinds": list(kinds), "prefer_recent": prefer_recent,
             "requested_explanations":requested_explanations}).mappings().first()
    db.session.commit()
    return dict(job) if job else None


CURRENT_JOB = """
    kind=:kind AND target_id=:target_id AND revision=:revision AND lease_token=:lease_token
    AND status='running' AND lease_until>clock_timestamp()
"""


def lock_current(job):
    return db.session.execute(text(f"""
        SELECT true FROM learning_content_jobs WHERE {CURRENT_JOB} FOR UPDATE
    """), job).scalar() is True


def finish(job, error=None, retry=True):
    attempts = job["attempts"]
    status = "complete" if error is None else "pending" if retry and attempts < 6 else "failed"
    db.session.execute(text(f"""
        UPDATE learning_content_jobs SET status=:new_status,error_code=:error,lease_token=NULL,
            lease_until=NULL,available_at=clock_timestamp()+make_interval(secs=>:delay)
        WHERE {CURRENT_JOB}
    """), dict(job, new_status=status, error=error, delay=(min(1800, 30 * 2**(attempts-1)) if error else 0)))
    db.session.commit()


def retry_failed(kinds):
    count = db.session.execute(text("""
        UPDATE learning_content_jobs SET status='pending', attempts=0,
            available_at=clock_timestamp(),error_code=NULL
        WHERE status='failed' AND kind=ANY(:kinds)
    """), {"kinds": list(kinds)}).rowcount
    db.session.commit()
    return count


def yield_job(job, *, error_code=None):
    db.session.execute(text(f"""
        UPDATE learning_content_jobs SET status='pending', attempts=0,lease_token=NULL,error_code=:error_code,
            lease_until=NULL,available_at=clock_timestamp()+interval '2 seconds'
        WHERE {CURRENT_JOB}
    """), dict(job,error_code=error_code))
    db.session.commit()


def defer_job(job, until, code):
    """Leave a quota-blocked job eligible without consuming a failure retry."""
    db.session.execute(text(f"""
        UPDATE learning_content_jobs SET status='pending', attempts=greatest(attempts-1,0),
            lease_token=NULL,lease_until=NULL,available_at=:until,error_code=:code
        WHERE {CURRENT_JOB}
    """),dict(job,until=until,code=code))
    db.session.commit()
