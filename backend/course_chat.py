"""Search student-visible course material and keep each question and its reply together."""
import math
import re
import unicodedata
from uuid import UUID, uuid4
from flask import abort, jsonify
from sqlalchemy import text

from extensions import db
from user_lookup import current_student_id
from lecture_file_text import index_course_files

# Every branch is scoped to the selected class. Attachments must also be visible to its members.
SOURCES = """
WITH owned AS (SELECT * FROM classes WHERE class_id=:cid),
sessions_in_class AS (SELECT s.* FROM sessions s JOIN owned c USING(class_id) WHERE s.status<>'CANCELLED'),
files AS (SELECT f.* FROM lecture_files f LEFT JOIN sessions_in_class s USING(session_id)
 WHERE f.visibility IN ('PUBLIC','CLASS') AND (f.class_id IS NULL OR f.class_id=:cid)
 AND ((f.session_id IS NULL AND f.class_id=:cid) OR s.session_id IS NOT NULL)),
slides AS (SELECT sl.* FROM lecture_slides sl JOIN sessions_in_class s USING(session_id)
 WHERE sl.file_id IS NULL OR sl.file_id IN (SELECT file_id FROM files)),
speech AS (SELECT t.* FROM transcripts t JOIN sessions_in_class s USING(session_id)
 WHERE t.file_id IS NULL OR t.file_id IN (SELECT file_id FROM files)),
summaries AS (SELECT ls.* FROM lesson_summaries ls JOIN sessions_in_class s USING(session_id)
 WHERE ls.generation_status='COMPLETED')
SELECT s.session_title AS source, t.original_text AS passage, '' AS topic
 FROM speech t JOIN sessions_in_class s USING(session_id)
UNION ALL SELECT s.session_title, tt.translated_text, '' FROM transcript_translations tt
 JOIN speech t USING(transcript_id) JOIN sessions_in_class s USING(session_id)
UNION ALL SELECT concat(s.session_title,' · Slide ',sl.slide_number), sl.extracted_text, sl.title
 FROM slides sl JOIN sessions_in_class s USING(session_id)
UNION ALL SELECT COALESCE(f.file_name,'Học liệu') || COALESCE(' · ' || k.page_number::text,''), k.chunk_text, '' FROM lecture_chunks k LEFT JOIN files f USING(file_id)
 WHERE (k.class_id IS NULL OR k.class_id=:cid)
 AND (k.session_id IS NULL OR k.session_id IN (SELECT session_id FROM sessions_in_class))
 AND (k.file_id IS NULL OR k.file_id IN (SELECT file_id FROM files))
 AND (k.slide_id IS NULL OR k.slide_id IN (SELECT slide_id FROM slides))
 AND (k.transcript_id IS NULL OR k.transcript_id IN (SELECT transcript_id FROM speech))
 AND COALESCE(k.class_id,k.session_id,k.file_id,k.slide_id,k.transcript_id) IS NOT NULL
UNION ALL SELECT 'Tổng quan bài giảng', overview, lesson_title FROM summaries
UNION ALL SELECT 'Trọng tâm bài giảng', p.value, s.lesson_title FROM summaries s
 CROSS JOIN LATERAL jsonb_array_elements_text(CASE WHEN jsonb_typeof(s.key_takeaways)='array' THEN s.key_takeaways ELSE '[]'::jsonb END) p
 WHERE s.model_name='lecturer-focus' OR NOT EXISTS (SELECT 1 FROM summaries f WHERE f.session_id=s.session_id AND f.model_name='lecturer-focus')
UNION ALL SELECT 'Ghi chép bài giảng', coalesce(p->>'summary_vi',p->>'summary_en',p->>'explanation_vi',p->>'text_vi',p->>'term_vi',p#>>'{}'),
 coalesce(p->>'title',p->>'term_en',p->>'concept') FROM summaries s
 CROSS JOIN LATERAL jsonb_array_elements(s.lecture_structure || s.key_concepts || s.vocabulary || s.examples) p
UNION ALL SELECT 'Từ vựng', concat_ws(' — ',k.term_en,k.term_vi,k.explanation_vi,k.definition_en), k.term_en
 FROM domain_keywords k WHERE k.summary_id IN (SELECT summary_id FROM summaries)
 OR (k.summary_id IS NULL AND (k.class_id=:cid OR (k.class_id IS NULL AND k.course_id IN (SELECT course_id FROM owned))))
UNION ALL SELECT 'Hỏi đáp trên lớp', coalesce(nullif(a.answer_vi,''),a.answer_en),coalesce(q.original_text,g.group_title)
 FROM answers a JOIN question_groups g USING(group_id) JOIN sessions_in_class s USING(session_id)
 LEFT JOIN questions q ON q.question_id=g.representative_question_id AND q.session_id=s.session_id
UNION ALL SELECT 'Giảng viên trả lời bạn', coalesce(e.lecturer_response_vi,e.lecturer_response_en),m.message_text
 FROM chatbot_escalations e JOIN chatbot_conversations c USING(conversation_id) JOIN chatbot_messages m ON m.message_id=e.student_message_id
 WHERE c.class_id=:cid AND c.student_id=:uid AND e.status='ANSWERED'
UNION ALL SELECT 'Lịch học', concat_ws(' · ',cs.title,to_char(cs.start_time AT TIME ZONE 'Asia/Ho_Chi_Minh','DD/MM/YYYY HH24:MI'),cs.room_name),concat_ws(' ','lịch học phòng',cs.title)
 FROM class_schedules cs WHERE cs.class_id=:cid AND cs.status<>'CANCELLED'
UNION ALL SELECT 'Thông tin lớp',concat_ws(' · ',c.class_name,c.description,l.full_name),concat_ws(' ',c.class_name,'giảng viên') FROM owned c JOIN lecturers l USING(lecturer_id)
UNION ALL SELECT 'Ghi chú của bạn', n.content,n.title FROM student_notes n JOIN sessions_in_class s USING(session_id) WHERE n.student_id=:uid
"""

def words(value):
    value = unicodedata.normalize("NFD", value.casefold().replace("đ", "d"))
    value = "".join(ch for ch in value if not unicodedata.combining(ch))
    return re.findall(r"[a-z0-9]+", value)


def find_passage(question, rows):
    ignored = set("la gi cua co khong the nao cho toi minh ban xin hay giai thich duoc ve nhung cac mot trong va what is are how do does the a an of to please explain".split())
    query = set(words(question)) - ignored
    if not query:
        return None
    best_score, best = 0, None
    for row in rows:
        topic = set(words(row["topic"] or "")) - ignored
        for passage in re.split(r"\n+|(?<=[.!?])\s+", row["passage"] or ""):
            if not passage.strip():
                continue
            content = set(words(passage)) - ignored
            hits = query & (topic | content)
            if len(hits) < math.ceil(len(query) * .8):
                continue
            score = len(hits)/len(query) + len(query & topic)/max(len(topic),1) + len(query & content)/max(len(content),1)
            if score > best_score:
                best_score, best = score, (passage.strip(), row["source"])
    return best


def ask(body, message, language):
    if not body.get("classId"):
        reply = ("Chọn lớp học để đặt câu hỏi. Nếu chưa có lớp, hãy nhập mã lớp ở trang sinh viên."
                 if language=="vi" else "Select an enrolled class to ask a question. To join one, enter its class code on the student home page.")
        return jsonify(reply=reply, actions=[{"label":"Lớp của tôi" if language=="vi" else "My classes","href":"/sinhvien"}], suggestions=[])
    uid = current_student_id()
    try:
        cid = str(UUID(str(body.get("classId"))))
        conversation = str(UUID(str(body["requestId"]))) if body.get("requestId") else str(uuid4())
    except ValueError:
        return jsonify(message="Vui lòng chọn lớp học."), 400
    params = {"cid": cid, "uid":uid, "conversation":conversation, "message":message, "lang":language.upper()}
    lecturer = db.session.execute(text("""SELECT c.lecturer_id FROM classes c JOIN class_members m USING(class_id)
        WHERE c.class_id=:cid AND m.student_id=:uid AND c.status='ACTIVE' AND m.status='ACTIVE'"""),params).scalar()
    if not lecturer:
        abort(404)
    inserted = db.session.execute(text("""INSERT INTO chatbot_conversations(conversation_id,class_id,student_id,title)
      VALUES (:conversation,:cid,:uid,left(:message,255)) ON CONFLICT DO NOTHING RETURNING conversation_id"""),params).scalar()
    if not inserted:
        reply = db.session.execute(text("""SELECT b.message_text FROM chatbot_messages b JOIN chatbot_conversations c USING(conversation_id)
            WHERE c.conversation_id=:conversation AND c.student_id=:uid AND c.class_id=:cid AND b.sender_type='CHATBOT'
            AND EXISTS (SELECT 1 FROM chatbot_messages m WHERE m.conversation_id=c.conversation_id AND m.sender_type='STUDENT' AND m.message_text=:message)"""),params).scalar()
        if not reply:
            abort(409)
        return jsonify(reply=reply,actions=[],suggestions=[])
    index_course_files(cid)
    found = find_passage(message,db.session.execute(text(SOURCES),params).mappings())
    question_id = db.session.execute(text("""INSERT INTO chatbot_messages(conversation_id,sender_type,message_text,language)
        VALUES (:conversation,'STUDENT',:message,:lang) RETURNING message_id"""),params).scalar_one()
    if found:
        reply = found[0] + "\n\n" + ("Nguồn: " if language=="vi" else "Source: ") + found[1]
    else:
        reply = ("Mình chưa tìm thấy câu trả lời trong học liệu. Câu hỏi đã được gửi đến giảng viên. Bạn sẽ nhận được thông báo khi giảng viên trả lời."
                 if language=="vi" else "I could not find an answer in the course materials. Your question has been sent to your lecturer. You will be notified when they reply.")
        db.session.execute(text("""INSERT INTO chatbot_escalations(conversation_id,student_message_id,assigned_lecturer_id)
            VALUES (:conversation,:qid,:teacher)"""),dict(params,qid=question_id,teacher=lecturer))
    db.session.execute(text("""INSERT INTO chatbot_messages(conversation_id,sender_type,message_text,answer_status,language)
        VALUES (:conversation,'CHATBOT',:reply,:status,:lang)"""),dict(params,reply=reply,status="ANSWERED_FROM_MATERIAL" if found else "ESCALATED_TO_LECTURER"))
    db.session.commit()
    return jsonify(reply=reply,actions=[],suggestions=[])
