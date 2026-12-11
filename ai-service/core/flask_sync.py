"""
flask_sync.py (core)
=====================
[CUSTOM] Lưu bền dữ liệu phòng học (câu hỏi, trả lời, phụ đề + bản dịch) vào PostgreSQL THÔNG QUA Flask.

- ai-service KHÔNG có DATABASE_URL; Flask là nơi duy nhất ghi DB. ai-service gọi endpoint nội bộ
  `{FLASK_API_URL}/internal/...` (backend/routes/internal_sync.py) bằng JWT ngắn hạn (5 phút) tự ký:
  cùng SECRET_KEY với Flask, claim role="service", type="internal" — không thêm bí mật mới.
- RAM (các *Store, Room) vẫn là nguồn phục vụ realtime. Ghi DB chạy NỀN: `submit()` chỉ đặt thao tác
  vào hàng đợi có giới hạn (đầy -> bỏ + log; Q&A có hàng đợi riêng, ưu tiên hơn phụ đề), một worker gửi lần lượt theo thứ tự (câu hỏi trước câu trả lời),
  thử lại vài lần khi Flask lỗi mạng/5xx, bỏ khi 4xx. Mọi thao tác idempotent phía Flask nên gửi lại an toàn.
  Flask chết không bao giờ làm hỏng luồng realtime.
- Nạp lại (hydrate): lần đầu một phòng được truy cập sau khi khởi động, kéo dữ liệu đã lưu từ Flask
  về RAM (`hydrate_qa`, `hydrate_room`). Flask không trả lời -> bỏ qua, thử lại sau một khoảng nghỉ.

Biến môi trường: AI_PERSIST_MODE = "on" (mặc định) | "off"; cần SECRET_KEY >= 32 ký tự (đã có cho xác thực),
FLASK_API_URL. Thiếu khoá -> tự tắt và log cảnh báo.
"""

from __future__ import annotations

import asyncio
import logging
import os
import time
import uuid
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import quote

import jwt

try:  # giống core/auth.py: starlette mới dùng httpx2 (cùng API với httpx)
    import httpx2 as httpx
except ImportError:  # pragma: no cover
    import httpx  # type: ignore[no-redef]

logger = logging.getLogger("classbridge.flask_sync")

SERVICE_TOKEN_TTL_S = 300
SERVICE_TOKEN_REFRESH_S = 60  # đổi token khi còn dưới ngần này giây
MIN_SECRET_LEN = 32
QUEUE_SIZE = 1000  # hàng đợi Q&A (câu hỏi/trả lời)
TRANSCRIPT_QUEUE_SIZE = 300  # hàng đợi phụ đề riêng: ~60 câu/phút nên 300 ≈ 5 phút
DROP_LOG_EVERY_S = 10.0  # log cảnh báo bỏ phụ đề tối đa chừng này giây một lần
REQUEST_TIMEOUT_S = 5.0
HYDRATE_TIMEOUT_S = 3.0
MAX_ATTEMPTS = 3  # Q&A
TRANSCRIPT_MAX_ATTEMPTS = 2  # phụ đề: thử lại tối đa 1 lần để không giữ worker lâu
BACKOFF_S = (0.5, 1.0)  # nghỉ giữa các lần thử (lần cuối không nghỉ)
HYDRATE_RETRY_AFTER_S = 30.0  # Flask lỗi -> chừng này giây sau mới thử nạp lại
SKIP_SESSION_S = 300.0  # Flask báo phiên không có/đã đóng -> bỏ qua ghi phụ đề của phiên đó chừng này giây
SHUTDOWN_DRAIN_S = 5.0


def is_uuid(value: str) -> bool:
    try:
        uuid.UUID(value)
    except (ValueError, TypeError, AttributeError):
        return False
    return True


@dataclass
class _Op:
    kind: str  # question | answer | transcript (để gom nhóm log / bỏ qua theo phiên)
    session: str
    method: str
    path: str
    json: dict | None = None


@dataclass
class FlaskSync:
    base_url: str
    secret: str
    enabled: bool = True
    transport: Any = None  # chỉ test: httpx MockTransport
    queue_size: int = QUEUE_SIZE
    transcript_queue_size: int = TRANSCRIPT_QUEUE_SIZE
    backoff: tuple = BACKOFF_S
    dropped: int = 0
    failed: int = 0
    sent: int = 0
    _queue: asyncio.Queue | None = field(default=None, repr=False)  # hàng đợi Q&A (ưu tiên, FIFO)
    _tqueue: asyncio.Queue | None = field(default=None, repr=False)  # hàng đợi phụ đề
    _wake: asyncio.Event | None = field(default=None, repr=False)
    _drop_log_at: float = field(default=0.0, repr=False)
    _drop_log_suppressed: int = field(default=0, repr=False)
    _worker: asyncio.Task | None = field(default=None, repr=False)
    _client: Any = field(default=None, repr=False)
    _token: str = field(default="", repr=False)
    _token_exp: float = field(default=0.0, repr=False)
    _skip: dict = field(default_factory=dict, repr=False)  # (kind, session) -> hết hạn lúc (monotonic)
    _hydrate_failed_at: dict = field(default_factory=dict, repr=False)
    _locks: dict = field(default_factory=dict, repr=False)

    # ------------------------------------------------------------------
    @classmethod
    def from_env(cls, *, secret: str | None = None, base_url: str | None = None, **kwargs) -> "FlaskSync":
        mode = os.getenv("AI_PERSIST_MODE", "on").strip().lower() or "on"
        secret = os.getenv("SECRET_KEY", "") if secret is None else secret
        base_url = (base_url or os.getenv("FLASK_API_URL", "http://127.0.0.1:5000")).strip().rstrip("/")
        enabled = mode != "off"
        if mode not in ("on", "off"):
            raise RuntimeError(f"AI_PERSIST_MODE không hợp lệ: {mode!r} (chỉ nhận 'on' hoặc 'off')")
        if enabled and len(secret) < MIN_SECRET_LEN:
            logger.warning(
                "Lưu DB qua Flask bị TẮT: SECRET_KEY thiếu hoặc ngắn hơn %d ký tự (ký token service cần khoá của Flask).",
                MIN_SECRET_LEN,
            )
            enabled = False
        if not enabled:
            logger.info("Lưu bền qua Flask: tắt (dữ liệu phòng chỉ nằm trong RAM)")
        return cls(base_url=base_url, secret=secret, enabled=enabled, **kwargs)

    # ------------------------------------------------------------------
    def service_token(self) -> str:
        now = time.time()
        if not self._token or self._token_exp - now < SERVICE_TOKEN_REFRESH_S:
            self._token_exp = now + SERVICE_TOKEN_TTL_S
            self._token = jwt.encode(
                {
                    "sub": "ai-service", "role": "service", "type": "internal",
                    "jti": str(uuid.uuid4()), "iat": int(now), "nbf": int(now), "exp": int(self._token_exp),
                },
                self.secret,
                algorithm="HS256",
            )
        return self._token

    def _headers(self) -> dict:
        return {"Authorization": f"Bearer {self.service_token()}"}

    def _new_client(self):
        kwargs: dict[str, Any] = {"timeout": REQUEST_TIMEOUT_S}
        if self.transport is not None:
            kwargs["transport"] = self.transport
        return httpx.AsyncClient(**kwargs)

    # ------------------------------------------------------------------
    async def start(self) -> None:
        if not self.enabled or self._worker is not None:
            return
        self._queue = asyncio.Queue(maxsize=self.queue_size)
        self._tqueue = asyncio.Queue(maxsize=self.transcript_queue_size)
        self._wake = asyncio.Event()
        self._client = self._new_client()
        self._worker = asyncio.create_task(self._run(), name="flask-sync-worker")

    async def stop(self, drain_timeout: float = SHUTDOWN_DRAIN_S) -> None:
        if self._worker is None:
            return
        try:
            # worker luôn lấy Q&A trước phụ đề nên Q&A được xả trước
            await asyncio.wait_for(self._join_all(), timeout=drain_timeout)
        except asyncio.TimeoutError:
            logger.warning("Tắt dịch vụ: còn %d thao tác ghi DB chưa gửi, bỏ.", self._pending())
        self._worker.cancel()
        try:
            await self._worker
        except (asyncio.CancelledError, Exception):
            pass
        self._worker = None
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    async def flush(self, timeout: float = 5.0) -> None:
        """Chờ hàng đợi gửi hết (dùng trong test / lúc tắt)."""
        await asyncio.wait_for(self._join_all(), timeout=timeout)

    async def _join_all(self) -> None:
        for q in (self._queue, self._tqueue):
            if q is not None:
                await q.join()

    def _pending(self) -> int:
        return sum(q.qsize() for q in (self._queue, self._tqueue) if q is not None)

    # ------------------------------------------------------------------
    def submit(self, kind: str, session: str, method: str, path: str, json: dict | None = None) -> bool:
        """Đặt một thao tác ghi DB vào hàng đợi — KHÔNG chặn, không bao giờ ném lỗi. True nếu đã xếp hàng."""
        if not self.enabled or self._queue is None or not is_uuid(session):
            return False
        expires = self._skip.get((kind, session))
        if expires is not None:
            if expires > time.monotonic():
                return False
            del self._skip[(kind, session)]
        op = _Op(kind, session, method, path, json)
        if kind == "transcript":
            if self._tqueue is None:
                self._tqueue = asyncio.Queue(maxsize=self.transcript_queue_size)
            if self._tqueue.full():
                # Đầy: bỏ phụ đề CŨ NHẤT — phụ đề mới còn giá trị hơn với người xem, cái cũ đã trễ; Q&A không bị ảnh hưởng.
                try:
                    self._tqueue.get_nowait()
                    self._tqueue.task_done()
                except asyncio.QueueEmpty:
                    pass
                self.dropped += 1
                self._warn_dropped(session)
            target = self._tqueue
        else:
            target = self._queue
        try:
            target.put_nowait(op)
        except asyncio.QueueFull:
            self.dropped += 1
            logger.warning("Hàng đợi ghi DB (Q&A) đầy (%d) — bỏ thao tác %s của phiên %s", self.queue_size, kind, session)
            return False
        if self._wake is not None:
            self._wake.set()
        return True

    def _warn_dropped(self, session: str) -> None:
        now = time.monotonic()
        if now - self._drop_log_at >= DROP_LOG_EVERY_S:
            logger.warning(
                "Hàng đợi phụ đề đầy (%d) — bỏ phụ đề cũ nhất (phiên %s; %d lần bỏ gần đây chưa log, tổng %d)",
                self.transcript_queue_size, session, self._drop_log_suppressed, self.dropped,
            )
            self._drop_log_at = now
            self._drop_log_suppressed = 0
        else:
            self._drop_log_suppressed += 1

    def session_path(self, session: str, suffix: str) -> str:
        return f"/internal/sessions/{quote(session, safe='')}/{suffix}"

    # --- ghi (hàng đợi) -------------------------------------------------
    def save_question(self, session: str, client_id: str, text: str, timestamp: str, email: str, role: str) -> bool:
        return self.submit(
            "question", session, "POST", self.session_path(session, "questions"),
            {"client_id": client_id, "text": text, "timestamp": timestamp, "author_email": email, "author_role": role},
        )

    async def persist_question(self, session: str, client_id: str, text: str, timestamp: str, email: str) -> bool:
        """Wait for Flask to confirm the write for the student Chat composer."""
        if not self.enabled or self._client is None or not is_uuid(session):
            return False
        try:
            response = await self._client.post(
                self.base_url + self.session_path(session, "questions"),
                json={"client_id": client_id, "text": text, "timestamp": timestamp,
                      "author_email": email, "author_role": "student", "confirm": True},
                headers=self._headers(),
            )
            if not response.is_success:
                return False
            body = response.json()
            return isinstance(body, dict) and body.get("persisted") is True
        except (httpx.HTTPError, ValueError):
            return False

    def delete_question(self, session: str, client_id: str) -> bool:
        return self.submit(
            "question", session, "DELETE", self.session_path(session, f"questions/{quote(client_id, safe='')}")
        )

    def save_answer(
        self, session: str, rep_id: str, rep_text: str, total_count: int, answer_text: str,
        question_ids: list[str] | None = None,
    ) -> bool:
        payload: dict[str, object] = {
            "representative_text": rep_text, "total_count": total_count, "answer_text": answer_text,
        }
        if question_ids:
            payload["question_ids"] = question_ids
        return self.submit(
            "answer", session, "PUT", self.session_path(session, f"answers/{quote(rep_id, safe='')}"),
            payload,
        )

    def delete_answer(self, session: str, rep_id: str) -> bool:
        return self.submit(
            "answer", session, "DELETE", self.session_path(session, f"answers/{quote(rep_id, safe='')}")
        )

    def save_transcript(self, session: str, payload: dict) -> bool:
        return self.submit("transcript", session, "POST", self.session_path(session, "transcripts"), payload)

    # Tóm tắt + ghi chú sinh viên -> lesson_summaries / lesson_summary_versions / student_notes (tài liệu C1SE.38).
    def save_summary(self, session: str, record: dict) -> bool:
        return self.submit("summary", session, "PUT", self.session_path(session, "summary"), {"summary": record})

    def save_note(self, session: str, note_id: str, payload: dict) -> bool:
        return self.submit("note", session, "PUT", self.session_path(session, f"notes/{quote(note_id, safe='')}"), payload)

    def delete_note(self, session: str, note_id: str, owner_email: str) -> bool:
        return self.submit(
            "note", session, "DELETE", self.session_path(session, f"notes/{quote(note_id, safe='')}"),
            {"owner_email": owner_email},
        )

    async def load_summary(self, session: str) -> dict | None:
        """{summary, notes} đã lưu trong DB; {} nếu Flask không có phiên; None nếu tắt lưu bền hoặc Flask lỗi."""
        if not self.enabled or not is_uuid(session):
            return None
        return await self._get(self.session_path(session, "summary"))

    # --- worker ---------------------------------------------------------
    async def _run(self) -> None:
        assert self._queue is not None and self._tqueue is not None and self._wake is not None
        while True:
            # Q&A luôn trước phụ đề; trong mỗi nhóm giữ FIFO (câu hỏi trước câu trả lời, DELETE sau POST/PUT)
            queue = self._queue if not self._queue.empty() else self._tqueue
            if queue.empty():
                self._wake.clear()
                if self._queue.empty() and self._tqueue.empty():
                    await self._wake.wait()
                continue
            op = queue.get_nowait()
            try:
                await self._deliver(op)
            except asyncio.CancelledError:
                raise
            except Exception:
                self.failed += 1
                logger.exception("Lỗi không lường trước khi ghi DB (%s, phiên %s)", op.kind, op.session)
            finally:
                queue.task_done()

    async def _deliver(self, op: _Op) -> None:
        max_attempts = TRANSCRIPT_MAX_ATTEMPTS if op.kind == "transcript" else MAX_ATTEMPTS
        for attempt in range(1, max_attempts + 1):
            try:
                response = await self._client.request(op.method, self.base_url + op.path, json=op.json, headers=self._headers())
            except httpx.HTTPError as exc:
                reason = f"{type(exc).__name__}: {exc}"
            else:
                status = response.status_code
                if status < 300:
                    self.sent += 1
                    return
                if status < 500:
                    # 4xx: gửi lại cũng vô ích. 404/409 ở phụ đề = phiên không có/đã đóng -> tạm ngừng ghi phiên này.
                    if op.kind == "transcript" and (status == 404 or (status == 409 and self._reason(response) != "chunk_conflict")):
                        self._skip[(op.kind, op.session)] = time.monotonic() + SKIP_SESSION_S
                    log = logger.info if status == 404 and op.method == "DELETE" else logger.warning
                    log("Flask từ chối ghi %s của phiên %s (HTTP %s) — bỏ", op.kind, op.session, status)
                    self.failed += 1
                    return
                reason = f"HTTP {status}"
            if attempt < max_attempts:
                await asyncio.sleep(self.backoff[min(attempt - 1, len(self.backoff) - 1)])
            else:
                self.failed += 1
                logger.error("Ghi %s của phiên %s thất bại sau %d lần (%s) — bỏ", op.kind, op.session, attempt, reason)

    @staticmethod
    def _reason(response) -> str:
        try:
            body = response.json()
            return str(body.get("code", "")) if isinstance(body, dict) else ""
        except ValueError:
            return ""

    # --- đọc (nạp lại RAM) ---------------------------------------------
    async def _get(self, path: str, params: dict | None = None) -> dict | None:
        """GET một lần, timeout ngắn. None nếu Flask lỗi/không trả JSON; {} nếu 404 (không có gì để nạp)."""
        try:
            async with httpx.AsyncClient(
                timeout=HYDRATE_TIMEOUT_S, **({"transport": self.transport} if self.transport is not None else {})
            ) as client:
                response = await client.get(self.base_url + path, params=params, headers=self._headers())
        except httpx.HTTPError as exc:
            logger.warning("Không nạp được dữ liệu phòng từ Flask (%s): %s", path, exc)
            return None
        if response.status_code == 404:
            return {}
        if response.status_code != 200:
            logger.warning("Flask trả HTTP %s khi nạp dữ liệu phòng (%s)", response.status_code, path)
            return None
        try:
            body = response.json()
        except ValueError:
            return None
        return body if isinstance(body, dict) else None

    def _lock(self, key: tuple) -> asyncio.Lock:
        lock = self._locks.get(key)
        if lock is None:
            if len(self._locks) > 1000:  # chặn phình bộ nhớ; khoá không dùng sẽ tạo lại
                self._locks.clear()
            lock = self._locks[key] = asyncio.Lock()
        return lock

    def _may_try_hydrate(self, key: tuple) -> bool:
        failed_at = self._hydrate_failed_at.get(key)
        return failed_at is None or time.monotonic() - failed_at >= HYDRATE_RETRY_AFTER_S

    async def question_authors(self, session: str, with_email: bool = False) -> dict:
        """{id câu hỏi: {name[, email]}} từ Flask. with_email chỉ để kiểm quyền sở hữu trong ai-service, KHÔNG trả ra ngoài.
        Rỗng nếu tắt lưu bền / Flask lỗi."""
        if not self.enabled or not is_uuid(session):
            return {}
        body = await self._get(
            self.session_path(session, "question-authors"), {"include": "email"} if with_email else None
        )
        authors = body.get("authors") if isinstance(body, dict) else None
        return authors if isinstance(authors, dict) else {}

    async def hydrate_qa(self, session: str, questions, answers) -> None:
        """Nạp câu hỏi + trả lời đã lưu vào hai store (chỉ thêm cái chưa có trong RAM). Mỗi store chỉ nạp một lần."""
        if not self.enabled or not is_uuid(session):
            return
        if getattr(questions, "_hydrated", False) and getattr(answers, "_hydrated", False):
            return
        key = ("qa", session)
        async with self._lock(key):
            if getattr(questions, "_hydrated", False) and getattr(answers, "_hydrated", False):
                return
            if not self._may_try_hydrate(key):
                return
            data = await self._get(self.session_path(session, "qa"))
            if data is None:
                self._hydrate_failed_at[key] = time.monotonic()
                return
            self._hydrate_failed_at.pop(key, None)
            from modules.qa.answer_store import AnswerRecord
            from modules.qa.question_store import QuestionRecord

            have_q = {r.id for r in questions.list_all()}
            raw_questions = data.get("questions")
            raw_answers = data.get("answers")
            if not isinstance(raw_questions, list):
                raw_questions = []
            if not isinstance(raw_answers, list):
                raw_answers = []
            for item in raw_questions:
                try:
                    if item["id"] not in have_q:
                        questions.add(QuestionRecord(id=item["id"], text=item["text"], timestamp=item["timestamp"]))
                except (KeyError, TypeError, AttributeError):
                    logger.warning("Bỏ qua câu hỏi hỏng khi nạp lại phiên %s", session)
            have_a = {r.representative_id for r in answers.list_all()}
            for item in raw_answers:
                try:
                    if item["representative_id"] not in have_a:
                        answers.upsert(AnswerRecord(
                            representative_id=item["representative_id"],
                            representative_text=item["representative_text"],
                            total_count=int(item["total_count"]),
                            answer_text=item["answer_text"],
                            answered_at=item["answered_at"],
                        ))
                except (KeyError, TypeError, ValueError, AttributeError):
                    logger.warning("Bỏ qua câu trả lời hỏng khi nạp lại phiên %s", session)
            questions._hydrated = True  # type: ignore[attr-defined]
            answers._hydrated = True  # type: ignore[attr-defined]
            logger.info("Đã nạp lại phiên %s: %d câu hỏi, %d câu trả lời", session, len(raw_questions), len(raw_answers))

    async def hydrate_room(self, room, history_limit: int) -> None:
        """Nạp seq (chunk_index lớn nhất), giờ bắt đầu phiên và lịch sử phụ đề gần nhất vào Room."""
        if not self.enabled or not is_uuid(room.session) or room.hydrated:
            return
        key = ("room", room.session)
        async with self._lock(key):
            if room.hydrated or not self._may_try_hydrate(key):
                return
            data = await self._get(self.session_path(room.session, "transcripts"), {"limit": history_limit})
            if data is None:
                self._hydrate_failed_at[key] = time.monotonic()
                return
            self._hydrate_failed_at.pop(key, None)
            room.hydrated = True
            max_chunk = data.get("max_chunk_index")
            if isinstance(max_chunk, int) and max_chunk > room.seq:
                room.seq = max_chunk  # segment_id/chunk_index tiếp tục sau số đã lưu, không đụng UNIQUE
            if hasattr(room, "persist_floor"):
                # Từ segment_id kế tiếp: chunk_index = segment_id; câu phát trước mốc này được cấp số mới khi ghi bù
                room.persist_floor = room.seq + 1
            started = data.get("session_started_at")
            if room.t0 is None and isinstance(started, (int, float)):
                room.t0 = float(started)
            if not room.history:
                items = data.get("items")
                for item in items if isinstance(items, list) else []:
                    try:
                        room.history.append({
                            "type": "result", "segment_id": item["chunk_index"],
                            "original_text": item["original_text"], "translated_text": item.get("translated_text", ""),
                            "source_lang": item["source_lang"], "target_lang": item["target_lang"],
                            "stt_sec": 0.0, "duration_sec": 0.0,
                            "timestamp": str(item.get("created_at") or "")[11:19],
                        })
                    except (KeyError, TypeError, AttributeError):
                        continue
