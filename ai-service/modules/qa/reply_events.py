"""Account-scoped wakeups. Message content stays in Flask/PostgreSQL."""
import asyncio
from collections import defaultdict
import time

import jwt
from fastapi import APIRouter, Header, HTTPException, WebSocket, WebSocketDisconnect
from core import auth

router = APIRouter()
clients = defaultdict(set)


@router.post("/internal/chat-replies")
async def notify(authorization: str = Header(default="")):
    if len(auth.settings.secret_key) < auth.MIN_SECRET_LEN:
        raise HTTPException(status_code=503)
    try:
        payload = jwt.decode(authorization.removeprefix("Bearer "), auth.settings.secret_key,
                             algorithms=["HS256"], audience="chat-reply-notice",
                             options={"require": ["sub", "exp", "id"]})
    except jwt.PyJWTError:
        raise HTTPException(status_code=403)
    for queue in list(clients.get(payload["sub"], ())):
        if queue.empty():
            queue.put_nowait(payload["id"])
    return {"ok": True}


@router.websocket("/ws/chat-replies")
async def subscribe(socket: WebSocket):
    await socket.accept()
    try:
        if len(auth.settings.secret_key) < auth.MIN_SECRET_LEN:
            raise HTTPException(status_code=503)
        user = auth.verify_token(await asyncio.wait_for(socket.receive_text(), timeout=5))
        if user.role not in ("student", "sinh_vien"):
            raise HTTPException(status_code=403)
    except (HTTPException, asyncio.TimeoutError):
        await socket.close(code=1008)
        return
    except WebSocketDisconnect:
        return
    owner = user.sub.casefold()
    queue = asyncio.Queue(maxsize=1)
    clients[owner].add(queue)
    disconnected = asyncio.create_task(socket.receive())
    try:
        while not disconnected.done() and time.time() < user.exp:
            wake = asyncio.create_task(queue.get())
            try:
                done, _ = await asyncio.wait([wake, disconnected], timeout=min(25, max(0, user.exp-time.time())),
                                              return_when=asyncio.FIRST_COMPLETED)
                if disconnected in done:
                    break
                await socket.send_json({"reply": wake.result()} if wake in done else {"ping": True})
            finally:
                wake.cancel()
    except (RuntimeError, WebSocketDisconnect, OSError):
        pass
    finally:
        if not disconnected.done():
            await socket.close()
        disconnected.cancel()
        clients[owner].discard(queue)
        if not clients[owner]:
            clients.pop(owner)
