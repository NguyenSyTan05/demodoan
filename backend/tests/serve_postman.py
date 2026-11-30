"""Run the real Flask routes on an isolated fixture DB for the Postman collection."""
from sqlalchemy import text

from conftest import app
from extensions import db


if __name__ == "__main__":
    fixture = app.__wrapped__()
    server = next(fixture)
    try:
        db.session.execute(text("INSERT INTO classes VALUES ('demo', 1, 'DEMO', 'QA Class', 'ACTIVE')"))
        db.session.execute(text("INSERT INTO class_members (class_id, student_id) VALUES ('demo', 1)"))
        db.session.execute(text(
            "INSERT INTO sessions (session_id, class_id, status, join_code) "
            "VALUES ('00000000-0000-4000-8000-000000000002', 'demo', 'ENDED', 'DEMO-CLOSED')"
        ))
        db.session.commit()
        server.run(host="127.0.0.1", port=5501, threaded=False, use_reloader=False)
    finally:
        fixture.close()
