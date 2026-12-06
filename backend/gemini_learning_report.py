"""Show Gemini learning usage from the backend database without prompts or credentials."""
import argparse
import os

from sqlalchemy import text

from app import app
from extensions import db

PERIOD = """
    FROM gemini_learning_requests
    WHERE project_scope=:project AND started_at>=
        date_trunc('day',clock_timestamp() AT TIME ZONE 'America/Los_Angeles') AT TIME ZONE 'America/Los_Angeles'
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project",default=os.getenv("GEMINI_PROJECT_SCOPE"))
    args = parser.parse_args()
    if not args.project:
        parser.error("Set GEMINI_PROJECT_SCOPE or pass --project.")
    with app.app_context():
        used = db.session.execute(text("SELECT count(*)"+PERIOD),dict(project=args.project)).scalar_one()
        rpm,tpm = db.session.execute(text("""
            SELECT count(*),coalesce(sum(coalesce(input_tokens,reserved_input)),0)
            FROM gemini_learning_requests
            WHERE project_scope=:project AND started_at>clock_timestamp()-interval '60 seconds'
        """),dict(project=args.project)).one()
        day_limit = min(int(os.getenv("GEMINI_RPD","400")),400)
        minute_limit = min(int(os.getenv("GEMINI_RPM","12")),12)
        token_limit = min(int(os.getenv("GEMINI_TPM","200000")),200000)
        print(f"Pacific day: {used}/{day_limit}; remaining={max(0,day_limit-used)}")
        print(f"Last 60s: calls {rpm}/{minute_limit}; input tokens (used/reserved) {tpm}/{token_limit}")
        rows = db.session.execute(text("""
            SELECT model,feature,class_id,session_id,count(*) AS requests,
                count(*) FILTER (WHERE state='complete') AS completed,
                count(input_tokens) AS requests_with_usage,
                coalesce(sum(input_tokens),0) AS input,coalesce(sum(output_tokens),0) AS output,
                coalesce(sum(thinking_tokens),0) AS thinking,coalesce(sum(total_tokens),0) AS total
        """+PERIOD+" GROUP BY model,feature,class_id,session_id ORDER BY model,feature"),
            dict(project=args.project)).mappings()
        for row in rows:
            print(dict(row))


if __name__=="__main__":
    main()
