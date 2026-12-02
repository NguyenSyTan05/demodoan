from collections import defaultdict
from uuid import UUID

from flask import jsonify, request
from sqlalchemy import text

from auth_utils import LECTURER_ROLE, STUDENT_ROLES, current_role, role_required
from extensions import db
from lesson_notes import transcript_definitions
from routes.lesson_materials import materials_bp, accessible_sessions, session_or_404, VISIBLE_FILE
from user_lookup import current_student_id
from session_kick import kicked_by_student, kicked_response


@materials_bp.get("/keywords")
@role_required(*STUDENT_ROLES)
def keywords():
    sessions = [dict(s) for s in accessible_sessions()]
    params = {"ids": [s["id"] for s in sessions]}
    scope = "s.session_id = ANY(CAST(:ids AS uuid[]))"
    terms = defaultdict(dict)
    def add(sid, term, meaning, source, detail=None):
        if isinstance(term, str) and term.strip() and isinstance(meaning, str) and meaning.strip():
            terms[str(sid)].setdefault(term.strip().casefold(), dict(term=term.strip(), meaning=meaning,
                                            source=source, detail=detail or meaning))

    for row in db.session.execute(text(f"""SELECT s.session_id,k.* FROM sessions s JOIN classes c USING(class_id)
        JOIN domain_keywords k ON k.summary_id IN (SELECT summary_id FROM lesson_summaries ls WHERE ls.session_id=s.session_id)
          OR (k.summary_id IS NULL AND (k.class_id=c.class_id OR (k.class_id IS NULL AND k.course_id=c.course_id)))
        WHERE {scope} ORDER BY k.summary_id NULLS LAST,k.class_id NULLS LAST,k.created_at DESC"""), params).mappings():
        add(row["session_id"],row["term_en"],row["term_vi"] or row["explanation_vi"] or row["definition_en"],
            {"LECTURER":"Giảng viên","IMPORTED":"Từ điển học phần"}.get(row["source_type"],"Học liệu"),
            "\n".join(v for v in [row["explanation_vi"],row["definition_en"],row["example_text"]] if v))

    for sid, entries in db.session.execute(text(f"""SELECT s.session_id,ls.vocabulary FROM sessions s
        JOIN lesson_summaries ls USING(session_id) WHERE {scope} AND ls.generation_status='COMPLETED'
        ORDER BY ls.updated_at DESC"""),params):
        for e in entries or []:
            if isinstance(e,dict):
                add(sid,e.get("term_en") or e.get("term"),e.get("term_vi") or e.get("meaning") or e.get("explanation_vi"),
                    "Tóm tắt bài giảng",e.get("explanation_vi") or e.get("definition_en"))

    for sid, content in db.session.execute(text(f"""SELECT s.session_id,COALESCE(NULLIF(tt.translated_text,''),t.original_text)
        FROM sessions s JOIN transcripts t USING(session_id) LEFT JOIN transcript_translations tt
        ON tt.transcript_id=t.transcript_id AND tt.target_language='VI' LEFT JOIN lecture_files f ON f.file_id=t.file_id
        WHERE {scope} AND (t.file_id IS NULL OR ({VISIBLE_FILE})) ORDER BY s.session_id,t.chunk_index"""),params):
        for term, meaning in transcript_definitions(content):
            add(sid, term, meaning, "Lời giảng", content)
    for sid, number, content in db.session.execute(text(f"""SELECT s.session_id,sl.slide_number,sl.extracted_text
        FROM sessions s JOIN lecture_slides sl USING(session_id) LEFT JOIN lecture_files f ON f.file_id=sl.file_id
        WHERE {scope} AND (sl.file_id IS NULL OR ({VISIBLE_FILE})) ORDER BY s.session_id,sl.slide_number"""),params):
        for term, meaning in transcript_definitions(content):
            add(sid, term, meaning, f"Slide {number}", content)

    return jsonify(sessions=[dict(id=s["id"], title=s["title"], className=s["className"], classId=s["classId"],
                                  courseName=s["courseName"], courseId=s["courseId"] or s["classId"],
                                  terms=sorted(terms[s["id"]].values(),key=lambda t:t["term"].casefold())) for s in sessions])


@materials_bp.get("/sessions/<uuid:sid>/polls")
@role_required(LECTURER_ROLE,*STUDENT_ROLES)
def session_polls(sid):
    session_or_404(str(sid))
    uid = None if current_role()==LECTURER_ROLE else current_student_id()
    rows = db.session.execute(text("""SELECT q.quick_question_id::text AS id,q.question_text,
        s.status='LIVE' AND (q.closed_at IS NULL OR q.closed_at>now()) AND
        (q.time_limit_seconds IS NULL OR q.opened_at + q.time_limit_seconds * interval '1 second' > now()) AS active,
        o.option_id::text AS option_id,o.option_text, o.image_data IS NOT NULL AS has_image,
        r.selected_option_id::text AS selected
        FROM quick_questions q JOIN sessions s USING(session_id)
        JOIN quick_question_options o USING(quick_question_id)
        LEFT JOIN student_sessions ss ON ss.session_id=q.session_id AND ss.student_id=:uid
        LEFT JOIN quick_question_responses r ON r.quick_question_id=q.quick_question_id AND r.student_session_id=ss.student_session_id
        WHERE q.session_id=:sid AND q.is_published AND q.question_type IN ('MULTIPLE_CHOICE','TRUE_FALSE','POLL')
        AND (q.opened_at IS NULL OR q.opened_at<=now())
        ORDER BY q.created_at DESC,q.quick_question_id,o.option_order"""),dict(sid=str(sid),uid=uid)).mappings()
    polls={}
    for row in rows:
        item=polls.setdefault(row["id"],dict(id=row["id"],title=row["question_text"],active=row["active"],selected=row["selected"],options=[]))
        item["options"].append(dict(id=row["option_id"],text=row["option_text"],image=row["has_image"]))
    return jsonify(polls=list(polls.values()))


@materials_bp.get("/sessions/<uuid:sid>/poll-options/<uuid:oid>/image")
@role_required(LECTURER_ROLE,*STUDENT_ROLES)
def poll_image(sid,oid):
    from flask import Response, abort
    session_or_404(str(sid))
    row=db.session.execute(text("""SELECT o.image_data,o.image_mime_type FROM quick_question_options o
        JOIN quick_questions q USING(quick_question_id) WHERE q.session_id=:sid AND q.is_published
        AND (q.opened_at IS NULL OR q.opened_at<=now()) AND o.option_id=:oid AND o.image_data IS NOT NULL"""),dict(sid=str(sid),oid=str(oid))).first()
    if not row:
        abort(404)
    return Response(bytes(row[0]),mimetype=row[1])


@materials_bp.post("/sessions/<uuid:sid>/polls/<uuid:qid>/vote")
@role_required(*STUDENT_ROLES)
def vote(sid,qid):
    session_or_404(str(sid),lock=True)
    try:
        oid=str(UUID(str((request.get_json(silent=True) or {})["optionId"])))
    except (TypeError,KeyError,ValueError):
        return jsonify(message="Vui lòng chọn một đáp án."),400
    params=dict(sid=str(sid),qid=str(qid),oid=oid,uid=current_student_id())
    kicked,reason=kicked_by_student(str(sid),params["uid"])
    if kicked:
        return kicked_response(reason)
    valid=db.session.execute(text("""SELECT o.option_id FROM quick_questions q JOIN sessions s USING(session_id)
        JOIN quick_question_options o USING(quick_question_id) WHERE q.session_id=:sid AND q.quick_question_id=:qid
        AND o.option_id=:oid AND q.is_published AND s.status='LIVE' AND q.question_type IN ('MULTIPLE_CHOICE','TRUE_FALSE','POLL')
        AND (q.opened_at IS NULL OR q.opened_at<=now()) AND (q.closed_at IS NULL OR q.closed_at>now())
        AND (q.time_limit_seconds IS NULL OR q.opened_at+q.time_limit_seconds*interval '1 second'>now())
        FOR SHARE OF q"""),params).scalar()
    if not valid:
        return jsonify(message="Câu hỏi đã đóng hoặc lựa chọn không hợp lệ."),409
    ss=db.session.execute(text("""INSERT INTO student_sessions(session_id,student_id) VALUES(:sid,:uid)
        ON CONFLICT(session_id,student_id) DO UPDATE SET last_active_at=now() RETURNING student_session_id"""),params).scalar_one()
    db.session.execute(text("""INSERT INTO quick_question_responses(quick_question_id,student_session_id,selected_option_id,is_correct)
        SELECT :qid,:ss,o.option_id,CASE WHEN q.question_type='POLL' THEN NULL ELSE o.is_correct END
        FROM quick_question_options o JOIN quick_questions q USING(quick_question_id) WHERE o.option_id=:oid
        ON CONFLICT(quick_question_id,student_session_id) DO UPDATE SET selected_option_id=excluded.selected_option_id,
        is_correct=excluded.is_correct,submitted_at=now()"""),dict(params,ss=ss))
    db.session.commit()
    return jsonify(selected=oid)
