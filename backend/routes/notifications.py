"""Thông báo cho giảng viên và sinh viên, tính trực tiếp từ dữ liệu hiện có (không lưu bảng riêng).

GET /notifications -> {"notifications": [...], "serverTime": ISO}

Mỗi thông báo có `id` ổn định; frontend giữ danh sách id đã xem trong localStorage nên server
không ghi gì xuống DB. Thông báo gộp theo phiên/lớp có id kèm mốc thời gian mới nhất, nên khi có
sự kiện mới thì id đổi và thông báo hiện lại là "chưa xem".
"""

from datetime import datetime, timezone

from flask import Blueprint, current_app, jsonify
from flask_jwt_extended import jwt_required
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from auth_utils import LECTURER_ROLE, STUDENT_ROLES, current_role, role_denied
from extensions import db
from user_lookup import current_lecturer_id, current_student_id


notifications_bp = Blueprint("notifications", __name__, url_prefix="/notifications")

MAX_NOTIFICATIONS = 30

# Độ ưu tiên hiển thị: đang diễn ra -> sắp diễn ra -> hoạt động mới.
PRIORITY_LIVE = 0
PRIORITY_UPCOMING = 1
PRIORITY_ACTIVITY = 2

SCHEDULE_WINDOW_SQL = """
    cs.status = 'SCHEDULED'
    AND cs.start_time >= NOW()
    AND cs.schedule_type IN ('CLASS', 'OTHER')
    AND cs.start_time <= NOW() + INTERVAL '24 hours'
"""

LECTURER_QUESTIONS_SQL = text(
    """
    SELECT s.session_id::text AS session_id, s.session_title AS title, c.class_name,
           s.status, COUNT(*) AS n, MAX(q.created_at) AS latest
    FROM questions q
    JOIN sessions s ON s.session_id = q.session_id
    JOIN classes c ON c.class_id = s.class_id
    WHERE c.lecturer_id = CAST(:uid AS uuid) AND c.status = 'ACTIVE'
      AND q.created_at >= NOW() - INTERVAL '48 hours'
    GROUP BY s.session_id, s.session_title, c.class_name, s.status
    ORDER BY latest DESC
    LIMIT 10
    """
)

LECTURER_CHATS_SQL = text(
    """
    SELECT s.session_id::text AS session_id, s.session_title AS title, c.class_name,
           s.status, COUNT(*) AS n, MAX(sc.created_at) AS latest
    FROM session_chats sc
    JOIN sessions s ON s.session_id = sc.session_id
    JOIN classes c ON c.class_id = s.class_id
    WHERE c.lecturer_id = CAST(:uid AS uuid) AND c.status = 'ACTIVE'
      AND sc.sender_role = 'STUDENT'
      AND sc.created_at >= NOW() - INTERVAL '48 hours'
    GROUP BY s.session_id, s.session_title, c.class_name, s.status
    ORDER BY latest DESC
    LIMIT 10
    """
)

LECTURER_NEW_MEMBERS_SQL = text(
    """
    SELECT c.class_id::text AS class_id, c.class_code, c.class_name,
           COUNT(*) AS n, MAX(cm.joined_at) AS latest
    FROM class_members cm
    JOIN classes c ON c.class_id = cm.class_id
    WHERE c.lecturer_id = CAST(:uid AS uuid) AND c.status = 'ACTIVE'
      AND cm.status = 'ACTIVE'
      AND cm.joined_at >= NOW() - INTERVAL '72 hours'
    GROUP BY c.class_id, c.class_code, c.class_name
    ORDER BY latest DESC
    LIMIT 10
    """
)

LECTURER_FEEDBACK_SQL = text(
    """
    SELECT s.session_id::text AS session_id, s.session_title AS title, c.class_name,
           s.status, COUNT(*) AS n, MAX(sf.created_at) AS latest
    FROM session_feedback sf
    JOIN sessions s ON s.session_id = sf.session_id
    JOIN classes c ON c.class_id = s.class_id
    WHERE c.lecturer_id = CAST(:uid AS uuid) AND c.status = 'ACTIVE'
      AND sf.respondent_role = 'STUDENT'
      AND sf.created_at >= NOW() - INTERVAL '72 hours'
    GROUP BY s.session_id, s.session_title, c.class_name, s.status
    ORDER BY latest DESC
    LIMIT 10
    """
)

LECTURER_SCHEDULES_SQL = text(
    f"""
    SELECT cs.schedule_id::text AS schedule_id, cs.title,
           cs.start_time, c.class_code, c.class_name
    FROM class_schedules cs
    JOIN classes c ON c.class_id = cs.class_id
    WHERE c.lecturer_id = CAST(:uid AS uuid) AND c.status = 'ACTIVE'
      AND {SCHEDULE_WINDOW_SQL}
    ORDER BY cs.start_time
    LIMIT 10
    """
)

STUDENT_LIVE_SQL = text(
    """
    SELECT s.session_id::text AS session_id, s.session_title AS title, c.class_name,
           COALESCE(s.started_at, s.created_at) AS happened_at
    FROM sessions s
    JOIN classes c ON c.class_id = s.class_id
    JOIN class_members cm ON cm.class_id = c.class_id
         AND cm.student_id = CAST(:uid AS uuid) AND cm.status = 'ACTIVE'
    WHERE s.status = 'LIVE' AND c.status = 'ACTIVE'
    ORDER BY happened_at DESC
    LIMIT 10
    """
)

STUDENT_SCHEDULES_SQL = text(
    f"""
    SELECT cs.schedule_id::text AS schedule_id, cs.title,
           cs.start_time, c.class_code, c.class_name
    FROM class_schedules cs
    JOIN classes c ON c.class_id = cs.class_id
    JOIN class_members cm ON cm.class_id = c.class_id
         AND cm.student_id = CAST(:uid AS uuid) AND cm.status = 'ACTIVE'
    WHERE c.status = 'ACTIVE'
      AND {SCHEDULE_WINDOW_SQL}
    ORDER BY cs.start_time
    LIMIT 10
    """
)

STUDENT_ANSWERS_SQL = text(
    """
    SELECT ar.answer_recipient_id::text AS recipient_id, s.session_id::text AS session_id,
           s.session_title AS title, s.status, c.class_name, ar.delivered_at AS happened_at
    FROM answer_recipients ar
    JOIN student_sessions ss ON ss.student_session_id = ar.student_session_id
         AND ss.student_id = CAST(:uid AS uuid)
    JOIN answers a ON a.answer_id = ar.answer_id
    JOIN question_groups qg ON qg.group_id = a.group_id
    JOIN sessions s ON s.session_id = qg.session_id
    JOIN classes c ON c.class_id = s.class_id
    WHERE ar.is_read = FALSE
      AND ar.delivered_at >= NOW() - INTERVAL '7 days'
    ORDER BY ar.delivered_at DESC
    LIMIT 10
    """
)

STUDENT_LECTURER_CHATS_SQL = text(
    """
    SELECT s.session_id::text AS session_id, s.session_title AS title, c.class_name,
           s.status, COUNT(*) AS n, MAX(sc.created_at) AS latest
    FROM session_chats sc
    JOIN sessions s ON s.session_id = sc.session_id
    JOIN classes c ON c.class_id = s.class_id
    JOIN class_members cm ON cm.class_id = c.class_id
         AND cm.student_id = CAST(:uid AS uuid) AND cm.status = 'ACTIVE'
    WHERE sc.sender_role = 'LECTURER' AND c.status = 'ACTIVE'
      AND sc.created_at >= NOW() - INTERVAL '6 hours'
    GROUP BY s.session_id, s.session_title, c.class_name, s.status
    ORDER BY latest DESC
    LIMIT 10
    """
)


def _iso(value):
    return value.isoformat() if value else None


def _stamp(value):
    return str(int(value.timestamp())) if value else "0"


def _notification(kind, key, priority, at, href, sort_value=None, **data):
    return {
        "id": f"{kind}:{key}",
        "type": kind,
        "at": _iso(at),
        "href": href,
        "priority": priority,
        "_sort": sort_value if sort_value is not None else -(at.timestamp() if at else 0),
        **data,
    }


def _lecturer_session_href(session_id, status):
    if status == "LIVE":
        return f"/room?session={session_id}"
    state = "ended" if status in ("ENDED", "CANCELLED") else "upcoming"
    return f"/giangvien/classroom/{session_id}?status={state}"


def _student_session_href(session_id, status):
    return f"/room?session={session_id}" if status == "LIVE" else f"/sinhvien/classroom/{session_id}"


def _schedule_notifications(rows, class_href):
    items = []
    for row in rows:
        items.append(
            _notification(
                "class_soon",
                row["schedule_id"],
                PRIORITY_UPCOMING,
                row["start_time"],
                class_href(row),
                sort_value=row["start_time"].timestamp(),
                startsAt=_iso(row["start_time"]),
                title=row["title"],
                className=row["class_name"],
            )
        )
    return items


def _lecturer_notifications(lecturer_id):
    params = {"uid": lecturer_id}
    items = []

    for row in db.session.execute(LECTURER_QUESTIONS_SQL, params).mappings():
        items.append(
            _notification(
                "student_question",
                f"{row['session_id']}:{_stamp(row['latest'])}",
                PRIORITY_ACTIVITY,
                row["latest"],
                _lecturer_session_href(row["session_id"], row["status"]),
                count=int(row["n"]),
                title=row["title"],
                className=row["class_name"],
            )
        )
    for row in db.session.execute(LECTURER_CHATS_SQL, params).mappings():
        items.append(
            _notification(
                "student_message",
                f"{row['session_id']}:{_stamp(row['latest'])}",
                PRIORITY_ACTIVITY,
                row["latest"],
                _lecturer_session_href(row["session_id"], row["status"]),
                count=int(row["n"]),
                title=row["title"],
                className=row["class_name"],
            )
        )
    for row in db.session.execute(LECTURER_NEW_MEMBERS_SQL, params).mappings():
        items.append(
            _notification(
                "new_students",
                f"{row['class_id']}:{_stamp(row['latest'])}",
                PRIORITY_ACTIVITY,
                row["latest"],
                f"/giangvien/classes/{row['class_code']}",
                count=int(row["n"]),
                className=row["class_name"],
            )
        )
    for row in db.session.execute(LECTURER_FEEDBACK_SQL, params).mappings():
        items.append(
            _notification(
                "new_feedback",
                f"{row['session_id']}:{_stamp(row['latest'])}",
                PRIORITY_ACTIVITY,
                row["latest"],
                "/giangvien/dashboard",
                count=int(row["n"]),
                title=row["title"],
                className=row["class_name"],
            )
        )

    schedules = db.session.execute(LECTURER_SCHEDULES_SQL, params).mappings().all()
    items += _schedule_notifications(schedules, lambda row: "/giangvien/lichhoc")
    return items


def _student_notifications(student_id):
    params = {"uid": student_id}
    items = []

    replies = db.session.execute(text("""SELECT e.escalation_id::text AS id,e.answered_at,
        c.class_name, c.class_id::text AS cid, m.message_text FROM chatbot_escalations e
        JOIN chatbot_conversations cv USING(conversation_id) JOIN classes c USING(class_id)
        JOIN chatbot_messages m ON m.message_id=e.student_message_id
        JOIN class_members cm ON cm.class_id=c.class_id AND cm.student_id=cv.student_id
        WHERE cv.student_id=:uid AND cm.status='ACTIVE' AND c.status='ACTIVE' AND e.status='ANSWERED'
        ORDER BY e.answered_at DESC LIMIT 30"""),params).mappings()
    for row in replies:
        items.append(_notification("new_answer", "chat-" + row["id"], PRIORITY_LIVE, row["answered_at"],
                                   "/chatbot?class=" + row["cid"] + "&reply=" + row["id"],
                                   title=row["message_text"],className=row["class_name"]))
    for row in db.session.execute(STUDENT_LIVE_SQL, params).mappings():
        items.append(
            _notification(
                "class_live",
                row["session_id"],
                PRIORITY_LIVE,
                row["happened_at"],
                f"/room?session={row['session_id']}",
                title=row["title"],
                className=row["class_name"],
            )
        )
    for row in db.session.execute(STUDENT_ANSWERS_SQL, params).mappings():
        items.append(
            _notification(
                "new_answer",
                row["recipient_id"],
                PRIORITY_ACTIVITY,
                row["happened_at"],
                _student_session_href(row["session_id"], row["status"]),
                title=row["title"],
                className=row["class_name"],
            )
        )
    for row in db.session.execute(STUDENT_LECTURER_CHATS_SQL, params).mappings():
        items.append(
            _notification(
                "lecturer_message",
                f"{row['session_id']}:{_stamp(row['latest'])}",
                PRIORITY_ACTIVITY,
                row["latest"],
                _student_session_href(row["session_id"], row["status"]),
                count=int(row["n"]),
                title=row["title"],
                className=row["class_name"],
            )
        )

    schedules = db.session.execute(STUDENT_SCHEDULES_SQL, params).mappings().all()
    items += _schedule_notifications(schedules, lambda row: "/sinhvien")
    return items


@notifications_bp.route("", methods=["GET"])
@jwt_required()
def list_notifications():
    denied = role_denied(LECTURER_ROLE, *STUDENT_ROLES)
    if denied:
        return denied

    is_lecturer = current_role() == LECTURER_ROLE
    try:
        account_id = current_lecturer_id() if is_lecturer else current_student_id()
        if not account_id:
            return jsonify({"message": "Không tìm thấy tài khoản."}), 403
        items = (
            _lecturer_notifications(account_id)
            if is_lecturer
            else _student_notifications(account_id)
        )
    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.exception("Failed to load notifications")
        return jsonify({"message": "Không thể tải thông báo."}), 500

    items.sort(key=lambda item: (item["priority"], item["_sort"]))
    for item in items:
        item.pop("_sort")
        item.pop("priority")

    return jsonify(
        {
            "notifications": items[:MAX_NOTIFICATIONS],
            "serverTime": datetime.now(timezone.utc).isoformat(),
        }
    )
