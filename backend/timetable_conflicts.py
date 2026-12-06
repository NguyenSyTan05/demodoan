from datetime import timedelta, timezone

from sqlalchemy import text

from extensions import db


VIETNAM_TZ = timezone(timedelta(hours=7))
WEEKDAYS = {
    1: "Thứ 2",
    2: "Thứ 3",
    3: "Thứ 4",
    4: "Thứ 5",
    5: "Thứ 6",
    6: "Thứ 7",
    7: "Chủ nhật",
}
ENGLISH_WEEKDAYS = (
    "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday",
)


def _local(value):
    if value.tzinfo is None:
        return value.replace(tzinfo=VIETNAM_TZ)
    return value.astimezone(VIETNAM_TZ)


def find_conflicting_schedule(
    lecturer_id,
    sessions,
    exclude_class_id=None,
    session=None,
):
    """Return both localized descriptions of the first overlapping class session."""
    if not sessions:
        return None

    start_bound = min(item["start"] for item in sessions)
    end_bound = max(item["end"] for item in sessions)
    exclude_clause = (
        "AND c.class_id <> CAST(:exclude_class_id AS uuid)"
        if exclude_class_id
        else ""
    )
    params = {
        "lecturer_id": lecturer_id,
        "start_bound": start_bound,
        "end_bound": end_bound,
    }
    if exclude_class_id:
        params["exclude_class_id"] = exclude_class_id

    session = session or db.session
    existing = session.execute(
        text(
            f"""
            SELECT c.class_code, c.class_name, cs.start_time, cs.end_time
            FROM classes c
            JOIN class_schedules cs ON cs.class_id = c.class_id
            WHERE c.lecturer_id = CAST(:lecturer_id AS uuid)
              AND c.status = 'ACTIVE'
              AND cs.schedule_type = 'CLASS'
              AND cs.status <> 'CANCELLED'
              AND cs.start_time < :end_bound
              AND cs.end_time > :start_bound
              {exclude_clause}
              AND NOT EXISTS (
                  SELECT 1 FROM sessions s
                  WHERE s.schedule_id = cs.schedule_id
                    AND s.status = 'CANCELLED'
              )
            ORDER BY cs.start_time, cs.end_time
            """
        ),
        params,
    ).mappings().all()

    for candidate in sessions:
        candidate_start = _local(candidate["start"])
        candidate_end = _local(candidate["end"])
        for row in existing:
            existing_start = _local(row["start_time"])
            existing_end = _local(row["end_time"])
            if candidate_start >= existing_end or existing_start >= candidate_end:
                continue
            weekday = existing_start.isoweekday()
            schedule = f"{existing_start:%Y-%m-%d} {existing_start:%H:%M}-{existing_end:%H:%M}"
            class_label = f"{row['class_code']} - {row['class_name']}"
            return {
                "code": "schedule_conflict",
                "message": f"Trùng với lịch {WEEKDAYS[weekday]} {schedule} của lớp {class_label}.",
                "message_en": f"Overlaps with class {class_label} on {ENGLISH_WEEKDAYS[weekday - 1]}, {schedule}.",
            }
    return None
