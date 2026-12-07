"""Session-scoped authorization and signaling for one live classroom presenter."""

import asyncio
import json
import time
from dataclasses import dataclass, field
from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect

from core import auth

router = APIRouter()
_MAX_PEERS = 64
_MAX_MESSAGE_BYTES = 32_768


@dataclass
class Peer:
    socket: WebSocket
    role: str
    subject: str


@dataclass
class Stage:
    peers: dict[str, Peer] = field(default_factory=dict)
    allow_students: bool = False
    presenter: str | None = None
    kind: str | None = None
    share_id: str = ""  # đổi mỗi lần bắt đầu chia sẻ; nét bút trên màn hình gắn với mã này

    async def send(self, peer_id, message):
        if peer_id in self.peers:
            try:
                await self.peers[peer_id].socket.send_json(message)
            except (RuntimeError, WebSocketDisconnect, OSError):
                pass

    async def broadcast(self):
        event = {
            "type": "state",
            "allowStudents": self.allow_students,
            "presenter": self.presenter,
            "kind": self.kind,
            "studentCount": len({peer.subject for peer in self.peers.values() if peer.role == "student"}),
        }
        await asyncio.gather(*(self.send(peer_id, event) for peer_id in list(self.peers)))

    def stop(self):
        self.presenter = self.kind = None
        self.share_id = ""

    async def handle(self, peer_id, message):
        if not isinstance(message, dict):
            return
        action = message.get("type")
        is_host = self.peers[peer_id].role == "lecturer"
        if action == "permission" and is_host and isinstance(message.get("allow"), bool):
            self.allow_students = message["allow"]
            if not self.allow_students and self.presenter and self.peers[self.presenter].role == "student":
                self.stop()
            await self.broadcast()
        elif action == "start" and message.get("kind") in ("screen", "camera"):
            kind = message["kind"]
            if is_host or (self.allow_students and kind == "screen" and self.presenter in (None, peer_id)):
                self.presenter, self.kind = peer_id, kind
                self.share_id = uuid4().hex
                await self.broadcast()
            else:
                await self.send(peer_id, {"type": "denied"})
        elif action == "stop" and self.presenter and (self.presenter == peer_id or is_host):
            self.stop()
            await self.broadcast()
        elif action == "watch" and self.presenter and self.presenter != peer_id:
            await self.send(self.presenter, {"type": "watch", "from": peer_id})
        elif action == "signal":
            target = message.get("to")
            signal = message.get("signal")
            if isinstance(target, str) and target != peer_id and self.presenter in (target, peer_id) and isinstance(signal, dict):
                await self.send(target, {"type": "signal", "from": peer_id, "signal": signal})


@router.websocket("/api/v1/ws/room-media")
async def classroom_media(socket: WebSocket, session: str = ""):
    protocols = socket.scope.get("subprotocols", [])
    credential = next((p.removeprefix("classbridge.bearer.") for p in protocols if p.startswith("classbridge.bearer.")), "")
    try:
        if not auth.is_uuid(session) or not credential or "classbridge.qa.v1" not in protocols:
            raise HTTPException(403)
        session = str(UUID(session))
        user = auth.verify_token(credential)
        role = await auth.get_room_access(user, session)
        if role not in ("student", "lecturer"):
            raise HTTPException(403)
    except HTTPException:
        await socket.close(code=1008)
        return

    stages = getattr(socket.app.state, "media_stages", None)
    if stages is None:
        stages = socket.app.state.media_stages = {}
    stage = stages.setdefault(session, Stage())
    if len(stage.peers) >= _MAX_PEERS:
        await socket.close(code=1013)
        return
    peer_id = uuid4().hex
    stage.peers[peer_id] = Peer(socket, role, user.sub)
    auth.track_ws(socket, session, user.sub)
    try:
        await socket.accept(subprotocol="classbridge.qa.v1")
        await stage.send(peer_id, {"type": "welcome", "id": peer_id})
        await stage.broadcast()
        check_at = 0.0
        while user.exp > time.time():
            now = time.time()
            if now >= check_at:
                if await auth.get_room_access(user, session) != role:
                    await socket.close(code=1008)
                    break
                check_at = now + 10
            try:
                raw = await asyncio.wait_for(socket.receive_text(), timeout=max(0.01, min(check_at, user.exp) - now))
            except asyncio.TimeoutError:
                continue
            if len(raw) > _MAX_MESSAGE_BYTES:
                await socket.close(code=1009)
                break
            try:
                message = json.loads(raw)
            except ValueError:
                continue
            await stage.handle(peer_id, message)
        else:
            await socket.close(code=1008)
    except HTTPException:
        try:
            await socket.close(code=1008)
        except (RuntimeError, WebSocketDisconnect):
            pass
    except WebSocketDisconnect:
        pass
    finally:
        stage.peers.pop(peer_id, None)
        if stage.presenter == peer_id:
            stage.stop()
        if role == "lecturer" and not any(peer.role == "lecturer" for peer in stage.peers.values()):
            stage.allow_students = False
            stage.stop()
        if stage.peers:
            await asyncio.gather(*(stage.send(other, {"type": "left", "id": peer_id}) for other in list(stage.peers)))
            await stage.broadcast()
        else:
            stages.pop(session, None)
