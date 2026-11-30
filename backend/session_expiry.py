"""Close sessions once their scheduled end time has passed."""

from sqlalchemy import text

from extensions import db


def expire_sessions(*, session_id=None, lecturer_id=None):
    result = db.session.execute(text("""
        UPDATE sessions
        SET status = 'ENDED', ended_at = COALESCE(ended_at, CURRENT_TIMESTAMP)
        WHERE upper(status) IN ('LIVE', 'SCHEDULED')
          AND (CAST(:session_id AS uuid) IS NULL OR session_id = CAST(:session_id AS uuid))
          AND EXISTS (
              SELECT 1 FROM class_schedules cs
              JOIN classes c ON c.class_id = sessions.class_id
              WHERE cs.schedule_id = sessions.schedule_id
                AND cs.end_time IS NOT NULL AND cs.end_time <= CURRENT_TIMESTAMP
                AND (CAST(:lecturer_id AS uuid) IS NULL OR c.lecturer_id = CAST(:lecturer_id AS uuid))
          )
    """), {"session_id": session_id, "lecturer_id": lecturer_id})
    if result.rowcount:
        db.session.commit()
    return bool(result.rowcount)
