"""
rooms.py (modules/live_translate)
===================================
Phòng dịch trực tiếp theo PHIÊN HỌC: giảng viên gửi âm thanh, mọi sinh viên cùng
`session` nhận phụ đề song song (asyncio.gather) không chặn nhau.
"""

from __future__ import annotations

import asyncio
import logging
import math
import time
import uuid
from collections import OrderedDict, deque
from dataclasses import dataclass, field
from typing import Any

from fastapi import WebSocket

logger = logging.getLogger("classbridge.rooms")

HISTORY_LIMIT = 50
PENDING_PERSIST_LIMIT = 500  # phụ đề chờ ghi DB khi Flask chưa nạp được phòng
MAX_ROOMS = 200
SEND_TIMEOUT_SECONDS = 2.5


@dataclass
class _Subscriber:
    websocket: WebSocket
    progressive: bool
    # Một socket chỉ gửi một tin tại một thời điểm (phát chung, cảnh báo, pong... không chồng nhau).
    send_lock: asyncio.Lock = field(default_factory=asyncio.Lock)


@dataclass
class Room:
    session: str
    subscribers: list[_Subscriber] = field(default_factory=list)
    history: deque = field(default_factory=lambda: deque(maxlen=HISTORY_LIMIT))
    seq: int = 0
    # "Đời" của phòng trong RAM: đổi khi ai-service khởi động lại hoặc phòng bị dọn khỏi RAM. segment_id chỉ duy nhất
    # trong một đời; máy khách thấy epoch đổi thì không trộn câu mới với câu cũ cùng số.
    epoch: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    t0: float | None = None
    hydrated: bool = False
    order_lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    # Phụ đề phát ra khi phòng CHƯA hydrate (Flask lỗi): giữ lại để ghi bù khi Flask hồi phục
    pending_persist: deque = field(default_factory=lambda: deque(maxlen=PENDING_PERSIST_LIMIT))
    # segment_id đầu tiên phát ra SAU khi hydrate: từ số này trở đi chunk_index = segment_id (lịch sử nạp lại
    # sau restart dùng segment_id = chunk_index nên phải trùng). Câu phát trước đó (Flask lỗi) được cấp số mới khi ghi bù.
    persist_floor: int | None = None
    # Tác vụ nền tự thử nạp phòng + ghi bù khi còn câu trong pending_persist (không đợi câu nói mới)
    persist_retry: Any = None

    def next_segment_id(self) -> int:
        self.seq += 1
        return self.seq

    def queue_pending_persist(self, item: Any) -> None:
        if len(self.pending_persist) == self.pending_persist.maxlen:
            logger.warning("Hàng đợi ghi bù phụ đề phòng %s đầy (%d), bỏ câu cũ nhất", self.session, self.pending_persist.maxlen)
        self.pending_persist.append(item)


class RoomRegistry:
    def __init__(self, max_rooms: int = MAX_ROOMS) -> None:
        self._rooms: "OrderedDict[str, Room]" = OrderedDict()
        self._max = max_rooms
        self.audio_queue_dropped_total = 0
        self._audio_queue_drops_since_log = 0
        self._last_audio_queue_drop_log = 0.0
        self.stt_attempts_total = 0
        self.stt_accepted_total = 0
        self._stt_latency_ms: deque[float] = deque(maxlen=1_000)
        # WhisperEngine already serializes its model; acquire asynchronously so
        # other rooms do not occupy executor threads while waiting for that lock.
        self.transcription_slots = asyncio.Semaphore(1)
        self.translation_slots = asyncio.Semaphore(1)

    def record_audio_queue_drop(self) -> int:
        """Record a lost live-caption utterance and rate-limit overload warnings."""
        self.audio_queue_dropped_total += 1
        self._audio_queue_drops_since_log += 1
        now = time.monotonic()
        if self._last_audio_queue_drop_log == 0.0 or now - self._last_audio_queue_drop_log >= 30.0:
            logger.warning(
                "Live STT queue is full; dropped %d utterance(s) in the last interval "
                "(process total=%d)",
                self._audio_queue_drops_since_log,
                self.audio_queue_dropped_total,
            )
            self._audio_queue_drops_since_log = 0
            self._last_audio_queue_drop_log = now
        return self.audio_queue_dropped_total

    def record_stt_attempt(self, latency_ms: float, accepted: bool) -> None:
        self.stt_attempts_total += 1
        if accepted:
            self.stt_accepted_total += 1
        self._stt_latency_ms.append(max(0.0, float(latency_ms)))

    def metrics_snapshot(self) -> dict[str, int]:
        """Small process-local snapshot; deliberately omits room/session identifiers."""
        active_rooms = [room for room in self._rooms.values() if room.subscribers]
        latencies = sorted(self._stt_latency_ms)

        def percentile(value: float) -> float:
            if not latencies:
                return 0.0
            index = min(len(latencies) - 1, max(0, math.ceil(value * len(latencies)) - 1))
            return round(latencies[index], 2)

        return {
            "active_rooms": len(active_rooms),
            "connected_websockets": sum(len(room.subscribers) for room in active_rooms),
            "audio_queue_dropped_total": self.audio_queue_dropped_total,
            "stt_attempts_total": self.stt_attempts_total,
            "stt_accepted_total": self.stt_accepted_total,
            "stt_latency_ms": {
                "p50": percentile(0.50),
                "p95": percentile(0.95),
                "p99": percentile(0.99),
            },
        }

    def room(self, session: str) -> Room:
        room = self._rooms.get(session)
        if room is None:
            room = Room(session)
            self._rooms[session] = room
            while len(self._rooms) > self._max:
                victim = next((k for k, r in self._rooms.items() if not r.subscribers and k != session), None)
                if victim is None:
                    break
                del self._rooms[victim]
        else:
            self._rooms.move_to_end(session)
        return room

    def join(self, session: str, websocket: WebSocket, progressive: bool) -> Room:
        room = self.room(session)
        room.subscribers.append(_Subscriber(websocket, progressive))
        return room

    def leave(self, session: str, websocket: WebSocket) -> None:
        room = self._rooms.get(session)
        if room:
            room.subscribers = [s for s in room.subscribers if s.websocket is not websocket]

    def viewer_count(self, session: str) -> int:
        room = self._rooms.get(session)
        return len(room.subscribers) if room else 0

    async def send_to(self, session: str, websocket: WebSocket, message: dict[str, Any], *, strict: bool = False) -> None:
        """Gửi riêng cho một kết nối, xếp hàng sau các tin đang gửi tới cùng socket.
        strict=False (cảnh báo nền): có giới hạn thời gian, lỗi thì rời phòng như phát chung.
        strict=True (pong, lịch sử, đổi ngôn ngữ trong vòng nhận): lỗi được ném ra cho vòng nhận xử lý."""
        room = self._rooms.get(session)
        sub = next((s for s in room.subscribers if s.websocket is websocket), None) if room else None
        if sub is None:
            if strict:
                await websocket.send_json(message)
            return
        if strict:
            await self._deliver(sub, message)
        else:
            await self._send(room, sub, message)

    @staticmethod
    async def _deliver(subscriber: _Subscriber, message: dict[str, Any]) -> None:
        async with subscriber.send_lock:
            await subscriber.websocket.send_json(message)

    # ------------------------------------------------------------------
    async def _send(self, room: Room, subscriber: _Subscriber, message: dict[str, Any]) -> None:
        try:
            await asyncio.wait_for(self._deliver(subscriber, message), timeout=SEND_TIMEOUT_SECONDS)
        except Exception:
            self.leave(room.session, subscriber.websocket)

    async def publish_final(self, session: str, message: dict[str, Any]) -> None:
        room = self.room(session)
        message = {**message, "epoch": room.epoch}
        targets = [sub for sub in room.subscribers if sub.progressive]
        if targets:
            await asyncio.gather(*(self._send(room, sub, message) for sub in targets), return_exceptions=True)

    async def publish_translation(
        self, session: str, translation_msg: dict[str, Any], combined_msg: dict[str, Any]
    ) -> None:
        room = self.room(session)
        translation_msg = {**translation_msg, "epoch": room.epoch}
        combined_msg = {**combined_msg, "epoch": room.epoch}
        room.history.append(combined_msg)
        targets = list(room.subscribers)
        if targets:
            await asyncio.gather(
                *(self._send(room, sub, translation_msg if sub.progressive else combined_msg) for sub in targets),
                return_exceptions=True,
            )
