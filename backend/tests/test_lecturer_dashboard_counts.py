"""Dashboard counts unique students across enrolled members and class rosters."""

from sqlalchemy import text

from extensions import db
from routes.giangvien.dashboard import _overview_sql


def test_dashboard_counts_roster_and_members_once_per_student(app):
    with app.app_context():
        try:
            db.session.execute(text("CREATE TABLE questions (question_id TEXT, session_id TEXT)"))
            db.session.execute(text("CREATE TABLE question_groups (group_id TEXT, session_id TEXT)"))
            db.session.execute(text("CREATE TABLE class_roster_students (class_id TEXT, student_code TEXT)"))
            db.session.execute(text("INSERT INTO classes VALUES ('c1', 1, 'C1', 'One', 'ACTIVE'), ('c2', 1, 'C2', 'Two', 'ACTIVE'), ('c3', 1, 'C3', 'Archived', 'ARCHIVED'), ('c4', 2, 'C4', 'Other lecturer', 'ACTIVE')"))
            db.session.execute(text("UPDATE students SET student_code = '12345678901' WHERE student_id = 1"))
            db.session.execute(text("INSERT INTO students (student_id, full_name, email, is_active, student_code) VALUES (3, 'Other', 'other@example.com', 1, NULL)"))
            db.session.execute(text("INSERT INTO class_members (class_id, student_id, status) VALUES ('c1', 1, 'ACTIVE'), ('c2', 1, 'ACTIVE'), ('c2', 3, 'ACTIVE'), ('c1', 2, 'REMOVED')"))
            db.session.execute(text("INSERT INTO class_roster_students VALUES ('c1', '12345678901'), ('c1', '98765432100'), ('c2', '98765432100'), ('c3', '11111111111'), ('c4', '22222222222')"))
            result = db.session.execute(_overview_sql(True), {"lecturer_id": 1}).mappings().one()
            assert result["total_classes"] == 2
            assert result["total_students"] == 3
            # An installation without the optional roster table still counts members.
            result_without_roster = db.session.execute(_overview_sql(False), {"lecturer_id": 1}).mappings().one()
            assert result_without_roster["total_students"] == 2
        finally:
            db.session.rollback()
            for table in ("questions", "question_groups", "class_roster_students"):
                db.session.execute(text(f"DROP TABLE IF EXISTS {table}"))
            db.session.commit()
