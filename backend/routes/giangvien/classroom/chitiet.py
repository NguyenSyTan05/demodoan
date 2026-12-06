from io import BytesIO
import mimetypes
from pathlib import PurePath
from uuid import UUID
from zipfile import BadZipFile, ZipFile

from flask import Blueprint, current_app, jsonify, request, send_file
from flask_jwt_extended import get_jwt_identity, jwt_required
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from werkzeug.exceptions import RequestEntityTooLarge

from auth_utils import LECTURER_REQUIRED_MESSAGE, LECTURER_ROLE, role_denied, role_required
from extensions import db
from keyword_document_index import index_uploaded_document
from schema_features import has_column
from session_expiry import expire_sessions

ALLOWED_LECTURE_EXTENSIONS = {
    ".pdf",
    ".ppt",
    ".pptx",
    ".doc",
    ".docx",
    ".odt",
    ".odp",
}
MAX_LECTURE_FILE_SIZE = 20 * 1024 * 1024
SUMMARY_MIME_TYPES = {
    ".pdf": "application/pdf",
    ".doc": "application/msword",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".txt": "text/plain",
}


lecturer_session_detail_bp = Blueprint(
    "lecturer_session_detail", __name__, url_prefix="/auth/lecturer/sessions"
)


SESSION_DETAILS_SQL = text(
    """
    SELECT
        s.session_id::text AS id,
        s.session_title AS title,
        s.status,
        s.delivery_mode AS "deliveryMode",
        s.join_code AS "joinCode",
        s.started_at AS "startedAt",
        s.ended_at AS "endedAt",
        c.class_code AS "classCode",
        c.class_name AS "className",
        cs.start_time AS "startsAt",
        cs.end_time AS "endsAt",
        (
            SELECT COUNT(*)
            FROM student_sessions ss
            WHERE ss.session_id = s.session_id
        )::int AS "studentCount",
        (
            SELECT COUNT(*)
            FROM questions q
            WHERE q.session_id = s.session_id
        )::int AS "totalQuestions",
        (
            SELECT COUNT(*)
            FROM questions q
            WHERE q.session_id = s.session_id
              AND q.status NOT IN ('ANSWERED', 'CLOSED')
        )::int AS "unansweredQuestions"
    FROM sessions s
    JOIN classes c ON c.class_id = s.class_id
    LEFT JOIN class_schedules cs ON cs.schedule_id = s.schedule_id
    WHERE s.session_id = CAST(:session_id AS uuid)
      AND c.lecturer_id = CAST(:lecturer_id AS uuid)
      AND c.status = 'ACTIVE'
    """
)


def _lecturer_id():
    email = get_jwt_identity()
    if not isinstance(email, str):
        return None

    return db.session.execute(
        text(
            """
            SELECT lecturer_id::text
            FROM lecturers
            WHERE lower(email) = lower(:email)
              AND is_active = TRUE
            """
        ),
        {"email": email},
    ).scalar_one_or_none()


def _validated_session_id(session_id):
    try:
        return str(UUID(session_id))
    except (ValueError, TypeError, AttributeError):
        return None


def _serialize_session(row):
    status = row["status"].upper()
    return {
        "id": row["id"],
        "title": row["title"],
        "status": {
            "SCHEDULED": "upcoming",
            "LIVE": "live",
            "ENDED": "ended",
            "CANCELLED": "ended",
        }.get(status, "upcoming"),
        "deliveryMode": row["deliveryMode"],
        "joinCode": row["joinCode"],
        "classCode": row["classCode"],
        "className": row["className"],
        "startsAt": row["startsAt"].isoformat() if row["startsAt"] else None,
        "endsAt": row["endsAt"].isoformat() if row["endsAt"] else None,
        "startedAt": row["startedAt"].isoformat() if row["startedAt"] else None,
        "endedAt": row["endedAt"].isoformat() if row["endedAt"] else None,
        "studentCount": int(row["studentCount"] or 0),
        "totalQuestions": int(row["totalQuestions"] or 0),
        "unansweredQuestions": int(row["unansweredQuestions"] or 0),
    }


def _get_owned_session(session_id, lecturer_id, *, lock=False):
    statement = SESSION_DETAILS_SQL
    if lock:
        statement = text(f"{SESSION_DETAILS_SQL.text} FOR UPDATE OF s")
    return db.session.execute(
        statement,
        {"session_id": session_id, "lecturer_id": lecturer_id},
    ).mappings().first()


def _presenting_supported():
    return has_column("sessions", "presenting_file_id")


# File đang trình chiếu (migration 011) được ưu tiên hơn file tải lên mới nhất.
_PRESENTING_FIRST = (
    "COALESCE(lf.file_id = (SELECT s.presenting_file_id FROM sessions s WHERE s.session_id = lf.session_id), FALSE) DESC, "
)


def _get_lecture_material(session_id):
    order_first = _PRESENTING_FIRST if _presenting_supported() else ""
    return db.session.execute(
        text(
            """
            SELECT
                lf.file_id::text AS "fileId",
                COALESCE(lf.original_file_name, lf.file_name) AS "fileName",
                lower(COALESCE(lf.file_extension, '')) AS extension,
                lf.mime_type AS "mimeType",
                lf.file_size_bytes AS "fileSize",
                lf.storage_type AS "storageType",
                lf.file_url AS "fileUrl",
                first_slide.slide_number AS "firstSlideNumber",
                first_slide.title AS "firstSlideTitle",
                first_slide.extracted_text AS "firstSlideText",
                first_slide.image_url AS "firstSlideImageUrl"
            FROM lecture_files lf
            LEFT JOIN LATERAL (
                SELECT slide_number, title, extracted_text, image_url
                FROM lecture_slides
                WHERE file_id = lf.file_id
                   OR (file_id IS NULL AND session_id = lf.session_id)
                ORDER BY slide_number
                LIMIT 1
            ) first_slide ON TRUE
            WHERE lf.session_id = CAST(:session_id AS uuid)
              AND lf.file_category IN ('LECTURE', 'SLIDE')
            ORDER BY """ + order_first + """lf.uploaded_at DESC
            LIMIT 1
            """
        ),
        {"session_id": session_id},
    ).mappings().first()


def _serialize_lecture_material(row):
    if not row:
        return None
    extension = row["extension"].lstrip(".")
    return {
        "fileId": row["fileId"],
        "fileName": row["fileName"],
        "extension": extension,
        "mimeType": row["mimeType"],
        "fileSize": int(row["fileSize"] or 0),
        "firstSlide": (
            {
                "number": row["firstSlideNumber"],
                "title": row["firstSlideTitle"],
                "text": row["firstSlideText"],
                "imageUrl": row["firstSlideImageUrl"],
            }
            if row["firstSlideNumber"] is not None
            else None
        ),
        "previewUrl": (
            f"/auth/lecturer/sessions/{row['fileId']}/materials/preview"
            if extension == "pdf"
            and row["storageType"] == "BYTEA"
            else None
        ),
    }


@lecturer_session_detail_bp.route("/<session_id>", methods=["GET"])
@role_required(LECTURER_ROLE, message=LECTURER_REQUIRED_MESSAGE)
def get_lecturer_session(session_id):
    lecturer_id = _lecturer_id()
    if not lecturer_id:
        return jsonify({"message": "Không tìm thấy tài khoản giảng viên."}), 403

    normalized_id = _validated_session_id(session_id)
    if not normalized_id:
        return jsonify({"message": "Mã phiên học không hợp lệ."}), 400

    try:
        expire_sessions(session_id=normalized_id, lecturer_id=lecturer_id)
        session = _get_owned_session(normalized_id, lecturer_id)
        if not session:
            return jsonify({"message": "Không tìm thấy phiên học."}), 404
        return jsonify({"session": _serialize_session(session)})
    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.exception("Failed to load lecturer session details")
        return jsonify({"message": "Không thể tải thông tin phiên học."}), 500


@lecturer_session_detail_bp.route("/<session_id>/materials", methods=["GET"])
@role_required(LECTURER_ROLE, message=LECTURER_REQUIRED_MESSAGE)
def get_lecturer_session_materials(session_id):
    lecturer_id = _lecturer_id()
    if not lecturer_id:
        return jsonify({"message": "Không tìm thấy tài khoản giảng viên."}), 403

    normalized_id = _validated_session_id(session_id)
    if not normalized_id:
        return jsonify({"message": "Mã phiên học không hợp lệ."}), 400

    try:
        session = _get_owned_session(normalized_id, lecturer_id)
        if not session:
            return jsonify({"message": "Không tìm thấy phiên học."}), 404
        material = _get_lecture_material(normalized_id)
        if material:
            material = dict(material)
            if material["storageType"] == "URL" and material["extension"] == "pdf":
                material["previewUrl"] = material["fileUrl"]
        return jsonify({"material": _serialize_lecture_material(material)})
    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.exception("Failed to load session lecture material")
        return jsonify({"message": "Không thể kiểm tra bài giảng của phiên học."}), 500


LIST_FILES_SQL = text(
    """
    SELECT CAST(lf.file_id AS TEXT) AS id,
           COALESCE(lf.original_file_name, lf.file_name) AS file_name,
           lower(COALESCE(lf.file_extension, '')) AS extension,
           lf.file_size_bytes AS file_size,
           lf.storage_type AS storage_type,
           lf.uploaded_at AS uploaded_at
    FROM lecture_files lf
    WHERE lf.session_id = CAST(:session_id AS uuid)
      AND lf.file_category IN ('LECTURE', 'SLIDE')
    ORDER BY lf.uploaded_at DESC
    """
)


def _owns_session(session_id, lecturer_id):
    """Buổi học thuộc lớp của giảng viên này (truy vấn nhẹ, không đếm câu hỏi như _get_owned_session)."""
    return db.session.execute(
        text(
            "SELECT 1 FROM sessions s JOIN classes c ON c.class_id = s.class_id "
            "WHERE s.session_id = CAST(:session_id AS uuid) AND CAST(c.lecturer_id AS TEXT) = :lecturer_id "
            "AND c.status = 'ACTIVE'"
        ),
        {"session_id": session_id, "lecturer_id": str(lecturer_id)},
    ).first() is not None


def _presentable(extension, storage_type):
    # Trình duyệt chỉ chiếu được PDF thành từng trang; Word/PPT: xuất PDF hoặc dùng "Chia sẻ màn hình".
    return extension.lstrip(".") == "pdf" and storage_type == "BYTEA"


def _iso(value):
    if value is None:
        return None
    return value.isoformat() if hasattr(value, "isoformat") else str(value)


@lecturer_session_detail_bp.route("/<session_id>/materials/files", methods=["GET"])
@role_required(LECTURER_ROLE, message=LECTURER_REQUIRED_MESSAGE)
def list_lecturer_session_files(session_id):
    lecturer_id = _lecturer_id()
    if not lecturer_id:
        return jsonify({"message": "Không tìm thấy tài khoản giảng viên."}), 403
    normalized_id = _validated_session_id(session_id)
    if not normalized_id:
        return jsonify({"message": "Mã phiên học không hợp lệ."}), 400
    try:
        if not _owns_session(normalized_id, lecturer_id):
            return jsonify({"message": "Không tìm thấy phiên học."}), 404
        supported = _presenting_supported()
        presenting_id = None
        if supported:
            presenting_id = db.session.execute(
                text("SELECT CAST(presenting_file_id AS TEXT) FROM sessions WHERE session_id = CAST(:session_id AS uuid)"),
                {"session_id": normalized_id},
            ).scalar_one_or_none()
        rows = db.session.execute(LIST_FILES_SQL, {"session_id": normalized_id}).mappings().all()
    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.exception("Failed to list session files")
        return jsonify({"message": "Không thể tải danh sách file của buổi học."}), 500
    files = [
        {
            "id": row["id"],
            "fileName": row["file_name"],
            "extension": row["extension"].lstrip("."),
            "fileSize": int(row["file_size"] or 0),
            "uploadedAt": _iso(row["uploaded_at"]),
            "presentable": _presentable(row["extension"], row["storage_type"]),
            "presenting": row["id"] == presenting_id,
            "previewUrl": f"/auth/lecturer/sessions/{row['id']}/materials/preview"
            if _presentable(row["extension"], row["storage_type"]) else None,
        }
        for row in rows
    ]
    return jsonify({"files": files, "presentingFileId": presenting_id, "presentSupported": supported})


@lecturer_session_detail_bp.route("/<session_id>/presenting", methods=["PUT"])
@role_required(LECTURER_ROLE, message=LECTURER_REQUIRED_MESSAGE)
def set_presenting_file(session_id):
    """Chọn (hoặc bỏ chọn với fileId = null) file PDF đang trình chiếu của buổi học."""
    lecturer_id = _lecturer_id()
    if not lecturer_id:
        return jsonify({"message": "Không tìm thấy tài khoản giảng viên."}), 403
    normalized_id = _validated_session_id(session_id)
    if not normalized_id:
        return jsonify({"message": "Mã phiên học không hợp lệ."}), 400
    body = request.get_json(silent=True)
    if not isinstance(body, dict) or "fileId" not in body:
        return jsonify({"message": "Thiếu mã file."}), 400
    raw_file_id = body["fileId"]
    file_id = None
    if raw_file_id is not None:
        file_id = _validated_session_id(raw_file_id) if isinstance(raw_file_id, str) else None
        if not file_id:
            return jsonify({"message": "Mã file không hợp lệ."}), 400
    if not _presenting_supported():
        return jsonify({"message": "Máy chủ chưa cập nhật CSDL cho tính năng này (migration 011).",
                        "code": "presenting_unavailable"}), 503
    try:
        if not _owns_session(normalized_id, lecturer_id):
            return jsonify({"message": "Không tìm thấy phiên học."}), 404
        if file_id:
            row = db.session.execute(
                text(
                    "SELECT lower(COALESCE(file_extension, '')) AS extension, storage_type FROM lecture_files "
                    "WHERE file_id = CAST(:file_id AS uuid) AND session_id = CAST(:session_id AS uuid) "
                    "AND file_category IN ('LECTURE', 'SLIDE')"
                ),
                {"file_id": file_id, "session_id": normalized_id},
            ).mappings().first()
            if not row:
                return jsonify({"message": "Không tìm thấy file trong buổi học này."}), 404
            if not _presentable(row["extension"], row["storage_type"]):
                return jsonify({
                    "message": "Chỉ trình chiếu được file PDF. Với Word/PowerPoint, hãy xuất sang PDF hoặc dùng Chia sẻ màn hình.",
                    "code": "not_presentable",
                }), 422
        db.session.execute(
            text("UPDATE sessions SET presenting_file_id = CAST(:file_id AS uuid) WHERE session_id = CAST(:session_id AS uuid)"),
            {"file_id": file_id, "session_id": normalized_id},
        )
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.exception("Failed to set presenting file")
        return jsonify({"message": "Không thể đổi file trình chiếu lúc này."}), 500
    return jsonify({"presentingFileId": file_id})


@lecturer_session_detail_bp.route("/<session_id>/summaries", methods=["GET"])
@role_required(LECTURER_ROLE, message=LECTURER_REQUIRED_MESSAGE)
def get_lecturer_session_summaries(session_id):
    normalized_id = _validated_session_id(session_id)
    if not normalized_id:
        return jsonify({"message": "Mã phiên học không hợp lệ."}), 400

    try:
        lecturer_id = _lecturer_id()
        if not lecturer_id:
            return jsonify({"message": "Không tìm thấy tài khoản giảng viên."}), 403
        params = {"session_id": normalized_id, "lecturer_id": lecturer_id}
        owned = db.session.execute(text("""
            SELECT 1 FROM sessions s
            JOIN classes c ON c.class_id = s.class_id
            WHERE s.session_id = CAST(:session_id AS uuid)
              AND c.lecturer_id = CAST(:lecturer_id AS uuid)
              AND c.status = 'ACTIVE'
        """), params).scalar_one_or_none()
        if not owned:
            return jsonify({"message": "Không tìm thấy phiên học."}), 404

        rows = db.session.execute(text("""
            SELECT ls.summary_id::text AS id, ls.session_id::text AS "sessionId",
                   ls.lesson_title AS "lessonTitle", ls.detected_subject AS "detectedSubject",
                   ls.overview, ls.lecture_structure AS "lectureStructure",
                   ls.key_concepts AS "keyConcepts", ls.vocabulary, ls.examples,
                   ls.key_takeaways AS "keyTakeaways",
                   ls.further_clarification AS "furtherClarification",
                   ls.generation_status AS "generationStatus",
                   ls.created_at AS "createdAt", ls.updated_at AS "updatedAt"
            FROM lesson_summaries ls
            JOIN sessions s ON s.session_id = ls.session_id
            JOIN classes c ON c.class_id = s.class_id
            WHERE ls.session_id = CAST(:session_id AS uuid)
              AND c.lecturer_id = CAST(:lecturer_id AS uuid)
              AND c.status = 'ACTIVE'
            ORDER BY ls.created_at DESC, ls.summary_id DESC
        """), params).mappings().all()
        summaries = []
        for row in rows:
            summary = dict(row)
            for key in ("createdAt", "updatedAt"):
                summary[key] = summary[key].isoformat() if summary[key] else None
            summaries.append(summary)
        return jsonify({"summaries": summaries})
    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.exception("Failed to load session lesson summaries")
        return jsonify({"message": "Không thể tải tóm tắt bài giảng."}), 500


def _get_summary_file(session_id, *, include_data=False):
    data_column = ", lf.file_data" if include_data else ""
    return db.session.execute(
        text(f"""
            SELECT lf.file_id::text AS "fileId",
                   COALESCE(lf.original_file_name, lf.file_name) AS "fileName",
                   lf.file_extension AS extension, lf.file_size_bytes AS "fileSize",
                   lf.storage_type AS "storageType" {data_column}
            FROM lecture_files lf
            WHERE lf.session_id = CAST(:session_id AS uuid)
              AND lf.file_category = 'SUMMARY_EXPORT'
            ORDER BY lf.uploaded_at DESC, lf.file_id DESC
            LIMIT 1
        """),
        {"session_id": session_id},
    ).mappings().first()


def _valid_summary_content(extension, data):
    if extension == ".pdf":
        return data.startswith(b"%PDF-")
    if extension == ".doc":
        return data.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1")
    if extension == ".docx":
        try:
            with ZipFile(BytesIO(data)) as archive:
                names = set(archive.namelist())
                return "[Content_Types].xml" in names and "word/document.xml" in names
        except (BadZipFile, ValueError):
            return False
    return extension == ".txt"


@lecturer_session_detail_bp.route("/<session_id>/summary-file", methods=["GET", "POST"])
@role_required(LECTURER_ROLE, message=LECTURER_REQUIRED_MESSAGE)
def lecturer_session_summary_file(session_id):
    normalized_id = _validated_session_id(session_id)
    if not normalized_id:
        return jsonify({"message": "Mã phiên học không hợp lệ."}), 400
    try:
        lecturer_id = _lecturer_id()
        if not lecturer_id:
            return jsonify({"message": "Không tìm thấy tài khoản giảng viên."}), 403
        session = _get_owned_session(normalized_id, lecturer_id, lock=request.method == "POST")
        if not session:
            return jsonify({"message": "Không tìm thấy phiên học."}), 404
        if request.method == "POST":
            uploaded = request.files.get("file")
            if not uploaded or not uploaded.filename:
                return jsonify({"message": "Vui lòng chọn file tóm tắt."}), 400
            filename = uploaded.filename.replace("\\", "/").split("/")[-1]
            filename = "".join(char for char in filename if char.isprintable()).strip()
            extension = PurePath(filename).suffix.lower()
            if extension not in SUMMARY_MIME_TYPES:
                return jsonify({"message": "Chỉ hỗ trợ file PDF, DOC, DOCX hoặc TXT."}), 400
            if len(filename) > 255:
                return jsonify({"message": "Tên file không được dài quá 255 ký tự."}), 400
            data = uploaded.stream.read(MAX_LECTURE_FILE_SIZE + 1)
            if not data:
                return jsonify({"message": "File tải lên đang trống."}), 400
            if len(data) > MAX_LECTURE_FILE_SIZE:
                return jsonify({"message": "Dung lượng file tối đa là 20 MB."}), 413
            if not _valid_summary_content(extension, data):
                return jsonify({"message": "Nội dung file không phù hợp với định dạng đã chọn."}), 400
            db.session.execute(text("""
                INSERT INTO lecture_files (
                    class_id, session_id, uploaded_by_lecturer_id, file_name,
                    original_file_name, mime_type, file_extension, file_size_bytes,
                    storage_type, file_data, file_category, visibility, uploaded_at
                )
                SELECT s.class_id, s.session_id, CAST(:lecturer_id AS uuid), :filename,
                       :filename, :mime_type, :extension, :size,
                       'BYTEA', :data, 'SUMMARY_EXPORT', 'PRIVATE', clock_timestamp()
                FROM sessions s WHERE s.session_id = CAST(:session_id AS uuid)
            """), {
                "session_id": normalized_id, "lecturer_id": lecturer_id,
                "filename": filename, "mime_type": SUMMARY_MIME_TYPES[extension],
                "extension": extension.lstrip("."), "size": len(data), "data": data,
            })
            db.session.commit()
        row = _get_summary_file(normalized_id)
        material = dict(row) if row else None
        response = jsonify({"file": material})
        response.headers["Cache-Control"] = "private, no-store"
        return response, 201 if request.method == "POST" else 200
    except RequestEntityTooLarge:
        db.session.rollback()
        return jsonify({"message": "Dung lượng file tối đa là 20 MB."}), 413
    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.exception("Failed to access session summary file")
        return jsonify({"message": "Không thể xử lý file tóm tắt."}), 500


@lecturer_session_detail_bp.route("/<session_id>/summary-file/<file_id>/content", methods=["GET"])
@role_required(LECTURER_ROLE, message=LECTURER_REQUIRED_MESSAGE)
def download_lecturer_session_summary_file(session_id, file_id):
    normalized_id = _validated_session_id(session_id)
    normalized_file_id = _validated_session_id(file_id)
    if not normalized_id or not normalized_file_id:
        return jsonify({"message": "Mã phiên học hoặc file không hợp lệ."}), 400
    try:
        lecturer_id = _lecturer_id()
        if not lecturer_id:
            return jsonify({"message": "Không tìm thấy tài khoản giảng viên."}), 403
        if not _get_owned_session(normalized_id, lecturer_id):
            return jsonify({"message": "Không tìm thấy phiên học."}), 404
        row = _get_summary_file(normalized_id, include_data=True)
        if not row or row["storageType"] != "BYTEA" or row["file_data"] is None:
            return jsonify({"message": "Không tìm thấy file tóm tắt có thể tải xuống."}), 404
        if row["fileId"] != normalized_file_id:
            return jsonify({"message": "File tóm tắt đã thay đổi. Vui lòng tải lại trang."}), 409
        extension = "." + (row["extension"] or "").lower().lstrip(".")
        if extension not in SUMMARY_MIME_TYPES:
            return jsonify({"message": "Định dạng file tóm tắt không được hỗ trợ."}), 400
        response = send_file(
            BytesIO(bytes(row["file_data"])), mimetype=SUMMARY_MIME_TYPES[extension],
            as_attachment=True, download_name=row["fileName"],
        )
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Cache-Control"] = "private, no-store"
        return response
    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.exception("Failed to download session summary file")
        return jsonify({"message": "Không thể tải file tóm tắt."}), 500


@lecturer_session_detail_bp.route(
    "/<session_id>/materials", methods=["POST"]
)
@role_required(LECTURER_ROLE, message=LECTURER_REQUIRED_MESSAGE)
def upload_lecturer_session_material(session_id):
    lecturer_id = _lecturer_id()
    if not lecturer_id:
        return jsonify({"message": "Không tìm thấy tài khoản giảng viên."}), 403

    normalized_id = _validated_session_id(session_id)
    if not normalized_id:
        return jsonify({"message": "Mã phiên học không hợp lệ."}), 400

    try:
        session = _get_owned_session(normalized_id, lecturer_id)
        if not session:
            return jsonify({"message": "Không tìm thấy phiên học."}), 404

        uploaded_file = request.files.get("file")
        if not uploaded_file or not uploaded_file.filename:
            return jsonify({"message": "Vui lòng chọn file bài giảng."}), 400

        original_filename = PurePath(uploaded_file.filename).name
        extension = PurePath(original_filename).suffix.lower()
        if extension not in ALLOWED_LECTURE_EXTENSIONS:
            return jsonify({
                "message": "Chỉ hỗ trợ file PDF, PowerPoint, Word, ODT hoặc ODP."
            }), 400

        file_data = uploaded_file.stream.read(MAX_LECTURE_FILE_SIZE + 1)
        if not file_data:
            return jsonify({"message": "File tải lên đang trống."}), 400
        if len(file_data) > MAX_LECTURE_FILE_SIZE:
            return jsonify({"message": "Dung lượng file tối đa là 20 MB."}), 413

        new_file_id = db.session.execute(
            text(
                """
                INSERT INTO lecture_files (
                    class_id, session_id, uploaded_by_lecturer_id,
                    file_name, original_file_name, mime_type, file_extension,
                    file_size_bytes, storage_type, file_data, file_category,
                    visibility
                )
                SELECT
                    s.class_id, s.session_id, CAST(:lecturer_id AS uuid),
                    :file_name, :original_file_name, :mime_type, :file_extension,
                    :file_size, 'BYTEA', :file_data, 'LECTURE', 'CLASS'
                FROM sessions s
                WHERE s.session_id = CAST(:session_id AS uuid)
                RETURNING CAST(file_id AS TEXT)
                """
            ),
            {
                "lecturer_id": lecturer_id,
                "file_name": original_filename,
                "original_file_name": original_filename,
                "mime_type": mimetypes.guess_type(original_filename)[0],
                "file_extension": extension.lstrip("."),
                "file_size": len(file_data),
                "file_data": file_data,
                "session_id": normalized_id,
            },
        ).scalar_one_or_none()
        # present=1: file PDF vừa tải lên trở thành file đang trình chiếu (Word/PPT chỉ lưu làm học liệu).
        presenting = (
            request.form.get("present") == "1" and extension == ".pdf" and new_file_id and _presenting_supported()
        )
        if presenting:
            db.session.execute(
                text("UPDATE sessions SET presenting_file_id = CAST(:file_id AS uuid) WHERE session_id = CAST(:session_id AS uuid)"),
                {"file_id": new_file_id, "session_id": normalized_id},
            )
        index_uploaded_document(new_file_id, file_data, extension.lstrip("."))
        db.session.commit()
        material = _get_lecture_material(normalized_id)
        material = dict(material) if material else None
        if (
            material
            and material["storageType"] == "URL"
            and material["extension"] == "pdf"
        ):
            material["previewUrl"] = material["fileUrl"]
        return jsonify({
            "material": _serialize_lecture_material(material),
            "uploaded": {"fileId": new_file_id, "fileName": original_filename, "extension": extension.lstrip("."),
                         "presentable": extension == ".pdf", "presenting": bool(presenting)},
        }), 201
    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.exception("Failed to upload session lecture material")
        return jsonify({"message": "Không thể tải bài giảng lên."}), 500


@lecturer_session_detail_bp.route(
    "/<file_id>/materials/preview", methods=["GET"]
)
@role_required(LECTURER_ROLE, message=LECTURER_REQUIRED_MESSAGE)
def preview_lecturer_session_material(file_id):
    lecturer_id = _lecturer_id()
    if not lecturer_id:
        return jsonify({"message": "Không tìm thấy tài khoản giảng viên."}), 403

    normalized_file_id = _validated_session_id(file_id)
    if not normalized_file_id:
        return jsonify({"message": "Mã file không hợp lệ."}), 400

    try:
        file_row = db.session.execute(
            text(
                """
                SELECT
                    lf.file_data,
                    COALESCE(lf.mime_type, 'application/pdf') AS mime_type,
                    COALESCE(lf.original_file_name, lf.file_name) AS file_name
                FROM lecture_files lf
                JOIN sessions s ON s.session_id = lf.session_id
                JOIN classes c ON c.class_id = s.class_id
                WHERE lf.file_id = CAST(:file_id AS uuid)
                  AND c.lecturer_id = CAST(:lecturer_id AS uuid)
                  AND c.status = 'ACTIVE'
                  AND lf.storage_type = 'BYTEA'
                  AND lower(COALESCE(lf.file_extension, '')) = 'pdf'
                """
            ),
            {"file_id": normalized_file_id, "lecturer_id": lecturer_id},
        ).mappings().first()
        if not file_row:
            return jsonify({"message": "Không tìm thấy file PDF của phiên học."}), 404
        response = send_file(
            BytesIO(bytes(file_row["file_data"])),
            mimetype=file_row["mime_type"],
            as_attachment=False,
            download_name=PurePath(file_row["file_name"]).name,
        )
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response
    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.exception("Failed to preview session lecture PDF")
        return jsonify({"message": "Không thể mở trang đầu bài giảng."}), 500


def _change_session_status(session_id, target_status, delivery_mode=None):
    lecturer_id = _lecturer_id()
    if not lecturer_id:
        return jsonify({"message": "Không tìm thấy tài khoản giảng viên."}), 403

    normalized_id = _validated_session_id(session_id)
    if not normalized_id:
        return jsonify({"message": "Mã phiên học không hợp lệ."}), 400

    try:
        expire_sessions(session_id=normalized_id, lecturer_id=lecturer_id)
        session = _get_owned_session(normalized_id, lecturer_id, lock=True)
        if not session:
            return jsonify({"message": "Không tìm thấy phiên học."}), 404

        current_status = session["status"].upper()
        if target_status == "LIVE":
            if current_status == "LIVE":
                db.session.rollback()
                return jsonify({"session": _serialize_session(session)})
            if current_status != "SCHEDULED":
                db.session.rollback()
                return jsonify({
                    "message": "Chỉ có thể bắt đầu phiên học đang chờ."
                }), 409
            if delivery_mode not in {"ONLINE", "OFFLINE"}:
                db.session.rollback()
                return jsonify({"message": "Vui lòng chọn học online hoặc học offline."}), 400
            # Lịch học mới đặt sẵn hình thức cho từng buổi. Nếu đã đặt mà giảng viên chọn khác thì từ chối;
            # buổi chưa có hình thức (lớp tạo bằng giao diện cũ, chưa chọn Online/Offline cho lịch) thì nhận
            # hình thức giảng viên chọn lúc bắt đầu và lưu lại — không bắt sửa lịch mới vào được lớp.
            saved_mode = session["deliveryMode"]
            if saved_mode in {"ONLINE", "OFFLINE"} and delivery_mode != saved_mode:
                db.session.rollback()
                return jsonify({
                    "message": "Hình thức buổi học đã thay đổi. Vui lòng tải lại trang và thử lại."
                }), 409
            db.session.execute(
                text(
                    """
                    UPDATE sessions
                    SET status = 'LIVE',
                        started_at = COALESCE(started_at, CURRENT_TIMESTAMP),
                        delivery_mode = COALESCE(delivery_mode, :delivery_mode)
                    WHERE session_id = CAST(:session_id AS uuid)
                    """
                ),
                {"session_id": normalized_id, "delivery_mode": delivery_mode},
            )
        else:
            if current_status == "ENDED":
                db.session.rollback()
                return jsonify({"session": _serialize_session(session)})
            if current_status != "LIVE":
                db.session.rollback()
                return jsonify({
                    "message": "Chỉ có thể kết thúc phiên học đang diễn ra."
                }), 409
            db.session.execute(
                text(
                    """
                    UPDATE sessions
                    SET status = 'ENDED', ended_at = CURRENT_TIMESTAMP
                    WHERE session_id = CAST(:session_id AS uuid)
                    """
                ),
                {"session_id": normalized_id},
            )

        db.session.commit()
        updated_session = _get_owned_session(normalized_id, lecturer_id)
        return jsonify({"session": _serialize_session(updated_session)})
    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.exception("Failed to change lecturer session status")
        return jsonify({"message": "Không thể cập nhật trạng thái phiên học."}), 500


@lecturer_session_detail_bp.route("/<session_id>/start", methods=["POST"])
@jwt_required()
def start_lecturer_session(session_id):
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"message": "Dữ liệu bắt đầu phiên học không hợp lệ."}), 400
    delivery_mode = payload.get("deliveryMode")
    if not isinstance(delivery_mode, str):
        return jsonify({"message": "Vui lòng chọn học online hoặc học offline."}), 400
    # Giữ thứ tự cũ: kiểm tra dữ liệu gửi lên trước, rồi mới kiểm tra vai trò.
    denied = role_denied(LECTURER_ROLE, message=LECTURER_REQUIRED_MESSAGE)
    if denied:
        return denied
    return _change_session_status(session_id, "LIVE", delivery_mode.upper())


@lecturer_session_detail_bp.route("/<session_id>/end", methods=["POST"])
@role_required(LECTURER_ROLE, message=LECTURER_REQUIRED_MESSAGE)
def end_lecturer_session(session_id):
    return _change_session_status(session_id, "ENDED")
