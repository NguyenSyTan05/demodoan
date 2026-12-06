"""Sinh viên tham gia lớp bằng MÃ LỚP và xem các lớp của mình.

POST /auth/student/classes/join   {code}  -> thêm vào class_members (vào lớp ngay)
GET  /auth/student/classes                -> danh sách lớp đã tham gia + phiên đang diễn ra

TODO (sau này): chế độ "chờ giảng viên duyệt" và tham gia bằng QR.
"""

import json
import os
from collections import OrderedDict, defaultdict
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from threading import Lock
from time import monotonic
from urllib.parse import parse_qs, urlsplit
from urllib.request import Request, urlopen
from uuid import UUID

from flask import Blueprint, current_app, jsonify, request, send_file
from flask_jwt_extended import get_jwt_identity, jwt_required
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from auth_utils import STUDENT_ROLES, role_denied, role_required
from extensions import db
from session_expiry import expire_sessions
from session_kick import kicked_by_student, kicked_response
from request_limits import request_limit_exceeded


student_classes_bp = Blueprint(
    "student_classes", __name__, url_prefix="/auth/student/classes"
)

student_sessions_bp = Blueprint(
    "student_sessions", __name__, url_prefix="/auth/student/sessions"
)

MAX_CODE_LENGTH = 30  # classes.class_code là VARCHAR(30)


def _current_student():
    """Trả về sinh viên đang đăng nhập (đang hoạt động) hoặc None."""
    email = get_jwt_identity()
    if not isinstance(email, str):
        return None
    return db.session.execute(
        text(
            """
            SELECT student_id::text AS id, full_name, email
            FROM students
            WHERE lower(email) = lower(:email) AND is_active = TRUE
            """
        ),
        {"email": email},
    ).mappings().first()


def _audit(student, class_row, joined_via="CODE"):
    """Ghi audit log; lỗi ghi log không làm hỏng việc tham gia lớp."""
    try:
        db.session.execute(
            text(
                """
                INSERT INTO audit_logs (
                    action, description, actor_role, actor_email, student_id,
                    entity_type, entity_id, entity_name, status, created_at
                ) VALUES (
                    :action, :description, 'STUDENT', :email,
                    CAST(:student_id AS uuid), 'class',
                    CAST(:class_id AS uuid), :class_name, 'success', NOW()
                )
                """
            ),
            {
                "action": "Tham gia lớp",
                "description": (
                    f"{student['full_name']} tham gia lớp {class_row['class_name']}"
                    f" bằng {joined_via}"
                ),
                "email": student["email"],
                "student_id": student["id"],
                "class_id": class_row["class_id"],
                "class_name": class_row["class_name"],
            },
        )
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.warning("Audit log for class join was not recorded")


def _current_session(class_id):
    """Phiên nên đưa sinh viên vào: đang LIVE, nếu không thì buổi SCHEDULED gần nhất chưa kết thúc."""
    row = db.session.execute(
        text(
            """
            SELECT s.session_id::text AS id, s.session_title AS title, s.status,
                   cs.start_time AS "startTime", cs.end_time AS "endTime"
            FROM sessions s
            LEFT JOIN class_schedules cs ON cs.schedule_id = s.schedule_id
            WHERE s.class_id = CAST(:class_id AS uuid)
              AND (
                    s.status = 'LIVE'
                 OR (s.status = 'SCHEDULED' AND (cs.end_time IS NULL OR cs.end_time >= NOW()))
              )
            ORDER BY (s.status = 'LIVE') DESC, cs.start_time NULLS LAST
            LIMIT 1
            """
        ),
        {"class_id": class_id},
    ).mappings().first()
    if not row:
        return None
    return {
        "id": row["id"],
        "title": row["title"],
        "status": row["status"],
        "startTime": row["startTime"].isoformat() if row["startTime"] else None,
        "endTime": row["endTime"].isoformat() if row["endTime"] else None,
    }


@student_classes_bp.route("/join", methods=["POST"])
@jwt_required()
def join_class_by_code():
    if request_limit_exceeded(("join-class", request.remote_addr), 20, 900):
        return jsonify({"message": "Bạn thử quá nhiều lần. Vui lòng thử lại sau."}), 429

    body = request.get_json(silent=True)
    code = body.get("code") if isinstance(body, dict) else None
    if not isinstance(code, str) or not code.strip():
        return jsonify({"message": "Vui lòng nhập mã lớp."}), 400
    code = code.strip()
    # Cho phép dán cả liên kết tham gia (…?join=MÃ) thay vì chỉ mã lớp.
    if len(code) <= 2048 and code.lower().startswith(("http://", "https://", "/")):
        try:
            params = parse_qs(urlsplit(code).query)
        except ValueError:
            return jsonify({"message": "Mã lớp không hợp lệ."}), 400
        code = (params.get("join") or params.get("code") or params.get("classCode") or [""])[0].strip()
    code = code.upper()
    if not code or len(code) > MAX_CODE_LENGTH:
        return jsonify({"message": "Mã lớp không hợp lệ."}), 400

    # Giữ thứ tự cũ: kiểm tra dữ liệu đầu vào trước, rồi mới kiểm tra vai trò.
    denied = role_denied(*STUDENT_ROLES, message="Chỉ sinh viên mới có thể tham gia lớp.")
    if denied:
        return denied
    try:
        student = _current_student()
        if not student:
            return jsonify({"message": "Chỉ sinh viên mới có thể tham gia lớp."}), 403

        class_row = db.session.execute(
            text(
                """
                SELECT c.class_id::text AS class_id, c.class_code, c.class_name,
                       l.full_name AS lecturer_name
                FROM classes c
                JOIN lecturers l ON l.lecturer_id = c.lecturer_id
                WHERE upper(trim(c.class_code)) = :code AND c.status = 'ACTIVE'
                """
            ),
            {"code": code},
        ).mappings().first()
        # Cùng một thông báo cho "không tồn tại" và "lớp ngừng hoạt động"
        if not class_row:
            return jsonify({"message": "Mã lớp không hợp lệ hoặc lớp không còn hoạt động."}), 404

        member = db.session.execute(
            text(
                """
                SELECT upper(status) AS status FROM class_members
                WHERE class_id = CAST(:class_id AS uuid)
                  AND student_id = CAST(:student_id AS uuid)
                """
            ),
            {"class_id": class_row["class_id"], "student_id": student["id"]},
        ).mappings().first()

        already_member = False
        if member and member["status"] == "REMOVED":
            return jsonify({"message": "Bạn không thể tham gia lớp này."}), 403
        if member and member["status"] == "ACTIVE":
            already_member = True
        elif member:  # INACTIVE -> kích hoạt lại
            db.session.execute(
                text(
                    """
                    UPDATE class_members
                    SET status = 'ACTIVE', joined_via = 'CODE', joined_at = NOW()
                    WHERE class_id = CAST(:class_id AS uuid)
                      AND student_id = CAST(:student_id AS uuid)
                    """
                ),
                {"class_id": class_row["class_id"], "student_id": student["id"]},
            )
            db.session.commit()
        else:
            db.session.execute(
                text(
                    """
                    INSERT INTO class_members (class_id, student_id, status, joined_via)
                    VALUES (CAST(:class_id AS uuid), CAST(:student_id AS uuid),
                            'ACTIVE', 'CODE')
                    ON CONFLICT (class_id, student_id) DO NOTHING
                    """
                ),
                {"class_id": class_row["class_id"], "student_id": student["id"]},
            )
            db.session.commit()

        if not already_member:
            _audit(student, class_row)

        return jsonify(
            {
                "success": True,
                "alreadyMember": already_member,
                # Để giao diện đưa sinh viên thẳng vào phòng học (hoặc phòng chờ) thay vì quay lại danh sách
                "session": _current_session(class_row["class_id"]),
                "class": {
                    "id": class_row["class_id"],
                    "code": class_row["class_code"],
                    "name": class_row["class_name"],
                    "lecturerName": class_row["lecturer_name"],
                },
            }
        )
    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.exception("Student class join failed")
        return jsonify({"message": "Không thể tham gia lớp lúc này. Vui lòng thử lại."}), 500


@student_classes_bp.route("", methods=["GET"])
@role_required(*STUDENT_ROLES, message="Chỉ sinh viên mới xem được danh sách này.")
def list_my_classes():
    try:
        student = _current_student()
        if not student:
            return jsonify({"message": "Chỉ sinh viên mới xem được danh sách này."}), 403

        rows = db.session.execute(
            text(
                """
                SELECT
                    c.class_id::text AS id,
                    c.class_code AS code,
                    c.class_name AS name,
                    c.description, c.semester, c.academic_year AS "academicYear",
                    co.course_name AS "courseName", co.course_code AS "courseCode",
                    l.lecturer_id::text AS "lecturerId",
                    l.full_name AS "lecturerName",
                    live.session_id::text AS "liveSessionId",
                    live.session_title AS "liveSessionTitle",
                    live.started_at AS "liveStartedAt",
                    live.start_time AS "liveStartTime", live.end_time AS "liveEndTime",
                    live.room_name AS "liveRoomName", live.location AS "liveLocation",
                    live.delivery_mode AS "liveDeliveryMode",
                    nxt.session_id::text AS "nextSessionId",
                    nxt.session_title AS "nextSessionTitle",
                    nxt.start_time AS "nextStartTime",
                    nxt.end_time AS "nextEndTime",
                    nxt.room_name AS "nextRoomName", nxt.location AS "nextLocation",
                    nxt.delivery_mode AS "nextDeliveryMode"
                FROM class_members cm
                JOIN classes c ON c.class_id = cm.class_id
                JOIN lecturers l ON l.lecturer_id = c.lecturer_id
                LEFT JOIN courses co ON co.course_id = c.course_id
                LEFT JOIN LATERAL (
                    SELECT s.session_id, s.session_title, s.started_at, cs.start_time, cs.end_time,
                           cs.room_name, to_jsonb(cs)->>'location' AS location,
                           to_jsonb(s)->>'delivery_mode' AS delivery_mode
                    FROM sessions s
                    LEFT JOIN class_schedules cs ON cs.schedule_id = s.schedule_id
                    WHERE s.class_id = c.class_id AND s.status = 'LIVE'
                    ORDER BY s.started_at DESC NULLS LAST
                    LIMIT 1
                ) live ON TRUE
                LEFT JOIN LATERAL (
                    SELECT s.session_id, s.session_title, cs.start_time, cs.end_time,
                           cs.room_name, to_jsonb(cs)->>'location' AS location,
                           to_jsonb(s)->>'delivery_mode' AS delivery_mode
                    FROM sessions s
                    LEFT JOIN class_schedules cs ON cs.schedule_id = s.schedule_id
                    WHERE s.class_id = c.class_id AND s.status = 'SCHEDULED'
                      AND cs.status IS DISTINCT FROM 'CANCELLED'
                      AND (cs.end_time IS NULL OR cs.end_time >= NOW())
                    ORDER BY cs.start_time NULLS LAST
                    LIMIT 1
                ) nxt ON TRUE
                WHERE cm.student_id = CAST(:student_id AS uuid)
                  AND upper(cm.status) = 'ACTIVE'
                  AND c.status = 'ACTIVE'
                ORDER BY (live.session_id IS NULL), cm.joined_at DESC
                """
            ),
            {"student_id": student["id"]},
        ).mappings().all()

        def iso(value):
            return value.isoformat() if value else None

        return jsonify(
            {
                "classes": [
                    {
                        "id": r["id"],
                        "code": r["code"],
                        "name": r["name"],
                        "description": r["description"],
                        "semester": r["semester"],
                        "academicYear": r["academicYear"],
                        "courseName": r["courseName"],
                        "courseCode": r["courseCode"],
                        "lecturerId": r["lecturerId"],
                        "lecturerName": r["lecturerName"],
                        "status": "ongoing" if r["liveSessionId"] else "upcoming",
                        "liveSession": (
                            {
                                "id": r["liveSessionId"],
                                "title": r["liveSessionTitle"],
                                "startedAt": iso(r["liveStartedAt"]),
                                "startTime": iso(r["liveStartTime"]),
                                "endTime": iso(r["liveEndTime"]),
                                "roomName": r["liveRoomName"],
                                "location": r["liveLocation"],
                                "deliveryMode": r["liveDeliveryMode"],
                            }
                            if r["liveSessionId"]
                            else None
                        ),
                        "nextStartTime": iso(r["nextStartTime"]),
                        # Buổi sắp/đang đến giờ nhưng giảng viên chưa bấm bắt đầu -> "phòng chờ"
                        "nextSession": (
                            {
                                "id": r["nextSessionId"],
                                "title": r["nextSessionTitle"],
                                "startTime": iso(r["nextStartTime"]),
                                "endTime": iso(r["nextEndTime"]),
                                "roomName": r["nextRoomName"],
                                "location": r["nextLocation"],
                                "deliveryMode": r["nextDeliveryMode"],
                            }
                            if r["nextSessionId"]
                            else None
                        ),
                    }
                    for r in rows
                ]
            }
        )
    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.exception("Failed to list student classes")
        return jsonify({"message": "Không thể tải danh sách lớp."}), 500


# ----------------------------------------------------------------------
# Dữ liệu tổng quan trang chủ sinh viên
# ----------------------------------------------------------------------
@student_classes_bp.get("/home")
@role_required(*STUDENT_ROLES, message="Chỉ sinh viên mới xem được trang này.")
def student_home():
    try:
        student = _current_student()
        if not student:
            return jsonify({"message": "Không tìm thấy tài khoản sinh viên."}), 403

        rows = db.session.execute(text("""
            WITH enrolled AS (
                SELECT c.class_id, c.class_code, c.class_name, c.course_id,
                       c.lecturer_id, c.semester, c.academic_year, c.description, cm.joined_at
                FROM class_members cm
                JOIN classes c ON c.class_id = cm.class_id
                WHERE cm.student_id = CAST(:student_id AS uuid)
                  AND cm.status = 'ACTIVE' AND c.status = 'ACTIVE'
            )
            SELECT cs.schedule_id::text AS id, cs.schedule_type AS kind, cs.title,
                   cs.description, cs.status AS "scheduleStatus",
                   COALESCE(cs.start_time, s.started_at) AS "startTime",
                   COALESCE(cs.end_time, s.ended_at) AS "endTime",
                   s.session_id::text AS "sessionId", s.status AS "sessionStatus",
                   s.delivery_mode AS "deliveryMode", c.class_id::text AS "classId",
                   c.class_code AS "classCode", c.class_name AS "className",
                   co.course_code AS "courseCode", l.full_name AS "lecturerName",
                   co.course_name AS "courseName", co.department, c.semester,
                   c.academic_year AS "academicYear", c.description AS "classDescription",
                   cs.room_name AS "roomName", to_jsonb(cs)->>'location' AS location,
                   s.started_at AS "actualStart", s.ended_at AS "actualEnd"
            FROM enrolled c
            JOIN lecturers l ON l.lecturer_id = c.lecturer_id
            LEFT JOIN courses co ON co.course_id = c.course_id
            JOIN class_schedules cs ON cs.class_id = c.class_id
            LEFT JOIN LATERAL (
                SELECT session_id, status, delivery_mode, started_at, ended_at
                FROM sessions
                WHERE schedule_id = cs.schedule_id AND class_id = c.class_id
                ORDER BY (status = 'LIVE') DESC, created_at DESC
                LIMIT 1
            ) s ON TRUE
            WHERE cs.status <> 'CANCELLED'
              AND cs.schedule_type = 'CLASS'
              AND (
                      cs.start_time >= date_trunc('day', NOW(), 'Asia/Ho_Chi_Minh')
                      AND cs.start_time < date_trunc('day', NOW(), 'Asia/Ho_Chi_Minh') + INTERVAL '14 days'
                      OR s.status = 'LIVE'
              )
            UNION ALL
            SELECT s.session_id::text, 'CLASS', s.session_title, s.description, NULL,
                   s.started_at, s.ended_at, s.session_id::text, s.status, s.delivery_mode,
                   c.class_id::text, c.class_code, c.class_name, co.course_code, l.full_name,
                   co.course_name, co.department, c.semester, c.academic_year, c.description,
                   NULL, NULL, s.started_at, s.ended_at
            FROM enrolled c
            JOIN sessions s ON s.class_id = c.class_id AND s.schedule_id IS NULL
            JOIN lecturers l ON l.lecturer_id = c.lecturer_id
            LEFT JOIN courses co ON co.course_id = c.course_id
            WHERE s.status = 'LIVE' OR (
                s.status = 'ENDED' AND s.started_at >= date_trunc('day', NOW(), 'Asia/Ho_Chi_Minh')
            )
            ORDER BY "startTime" NULLS LAST
        """), {"student_id": student["id"]}).mappings().all()

        attendance = db.session.execute(text("""
            SELECT c.class_id::text AS id, c.class_name AS name,
                   count(s.session_id) AS total,
                   count(ss.session_id) FILTER (WHERE ss.is_active OR ss.left_at IS NOT NULL) AS attended
            FROM class_members cm
            JOIN classes c ON c.class_id = cm.class_id AND c.status = 'ACTIVE'
            LEFT JOIN sessions s ON s.class_id = c.class_id AND s.status = 'ENDED'
                AND s.started_at >= cm.joined_at
            LEFT JOIN student_sessions ss ON ss.session_id = s.session_id AND ss.student_id = cm.student_id
            WHERE cm.student_id = CAST(:student_id AS uuid) AND cm.status = 'ACTIVE'
            GROUP BY c.class_id, c.class_name
            ORDER BY c.class_name
        """), {"student_id": student["id"]}).mappings().all()

        responses = db.session.execute(text("""
            SELECT a.answer_id::text AS id, a.answer_vi AS vi, a.answer_en AS en,
                   a.created_at AS time, c.class_name AS "className", c.class_id::text AS "classId"
            FROM answers a
            JOIN question_groups g ON g.group_id = a.group_id
            JOIN sessions s ON s.session_id = g.session_id
            JOIN classes c ON c.class_id = s.class_id AND c.status = 'ACTIVE'
            JOIN class_members cm ON cm.class_id = c.class_id
            WHERE cm.student_id = CAST(:student_id AS uuid) AND cm.status = 'ACTIVE'
              AND (
                EXISTS (
                    SELECT 1 FROM answer_recipients ar
                    JOIN student_sessions ss ON ss.student_session_id = ar.student_session_id
                    WHERE ar.answer_id = a.answer_id AND ss.student_id = cm.student_id
                ) OR EXISTS (
                    SELECT 1 FROM questions q
                    JOIN student_sessions ss ON ss.student_session_id = q.student_session_id
                    WHERE ss.student_id = cm.student_id AND q.session_id = g.session_id
                      AND (q.question_id = g.representative_question_id OR EXISTS (
                        SELECT 1 FROM question_group_members gm
                        WHERE gm.group_id = g.group_id AND gm.question_id = q.question_id AND gm.is_current
                      ))
                )
              )
            ORDER BY a.created_at DESC
        """), {"student_id": student["id"]}).mappings().all()

        materials = db.session.execute(text("""
            SELECT lf.file_id::text AS id, lf.file_name AS name,
                   c.class_id::text AS "classId", lf.session_id::text AS "sessionId"
            FROM lecture_files lf
            LEFT JOIN sessions s ON s.session_id = lf.session_id
            JOIN classes c ON c.class_id = COALESCE(lf.class_id, s.class_id) AND c.status = 'ACTIVE'
            JOIN class_members cm ON cm.class_id = c.class_id
            WHERE cm.student_id = CAST(:student_id AS uuid) AND cm.status = 'ACTIVE'
              AND lf.visibility IN ('CLASS', 'PUBLIC')
              AND (lf.session_id IS NULL OR s.class_id = c.class_id)
            ORDER BY lf.uploaded_at DESC
        """), {"student_id": student["id"]}).mappings().all()
        keywords = db.session.execute(text("""
            SELECT dk.keyword_id::text AS id, dk.term_en AS en, dk.term_vi AS vi,
                   dk.definition_en AS "definitionEn", dk.explanation_vi AS "definitionVi"
            FROM domain_keywords dk
            WHERE dk.term_key IS NULL AND EXISTS (
                SELECT 1 FROM class_members cm
                JOIN classes c ON c.class_id = cm.class_id AND c.status = 'ACTIVE'
                WHERE cm.student_id = CAST(:student_id AS uuid) AND cm.status = 'ACTIVE'
                  AND (dk.class_id = c.class_id OR (dk.class_id IS NULL AND dk.course_id = c.course_id))
            )
            ORDER BY dk.term_en
        """), {"student_id": student["id"]}).mappings().all()

        def serialize(row):
            return {key: value.isoformat() if hasattr(value, "isoformat") else value
                    for key, value in row.items()}

        return jsonify({
            "items": [serialize(row) for row in rows],
            "attendance": [dict(row) for row in attendance],
            "responses": [serialize(row) for row in responses],
            "materials": [dict(row) for row in materials],
            "keywords": [dict(row) for row in keywords],
        })
    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.exception("Failed to load student home")
        return jsonify({"message": "Không thể tải trang sinh viên."}), 500


_qa_cluster_cache = OrderedDict()
_qa_cluster_lock = Lock()
_qa_cluster_pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="qa-cluster")


def _request_question_clusters(url, authorization, questions):
    try:
        query = Request(
            f"{url}/api/v1/questions/aggregate",
            data=json.dumps({"questions": questions}).encode("utf-8"),
            headers={"Authorization": authorization, "Content-Type": "application/json"},
        )
        with urlopen(query, timeout=55) as response:
            return [
                (group["representative_id"], list(dict.fromkeys(item["id"] for item in group["questions"])))
                for group in json.load(response)["clusters"]
            ]
    except (OSError, ValueError, KeyError, TypeError):
        return None


def _cluster_pending_questions(groups, ungrouped):
    """Project AI clusters over unassigned questions without changing saved memberships."""
    authorization = request.headers.get("Authorization")
    if not authorization:
        return
    url = os.getenv("AI_SERVICE_URL", "http://127.0.0.1:8000").rstrip("/")
    for session_id, questions in ungrouped.items():
        if len(questions) < 2:
            continue
        ids = (url, session_id, tuple(questions))
        with _qa_cluster_lock:
            entry = _qa_cluster_cache.get(ids)
            clusters = entry[0].result() if entry and entry[0].done() else None
            if entry and (clusters is not None or not entry[0].done() or monotonic() - entry[1] < 60):
                _qa_cluster_cache.move_to_end(ids)
            elif sum(not future.done() for future, _ in _qa_cluster_cache.values()) < 8:
                payload = [
                    {"id": question_id, "text": group["questions"][0]["text"],
                     "timestamp": group["questions"][0]["createdAt"]}
                    for question_id, (group, _) in questions.items()
                ]
                future = _qa_cluster_pool.submit(_request_question_clusters, url, authorization, payload)
                _qa_cluster_cache[ids] = (future, monotonic())
                _qa_cluster_cache.move_to_end(ids)
                if len(_qa_cluster_cache) > 64:
                    oldest = next(key for key, (job, _) in _qa_cluster_cache.items() if job.done())
                    del _qa_cluster_cache[oldest]
        if clusters is None:
            continue

        assigned = set()
        for representative, members in clusters:
            if (len(members) < 2 or representative not in members
                    or any(member not in questions or member in assigned for member in members)):
                continue
            assigned.update(members)
            group = questions[representative][0]
            originals = [questions[member][0]["questions"][0] for member in members]
            for member in members:
                groups.pop(questions[member][0]["id"], None)
            group["questions"] = originals
            originals[members.index(representative)]["isRepresentative"] = True
            group["questionCount"] = len(members)
            group["studentCount"] = len({questions[member][1] for member in members})
            groups[group["id"]] = group


@student_classes_bp.get("/qa")
@role_required(*STUDENT_ROLES, message="Chỉ sinh viên mới xem được hỏi đáp.")
def student_qa():
    """Danh sách Q&A chỉ trong các lớp ACTIVE mà sinh viên hiện tại đang tham gia."""
    try:
        student = _current_student()
        if not student:
            return jsonify({"message": "Không tìm thấy tài khoản sinh viên."}), 403

        class_rows = db.session.execute(
            text(
                """
                SELECT c.class_id::text AS "classId", c.class_code AS "classCode",
                       c.class_name AS "className", co.course_name AS "courseName",
                       l.full_name AS "lecturerName", l.lecturer_id::text AS "lecturerId",
                       s.session_id::text AS "sessionId",
                       s.session_title AS "sessionTitle", s.status AS "sessionStatus",
                       COALESCE(cs.start_time, s.started_at) AS "sessionTime"
                FROM class_members cm
                JOIN classes c ON c.class_id = cm.class_id AND c.status = 'ACTIVE'
                JOIN lecturers l ON l.lecturer_id = c.lecturer_id
                LEFT JOIN courses co ON co.course_id = c.course_id
                LEFT JOIN sessions s ON s.class_id = c.class_id
                LEFT JOIN class_schedules cs ON cs.schedule_id = s.schedule_id
                WHERE cm.student_id = CAST(:student_id AS uuid)
                  AND upper(cm.status) = 'ACTIVE'
                ORDER BY c.class_name, COALESCE(cs.start_time, s.started_at) DESC NULLS LAST
                """
            ),
            {"student_id": student["id"]},
        ).mappings().all()

        classes_by_id = {}
        for row in class_rows:
            class_item = classes_by_id.setdefault(
                row["classId"],
                {
                    "id": row["classId"],
                    "code": row["classCode"],
                    "name": row["className"],
                    "courseName": row["courseName"],
                    "lecturerName": row["lecturerName"],
                    **({"lecturerId": row["lecturerId"]} if row.get("lecturerId") else {}),
                    "sessions": [],
                },
            )
            if row["sessionId"]:
                class_item["sessions"].append(
                    {
                        "id": row["sessionId"],
                        "title": row["sessionTitle"],
                        "status": row["sessionStatus"],
                        "time": row["sessionTime"].isoformat() if row["sessionTime"] else None,
                    }
                )

        question_rows = db.session.execute(
            text(
                """
                SELECT c.class_id::text AS "classId", c.class_code AS "classCode",
                       c.class_name AS "className", co.course_name AS "courseName",
                       l.full_name AS "lecturerName", l.lecturer_id::text AS "lecturerId",
                       s.session_id::text AS "sessionId",
                       s.session_title AS "sessionTitle", s.status AS "sessionStatus",
                       COALESCE(cs.start_time, s.started_at) AS "sessionTime",
                       -- Older schemas predate migration 005. Only the author needs the client reference.
                       CASE WHEN q.student_session_id = own_session.student_session_id
                            THEN to_jsonb(q)->>'client_ref' END AS "clientRef",
                       q.question_id::text AS "questionId",
                       q.original_text AS "questionText", q.created_at AS "questionTime",
                       q.is_anonymous AS "isAnonymous", q.status AS "questionStatus",
                       q.student_session_id::text AS "questionAuthor",
                       (q.student_session_id = own_session.student_session_id) AS "isOwn",
                       g.group_id::text AS "groupId", g.group_title AS "groupTitle",
                       (g.representative_question_id = q.question_id) AS "isRepresentative",
                       g.topic_label AS "topicLabel", g.group_summary AS "groupSummary",
                       group_size.question_count AS "groupQuestionCount",
                       group_size.student_count AS "groupStudentCount",
                       a.answer_id::text AS "answerId", a.answer_en AS "answerEn",
                       a.answer_vi AS "answerVi", a.updated_at AS "answeredAt",
                       answer_lecturer.full_name AS "answerRespondent"
                FROM questions q
                JOIN sessions s ON s.session_id = q.session_id
                JOIN classes c ON c.class_id = s.class_id AND c.status = 'ACTIVE'
                JOIN class_members cm ON cm.class_id = c.class_id
                     AND cm.student_id = CAST(:student_id AS uuid)
                     AND upper(cm.status) = 'ACTIVE'
                LEFT JOIN student_sessions own_session
                     ON own_session.session_id = q.session_id
                    AND own_session.student_id = cm.student_id
                JOIN students current_student ON current_student.student_id = cm.student_id
                     AND current_student.is_active = TRUE
                JOIN lecturers l ON l.lecturer_id = c.lecturer_id
                LEFT JOIN courses co ON co.course_id = c.course_id
                LEFT JOIN class_schedules cs ON cs.schedule_id = s.schedule_id
                LEFT JOIN LATERAL (
                    SELECT gm.group_id
                    FROM question_group_members gm
                    JOIN question_groups current_group ON current_group.group_id = gm.group_id
                    WHERE gm.question_id = q.question_id AND gm.is_current = TRUE
                      AND current_group.session_id = q.session_id
                    ORDER BY gm.group_id
                    LIMIT 1
                ) current_membership ON TRUE
                LEFT JOIN question_groups g ON g.group_id = current_membership.group_id
                LEFT JOIN LATERAL (
                    SELECT count(*) AS question_count,
                           count(DISTINCT member_q.student_session_id) AS student_count
                    FROM question_group_members gm
                    JOIN questions member_q ON member_q.question_id = gm.question_id
                    WHERE gm.group_id = g.group_id AND gm.is_current = TRUE
                      AND member_q.status <> 'CLOSED'
                      AND member_q.session_id = q.session_id
                ) group_size ON g.group_id IS NOT NULL
                LEFT JOIN LATERAL (
                    SELECT answer.answer_id, answer.answer_en, answer.answer_vi,
                           answer.updated_at, answer.lecturer_id
                    FROM answers answer
                    WHERE answer.group_id = g.group_id
                    ORDER BY answer.updated_at DESC, answer.answer_id
                    LIMIT 1
                ) a ON g.group_id IS NOT NULL
                LEFT JOIN lecturers answer_lecturer ON answer_lecturer.lecturer_id = a.lecturer_id
                WHERE q.status <> 'CLOSED'
                ORDER BY COALESCE(a.updated_at, q.created_at) DESC, q.created_at DESC, q.question_id
                """
            ),
            {"student_id": student["id"]},
        ).mappings().all()

        groups_by_id = {}
        ungrouped = defaultdict(dict)
        for row in question_rows:
            group_key = row["groupId"] or f"question:{row['questionId']}"
            group = groups_by_id.get(group_key)
            if group is None:
                group = {
                    "id": group_key,
                    "classId": row["classId"],
                    "classCode": row["classCode"],
                    "className": row["className"],
                    "courseName": row["courseName"],
                    "lecturerName": row["lecturerName"],
                    **({"lecturerId": row["lecturerId"]} if row.get("lecturerId") else {}),
                    "sessionId": row["sessionId"],
                    "sessionTitle": row["sessionTitle"],
                    "sessionStatus": row["sessionStatus"],
                    "sessionTime": row["sessionTime"].isoformat() if row["sessionTime"] else None,
                    "title": row["groupTitle"] or row["topicLabel"] or row["groupSummary"] or row["questionText"],
                    "questions": [],
                    "questionCount": 0,
                    "studentCount": 0,
                    "answer": None,
                }
                groups_by_id[group_key] = group

            question_key = (
                row["clientRef"]
                if row["isOwn"] and row["clientRef"]
                else row["questionId"]
            )
            if not any(question["id"] == question_key for question in group["questions"]):
                group["questions"].append(
                    {
                        "id": question_key,
                        "text": row["questionText"],
                        "createdAt": row["questionTime"].isoformat() if row["questionTime"] else None,
                        "isOwn": bool(row["isOwn"]),
                        "isAnonymous": bool(row["isAnonymous"]),
                        "status": row["questionStatus"],
                        **({"isRepresentative": True} if row.get("isRepresentative") else {}),
                    }
                )
            group["questionCount"] = int(row["groupQuestionCount"] or 0) if row["groupId"] else 1
            group["studentCount"] = int(row["groupStudentCount"] or 0) if row["groupId"] else 1
            if row["answerId"]:
                group["answer"] = {
                    "id": row["answerId"],
                    "vi": row["answerVi"] or "",
                    "en": row["answerEn"] or "",
                    "respondent": row["answerRespondent"] or "",
                    "answeredAt": row["answeredAt"].isoformat() if row["answeredAt"] else None,
                }
            if not row["groupId"] and row.get("questionAuthor") and row["questionTime"]:
                ungrouped[row["sessionId"]][row["questionId"]] = (group, row["questionAuthor"])

        _cluster_pending_questions(groups_by_id, ungrouped)

        return jsonify(
            {
                "classes": list(classes_by_id.values()),
                "groups": sorted(groups_by_id.values(), key=lambda group: max(
                    (group["answer"] or {}).get("answeredAt") or "",
                    *(question["createdAt"] or "" for question in group["questions"]),
                ), reverse=True),
            }
        )
    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.exception("Failed to load student Q&A")
        return jsonify({"message": "Không thể tải danh sách hỏi đáp."}), 500


@student_classes_bp.get("/materials/<uuid:file_id>")
@role_required(*STUDENT_ROLES, message="Chỉ sinh viên mới xem được tài liệu này.")
def student_material(file_id):
    try:
        student = _current_student()
        if not student:
            return jsonify({"message": "Không tìm thấy tài khoản sinh viên."}), 403
        row = db.session.execute(text("""
            SELECT lf.file_name, lf.file_url, lf.file_data
            FROM lecture_files lf
            LEFT JOIN sessions s ON s.session_id = lf.session_id
            JOIN classes c ON c.class_id = COALESCE(lf.class_id, s.class_id) AND c.status = 'ACTIVE'
            JOIN class_members cm ON cm.class_id = c.class_id
            WHERE lf.file_id = CAST(:file_id AS uuid) AND lf.visibility IN ('CLASS', 'PUBLIC')
              AND cm.student_id = CAST(:student_id AS uuid) AND cm.status = 'ACTIVE'
              AND (lf.session_id IS NULL OR s.class_id = c.class_id)
        """), {"student_id": student["id"], "file_id": str(file_id)}).mappings().first()
        if row is None:
            return jsonify({"message": "Không tìm thấy tài liệu."}), 404
        if row["file_data"] is not None:
            return send_file(BytesIO(bytes(row["file_data"])), as_attachment=True,
                             download_name=row["file_name"], mimetype="application/octet-stream", max_age=0)
        try:
            url = urlsplit(row["file_url"] or "")
        except ValueError:
            return jsonify({"message": "Đường dẫn tài liệu không hợp lệ."}), 404
        if url.scheme not in {"http", "https"} or not url.hostname:
            return jsonify({"message": "Đường dẫn tài liệu không hợp lệ."}), 404
        return jsonify({"url": row["file_url"]})
    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.exception("Failed to load student material")
        return jsonify({"message": "Không thể tải tài liệu."}), 500


# Phiên học (session) mà sinh viên đang vào: thông tin, điểm danh vào/ra
def _parse_session_id(raw):
    try:
        return str(UUID(raw))
    except (ValueError, TypeError, AttributeError):
        return None


def _member_session(session_id, student_id):
    """Phiên học nếu sinh viên là thành viên ACTIVE của lớp ACTIVE; ngược lại None."""
    return db.session.execute(
        text(
            """
            SELECT
                s.session_id::text AS id,
                s.session_title AS title,
                s.status,
                s.delivery_mode AS "deliveryMode",
                s.started_at AS "startedAt",
                c.class_id::text AS "classId",
                c.class_code AS "classCode",
                c.class_name AS "className",
                l.full_name AS "lecturerName"
            FROM sessions s
            JOIN classes c ON c.class_id = s.class_id
            JOIN lecturers l ON l.lecturer_id = c.lecturer_id
            WHERE s.session_id = CAST(:session_id AS uuid)
              AND c.status = 'ACTIVE'
              AND EXISTS (
                  SELECT 1 FROM class_members cm
                  WHERE cm.class_id = c.class_id
                    AND cm.student_id = CAST(:student_id AS uuid)
                    AND upper(cm.status) = 'ACTIVE'
              )
            """
        ),
        {"session_id": session_id, "student_id": student_id},
    ).mappings().first()


# Phiên đã kết thúc/bị huỷ: không vào (lại) được. Cùng mã với /auth/sessions/<id>/access.
CLOSED_SESSION_STATUSES = frozenset({"ENDED", "CANCELLED"})


def _closed_session_response(row, *, include_status=False):
    """403 session_closed nếu phiên đã đóng, ngược lại None.

    include_status=True (phòng học hỏi trạng thái): trả thêm status và classId để
    màn hình "buổi học đã kết thúc" biết đóng hay hủy và mở Hỏi đáp đúng lớp.
    """
    if str(row["status"] or "").upper() not in CLOSED_SESSION_STATUSES:
        return None
    return jsonify({
        "message": "Phiên học đã kết thúc hoặc bị huỷ.",
        "code": "session_closed",
        **({"status": str(row["status"]).upper(), "classId": row["classId"]} if include_status else {}),
    }), 403


def _session_payload(row):
    return {
        "id": row["id"],
        "title": row["title"],
        "status": row["status"],
        "deliveryMode": row["deliveryMode"],
        "startedAt": row["startedAt"].isoformat() if row["startedAt"] else None,
        "class": {
            "id": row["classId"],
            "code": row["classCode"],
            "name": row["className"],
        },
        "lecturerName": row["lecturerName"],
    }


@student_sessions_bp.route("/<session_id>", methods=["GET"])
@jwt_required()
def get_session(session_id):
    normalized = _parse_session_id(session_id)
    if not normalized:
        return jsonify({"message": "Mã phiên học không hợp lệ."}), 400
    # Giữ thứ tự cũ: kiểm tra dữ liệu đầu vào trước, rồi mới kiểm tra vai trò.
    denied = role_denied(*STUDENT_ROLES, message="Chỉ sinh viên mới xem được phiên học.")
    if denied:
        return denied
    try:
        student = _current_student()
        if not student:
            return jsonify({"message": "Chỉ sinh viên mới xem được phiên học."}), 403
        row = _member_session(normalized, student["id"])
        # Cùng một thông báo cho "không tồn tại" và "chưa tham gia lớp"
        if not row:
            return jsonify({"message": "Không tìm thấy phiên học hoặc bạn chưa tham gia lớp này."}), 404
        if expire_sessions(session_id=normalized):
            row = _member_session(normalized, student["id"])
        room_state = request.args.get("room_state") == "1"
        closed = _closed_session_response(row, include_status=room_state)
        if closed and not room_state:
            return closed
        # Phòng học: bị mời ra được ưu tiên hơn "đã kết thúc" để hiện đúng màn hình.
        kicked, reason = kicked_by_student(normalized, student["id"])
        if kicked:
            return kicked_response(reason)
        if closed:
            return closed
        return jsonify({"session": _session_payload(row)})
    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.exception("Failed to load student session")
        return jsonify({"message": "Không thể tải phiên học."}), 500


@student_sessions_bp.route("/<session_id>/join", methods=["POST"])
@jwt_required()
def join_session(session_id):
    """Điểm danh vào phiên (chỉ khi phiên đang LIVE). Gọi nhiều lần vẫn an toàn."""
    normalized = _parse_session_id(session_id)
    if not normalized:
        return jsonify({"message": "Mã phiên học không hợp lệ."}), 400
    # Giữ thứ tự cũ: kiểm tra dữ liệu đầu vào trước, rồi mới kiểm tra vai trò.
    denied = role_denied(*STUDENT_ROLES, message="Chỉ sinh viên mới vào được phiên học.")
    if denied:
        return denied
    try:
        student = _current_student()
        if not student:
            return jsonify({"message": "Chỉ sinh viên mới vào được phiên học."}), 403
        row = _member_session(normalized, student["id"])
        if not row:
            return jsonify({"message": "Không tìm thấy phiên học hoặc bạn chưa tham gia lớp này."}), 404
        if expire_sessions(session_id=normalized):
            row = _member_session(normalized, student["id"])
        closed = _closed_session_response(row)
        if closed:
            return closed
        if str(row["status"]).upper() != "LIVE":
            return jsonify({"message": "Buổi học chưa diễn ra.", "session": _session_payload(row)}), 409
        kicked, reason = kicked_by_student(normalized, student["id"])
        if kicked:
            return kicked_response(reason)

        db.session.execute(
            text(
                """
                INSERT INTO student_sessions (
                    student_id, session_id, is_active, last_active_at, left_at
                ) VALUES (
                    CAST(:student_id AS uuid), CAST(:session_id AS uuid),
                    TRUE, NOW(), NULL
                )
                ON CONFLICT (student_id, session_id)
                DO UPDATE SET is_active = TRUE, last_active_at = NOW(), left_at = NULL
                """
            ),
            {"student_id": student["id"], "session_id": normalized},
        )
        db.session.commit()
        return jsonify({"success": True, "session": _session_payload(row)})
    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.exception("Student session join failed")
        return jsonify({"message": "Không thể vào phiên học lúc này."}), 500


@student_sessions_bp.route("/<session_id>/leave", methods=["POST"])
@jwt_required()
def leave_session(session_id):
    normalized = _parse_session_id(session_id)
    if not normalized:
        return jsonify({"message": "Mã phiên học không hợp lệ."}), 400
    # Giữ thứ tự cũ: kiểm tra dữ liệu đầu vào trước, rồi mới kiểm tra vai trò.
    denied = role_denied(*STUDENT_ROLES, message="Chỉ sinh viên mới rời được phiên học.")
    if denied:
        return denied
    try:
        student = _current_student()
        if not student:
            return jsonify({"message": "Chỉ sinh viên mới rời được phiên học."}), 403
        db.session.execute(
            text(
                """
                UPDATE student_sessions
                SET is_active = FALSE, left_at = NOW(), last_active_at = NOW()
                WHERE student_id = CAST(:student_id AS uuid)
                  AND session_id = CAST(:session_id AS uuid)
                  AND is_active = TRUE
                """
            ),
            {"student_id": student["id"], "session_id": normalized},
        )
        db.session.commit()
        return jsonify({"success": True})
    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.exception("Student session leave failed")
        return jsonify({"message": "Không thể rời phiên học lúc này."}), 500
