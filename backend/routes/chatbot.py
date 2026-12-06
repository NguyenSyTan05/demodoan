"""POST /chatbot/message — trợ lý ClassBridge cho giảng viên và sinh viên."""

from flask import Blueprint, abort, jsonify, request
from sqlalchemy import text
from extensions import db
from auth_utils import role_required
from user_lookup import current_student_id, current_lecturer_id
from chat_reply_events import publish_reply
from flask_jwt_extended import jwt_required

import chatbot_service
import course_chat
from auth_utils import LECTURER_ROLE, STUDENT_ROLES, current_role, role_denied


chatbot_bp = Blueprint("chatbot", __name__, url_prefix="/chatbot")


@chatbot_bp.route("/message", methods=["POST"])
@jwt_required()
def chatbot_message():
    denied = role_denied(LECTURER_ROLE, *STUDENT_ROLES)
    if denied:
        return denied

    body = request.get_json(silent=True)
    message = body.get("message") if isinstance(body, dict) else None
    if not isinstance(message, str) or not message.strip():
        return jsonify({"message": "Vui lòng nhập nội dung câu hỏi."}), 400
    if len(message) > chatbot_service.MAX_MESSAGE_LENGTH:
        return jsonify({"message": "Câu hỏi quá dài."}), 400

    language = body.get("language") if body.get("language") in ("vi", "en") else "vi"
    role = chatbot_service.LECTURER if current_role() == LECTURER_ROLE else chatbot_service.STUDENT
    if role == chatbot_service.STUDENT:
        return course_chat.ask(body, message.strip(), language)
    return jsonify(chatbot_service.reply(message, role, language))


@chatbot_bp.route("/suggestions", methods=["GET"])
@jwt_required()
def chatbot_suggestions():
    denied = role_denied(LECTURER_ROLE, *STUDENT_ROLES)
    if denied:
        return denied

    language = "en" if request.args.get("language") == "en" else "vi"
    role = chatbot_service.LECTURER if current_role() == LECTURER_ROLE else chatbot_service.STUDENT
    return jsonify({"suggestions": chatbot_service.SUGGESTIONS[role][language] if role == chatbot_service.LECTURER else []})


@chatbot_bp.get("/classes/<uuid:cid>/history")
@role_required(*STUDENT_ROLES)
def history(cid):
    rows = db.session.execute(text("""SELECT m.message_id::text AS id, m.sender_type AS sender,
        m.message_text AS text, e.escalation_id::text AS ticket
        FROM chatbot_messages m JOIN chatbot_conversations c USING(conversation_id)
        LEFT JOIN chatbot_escalations e ON e.conversation_id=c.conversation_id AND m.sender_type='LECTURER'
        JOIN class_members cm ON cm.class_id=c.class_id AND cm.student_id=c.student_id AND cm.status='ACTIVE'
        JOIN classes cl ON cl.class_id=c.class_id AND cl.status='ACTIVE'
        WHERE c.class_id=:cid AND c.student_id=:uid
        ORDER BY c.created_at, c.conversation_id, m.created_at,
          CASE m.sender_type WHEN 'STUDENT' THEN 0 WHEN 'CHATBOT' THEN 1 ELSE 2 END"""),
        {"cid":str(cid),"uid":current_student_id()}).mappings()
    return jsonify(messages=[dict(row) for row in rows])


@chatbot_bp.get("/inbox")
@role_required(LECTURER_ROLE)
def inbox():
    rows = db.session.execute(text("""SELECT e.escalation_id::text AS id, m.message_text AS question,
        c.class_id::text AS "classId", c.class_code AS "classCode", c.class_name AS "className",
        e.status, COALESCE(e.lecturer_response_vi,e.lecturer_response_en) AS answer
        FROM chatbot_escalations e JOIN chatbot_conversations cv USING(conversation_id)
        JOIN chatbot_messages m ON m.message_id=e.student_message_id
        JOIN classes c ON c.class_id=cv.class_id AND c.lecturer_id=e.assigned_lecturer_id
        WHERE e.assigned_lecturer_id=:uid AND c.status='ACTIVE'
        ORDER BY (e.status='OPEN') DESC, e.created_at DESC"""), {"uid":current_lecturer_id()}).mappings()
    return jsonify(items=[dict(row) for row in rows])


@chatbot_bp.post("/inbox/<uuid:eid>/reply")
@role_required(LECTURER_ROLE)
def answer_escalation(eid):
    body = request.get_json(silent=True)
    answer = body.get("answer") if isinstance(body,dict) else None
    if not isinstance(answer,str) or not 1 <= len(answer.strip()) <= 8000:
        return jsonify(message="Câu trả lời cần từ 1 đến 8.000 ký tự."),400
    params = {"id": str(eid),"uid": current_lecturer_id(),"answer": answer.strip()}
    row = db.session.execute(text("""UPDATE chatbot_escalations e SET status='ANSWERED',
        lecturer_response_vi=:answer, answered_at=now()
        FROM chatbot_conversations cv JOIN classes c USING(class_id) JOIN students st USING(student_id)
        WHERE e.escalation_id=:id AND e.conversation_id=cv.conversation_id AND c.status='ACTIVE'
        AND e.assigned_lecturer_id=:uid AND c.lecturer_id=:uid AND e.status IN ('OPEN','IN_PROGRESS')
        RETURNING cv.conversation_id,st.email"""),params).mappings().first()
    if not row:
        abort(409)
    db.session.execute(text("""INSERT INTO chatbot_messages(conversation_id,sender_type,message_text)
        VALUES (:conversation,'LECTURER',:answer)"""),dict(params,conversation=row["conversation_id"]))
    db.session.commit()
    publish_reply(row["email"],str(eid))
    return jsonify(answer=params["answer"])
