"""Wake the student's open browsers after the durable answer commits."""
import os
import time
from urllib.error import URLError
from urllib.request import Request, urlopen

import jwt
from flask import current_app


def publish_reply(email, escalation_id):
    receipt = jwt.encode({"sub": email.casefold(), "aud": "chat-reply-notice",
                          "id": escalation_id, "exp": int(time.time()) + 30},
                         current_app.config["SECRET_KEY"], algorithm="HS256")
    origin = os.getenv("REALTIME_SERVICE_URL", "http://127.0.0.1:8000").rstrip("/")
    try:
        with urlopen(Request(origin + "/internal/chat-replies", data=b"",
                             headers={"Authorization": "Bearer " + receipt}), timeout=2):
            pass
    except (URLError, OSError, ValueError):
        current_app.logger.warning("Realtime reply notice unavailable; answer is in the student's inbox")
