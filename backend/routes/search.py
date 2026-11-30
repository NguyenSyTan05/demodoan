"""Tìm kiếm toàn hệ thống cho thanh tìm kiếm trên header.

GET /search?q=<từ khóa>  -> {"results": [{"type", "id", "title", "subtitle", "href"}]}

Mỗi vai trò chỉ thấy dữ liệu thuộc phạm vi của mình (lớp của giảng viên / lớp sinh viên đã tham gia).
Câu hỏi của sinh viên là ẩn danh nên kết quả không bao giờ trả về tác giả.
"""

from flask import Blueprint, current_app, jsonify, request
from flask_jwt_extended import jwt_required
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from auth_utils import ADMIN_ROLE, LECTURER_ROLE, STUDENT_ROLES, current_role, role_denied
from extensions import db
from user_lookup import current_lecturer_id, current_student_id


search_bp = Blueprint("search", __name__, url_prefix="/search")

MAX_QUERY_LENGTH = 80
PER_TYPE_LIMIT = 5
SNIPPET_LENGTH = 90
ESCAPE_CHAR = "!"


def _like_pattern(query):
    escaped = (
        query.replace(ESCAPE_CHAR, ESCAPE_CHAR * 2)
        .replace("%", f"{ESCAPE_CHAR}%")
        .replace("_", f"{ESCAPE_CHAR}_")
    )
    return f"%{escaped}%"


def _ilike(column):
    return f"{column} ILIKE :pat ESCAPE '{ESCAPE_CHAR}'"


def _snippet(value):
    value = " ".join((value or "").split())
    return value if len(value) <= SNIPPET_LENGTH else value[: SNIPPET_LENGTH - 1] + "…"


def _result(kind, ident, title, subtitle, href):
    return {
        "type": kind,
        "id": f"{kind}:{ident}",
        "title": title,
        "subtitle": subtitle or "",
        "href": href,
    }


def _lecturer_session_href(session_id, status):
    if status == "LIVE":
        return f"/room?session={session_id}"
    state = "ended" if status in ("ENDED", "CANCELLED") else "upcoming"
    return f"/giangvien/classroom/{session_id}?status={state}"


def _student_session_href(session_id, status):
    return f"/room?session={session_id}" if status == "LIVE" else f"/sinhvien/classroom/{session_id}"


def _rows(sql, params):
    return db.session.execute(text(sql), params).mappings().all()


def _search_lecturer(lecturer_id, pattern):
    params = {"uid": lecturer_id, "pat": pattern, "limit": PER_TYPE_LIMIT}
    owned = "c.lecturer_id = CAST(:uid AS uuid) AND c.status = 'ACTIVE'"
    results = []

    for row in _rows(
        f"""
        SELECT c.class_code, c.class_name, co.course_name
        FROM classes c
        LEFT JOIN courses co ON co.course_id = c.course_id
        WHERE {owned}
          AND ({_ilike('c.class_name')} OR {_ilike('c.class_code')}
               OR {_ilike('co.course_name')} OR {_ilike('co.course_code')})
        ORDER BY c.class_name
        LIMIT :limit
        """,
        params,
    ):
        results.append(
            _result(
                "class",
                row["class_code"],
                row["class_name"],
                f"{row['class_code']}" + (f" · {row['course_name']}" if row["course_name"] else ""),
                f"/giangvien/classes/{row['class_code']}",
            )
        )

    for row in _rows(
        f"""
        SELECT s.session_id::text AS id, s.session_title, s.status, c.class_name
        FROM sessions s
        JOIN classes c ON c.class_id = s.class_id
        WHERE {owned}
          AND ({_ilike('s.session_title')} OR {_ilike('s.description')} OR {_ilike('s.join_code')})
        ORDER BY s.created_at DESC
        LIMIT :limit
        """,
        params,
    ):
        results.append(
            _result(
                "session",
                row["id"],
                row["session_title"],
                row["class_name"],
                _lecturer_session_href(row["id"], row["status"]),
            )
        )

    for row in _rows(
        f"""
        SELECT st.student_id::text AS id, st.full_name, st.student_code,
               MIN(c.class_code) AS class_code, MIN(c.class_name) AS class_name
        FROM students st
        JOIN class_members cm ON cm.student_id = st.student_id AND cm.status = 'ACTIVE'
        JOIN classes c ON c.class_id = cm.class_id
        WHERE {owned}
          AND ({_ilike('st.full_name')} OR {_ilike('st.student_code')} OR {_ilike('st.email')})
        GROUP BY st.student_id, st.full_name, st.student_code
        ORDER BY st.full_name
        LIMIT :limit
        """,
        params,
    ):
        results.append(
            _result(
                "student",
                row["id"],
                row["full_name"],
                f"{row['student_code']} · {row['class_name']}",
                f"/giangvien/classes/{row['class_code']}",
            )
        )

    for row in _rows(
        f"""
        SELECT q.question_id::text AS id, q.original_text, s.session_id::text AS session_id,
               s.session_title, s.status
        FROM questions q
        JOIN sessions s ON s.session_id = q.session_id
        JOIN classes c ON c.class_id = s.class_id
        WHERE {owned}
          AND ({_ilike('q.original_text')} OR {_ilike('q.translated_text')})
        ORDER BY q.created_at DESC
        LIMIT :limit
        """,
        params,
    ):
        results.append(
            _result(
                "question",
                row["id"],
                _snippet(row["original_text"]),
                row["session_title"],
                _lecturer_session_href(row["session_id"], row["status"]),
            )
        )

    for row in _rows(
        f"""
        SELECT a.answer_id::text AS id, a.answer_vi, a.answer_en, s.session_id::text AS session_id,
               s.session_title, s.status
        FROM answers a
        JOIN question_groups qg ON qg.group_id = a.group_id
        JOIN sessions s ON s.session_id = qg.session_id
        JOIN classes c ON c.class_id = s.class_id
        WHERE {owned}
          AND ({_ilike('a.answer_vi')} OR {_ilike('a.answer_en')})
        ORDER BY a.created_at DESC
        LIMIT :limit
        """,
        params,
    ):
        results.append(
            _result(
                "answer",
                row["id"],
                _snippet(row["answer_vi"] or row["answer_en"]),
                row["session_title"],
                _lecturer_session_href(row["session_id"], row["status"]),
            )
        )

    for row in _rows(
        f"""
        SELECT lf.file_id::text AS id, lf.file_name, c.class_code, c.class_name
        FROM lecture_files lf
        LEFT JOIN sessions s ON s.session_id = lf.session_id
        JOIN classes c ON c.class_id = COALESCE(lf.class_id, s.class_id)
        WHERE {owned}
          AND ({_ilike('lf.file_name')} OR {_ilike('lf.original_file_name')})
        ORDER BY lf.uploaded_at DESC
        LIMIT :limit
        """,
        params,
    ):
        results.append(
            _result(
                "material",
                row["id"],
                row["file_name"],
                row["class_name"],
                f"/giangvien/classes/{row['class_code']}",
            )
        )
    return results


def _search_student(student_id, pattern):
    params = {"uid": student_id, "pat": pattern, "limit": PER_TYPE_LIMIT}
    member = (
        "JOIN class_members cm ON cm.class_id = c.class_id "
        "AND cm.student_id = CAST(:uid AS uuid) AND cm.status = 'ACTIVE'"
    )
    results = []

    for row in _rows(
        f"""
        SELECT c.class_id::text AS "id", c.class_code, c.class_name, co.course_name, l.full_name
        FROM classes c
        {member}
        JOIN lecturers l ON l.lecturer_id = c.lecturer_id
        LEFT JOIN courses co ON co.course_id = c.course_id
        WHERE c.status = 'ACTIVE'
          AND ({_ilike('c.class_name')} OR {_ilike('c.class_code')}
               OR {_ilike('co.course_name')} OR {_ilike('co.course_code')} OR {_ilike('l.full_name')})
        ORDER BY c.class_name
        LIMIT :limit
        """,
        params,
    ):
        results.append(
            _result(
                "class",
                row["class_code"],
                row["class_name"],
                f"{row['class_code']} · {row['full_name']}",
                f"/sinhvien/my-class?classId={row['id']}",
            )
        )

    for row in _rows(
        f"""
        SELECT s.session_id::text AS id, s.session_title, s.status, c.class_name
        FROM sessions s
        JOIN classes c ON c.class_id = s.class_id
        {member}
        WHERE c.status = 'ACTIVE' AND s.status <> 'CANCELLED'
          AND ({_ilike('s.session_title')} OR {_ilike('s.description')})
        ORDER BY s.created_at DESC
        LIMIT :limit
        """,
        params,
    ):
        results.append(
            _result(
                "session",
                row["id"],
                row["session_title"],
                row["class_name"],
                _student_session_href(row["id"], row["status"]),
            )
        )

    for row in _rows(
        f"""
        SELECT a.answer_id::text AS id, a.answer_vi, a.answer_en, s.session_id::text AS session_id,
               s.session_title, s.status
        FROM answer_recipients ar
        JOIN student_sessions ss ON ss.student_session_id = ar.student_session_id
             AND ss.student_id = CAST(:uid AS uuid)
        JOIN answers a ON a.answer_id = ar.answer_id
        JOIN question_groups qg ON qg.group_id = a.group_id
        JOIN sessions s ON s.session_id = qg.session_id
        WHERE ({_ilike('a.answer_vi')} OR {_ilike('a.answer_en')})
        ORDER BY a.created_at DESC
        LIMIT :limit
        """,
        params,
    ):
        results.append(
            _result(
                "answer",
                row["id"],
                _snippet(row["answer_vi"] or row["answer_en"]),
                row["session_title"],
                _student_session_href(row["session_id"], row["status"]),
            )
        )

    for row in _rows(
        f"""
        SELECT lf.file_id::text AS id, lf.file_name, c.class_name, c.class_id::text AS class_id,
               s.session_id::text AS session_id
        FROM lecture_files lf
        LEFT JOIN sessions s ON s.session_id = lf.session_id
        JOIN classes c ON c.class_id = COALESCE(lf.class_id, s.class_id)
        {member}
        WHERE c.status = 'ACTIVE' AND lf.visibility IN ('CLASS', 'PUBLIC')
          AND (lf.session_id IS NULL OR s.class_id = c.class_id)
          AND ({_ilike('lf.file_name')} OR {_ilike('lf.original_file_name')})
        ORDER BY lf.uploaded_at DESC
        LIMIT :limit
        """,
        params,
    ):
        results.append(
            _result(
                "material",
                row["id"],
                row["file_name"],
                row["class_name"],
                f"/sinhvien/materials?classId={row['class_id']}"
                + (f"&sessionId={row['session_id']}" if row["session_id"] else ""),
            )
        )
    return results


def _search_admin(pattern):
    params = {"pat": pattern, "limit": PER_TYPE_LIMIT}
    results = []

    for kind, table, id_column, extra in (
        ("student", "students", "student_id", "student_code"),
        ("lecturer", "lecturers", "lecturer_id", "department"),
    ):
        for row in _rows(
            f"""
            SELECT {id_column}::text AS id, full_name, email, {extra} AS extra
            FROM {table}
            WHERE {_ilike('full_name')} OR {_ilike('email')} OR {_ilike(extra)}
            ORDER BY full_name
            LIMIT :limit
            """,
            params,
        ):
            results.append(
                _result(
                    kind,
                    row["id"],
                    row["full_name"],
                    " · ".join(part for part in (row["email"], row["extra"]) if part),
                    "/admin/users",
                )
            )

    for row in _rows(
        f"""
        SELECT c.class_id::text AS id, c.class_code, c.class_name, l.full_name AS lecturer_name
        FROM classes c
        LEFT JOIN lecturers l ON l.lecturer_id = c.lecturer_id
        WHERE {_ilike('c.class_name')} OR {_ilike('c.class_code')}
        ORDER BY c.class_name
        LIMIT :limit
        """,
        params,
    ):
        results.append(
            _result(
                "class",
                row["id"],
                row["class_name"],
                " · ".join(part for part in (row["class_code"], row["lecturer_name"]) if part),
                "/admin/classes",
            )
        )
    return results


@search_bp.route("", methods=["GET"])
@jwt_required()
def search():
    denied = role_denied(ADMIN_ROLE, LECTURER_ROLE, *STUDENT_ROLES)
    if denied:
        return denied

    query = (request.args.get("q") or "").strip()[:MAX_QUERY_LENGTH]
    if not query:
        return jsonify({"results": []})
    pattern = _like_pattern(query)

    role = current_role()
    try:
        if role == ADMIN_ROLE:
            results = _search_admin(pattern)
        elif role == LECTURER_ROLE:
            lecturer_id = current_lecturer_id()
            if not lecturer_id:
                return jsonify({"message": "Không tìm thấy tài khoản."}), 403
            results = _search_lecturer(lecturer_id, pattern)
        else:
            student_id = current_student_id()
            if not student_id:
                return jsonify({"message": "Không tìm thấy tài khoản."}), 403
            results = _search_student(student_id, pattern)
    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.exception("Search failed")
        return jsonify({"message": "Không thể tìm kiếm lúc này."}), 500

    return jsonify({"results": results})
