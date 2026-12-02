"""Relay 100 ms mono PCM frames only to other authenticated participants in the room."""
import asyncio
import struct
import time
from collections import defaultdict
from itertools import count
from uuid import UUID

from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect
from core import auth

router = APIRouter()
rooms = defaultdict(dict)
speakers = count(1)
FRAME_BYTES = 1600 * 4


@router.websocket("/api/v1/ws/room-audio")
async def room_audio(socket: WebSocket, session: UUID):
    await socket.accept()
    sid = str(session)
    try:
        if len(auth.settings.secret_key) < auth.MIN_SECRET_LEN:
            raise HTTPException(503)
        user = auth.verify_token(await asyncio.wait_for(socket.receive_text(), 5))
        if await auth.fetch_room_access(user, sid) not in auth.STUDENT_OR_LECTURER:
            raise HTTPException(403)
    except (HTTPException, asyncio.TimeoutError):
        await socket.close(1008)
        return
    except WebSocketDisconnect:
        return

    auth.track_ws(socket, sid, user.sub)
    speaker = next(speakers)
    prefix = struct.pack("<I", speaker)
    inbox = asyncio.Queue(maxsize=6)
    rooms[sid][speaker] = inbox

    async def listen():
        while True:
            frame = await socket.receive_bytes()
            if len(frame) != FRAME_BYTES:
                return
            packet = prefix + frame
            for other, queue in rooms[sid].items():
                if other != speaker:
                    if queue.full():
                        queue.get_nowait()
                    queue.put_nowait(packet)

    async def play():
        while True:
            await socket.send_bytes(await inbox.get())

    async def check_access():
        while time.time() < user.exp:
            await asyncio.sleep(min(60, max(0, user.exp-time.time())))
            if time.time() < user.exp and await auth.fetch_room_access(user, sid) not in auth.STUDENT_OR_LECTURER:
                return

    tasks = []
    try:
        await socket.send_text("ready")
        tasks = [asyncio.create_task(job()) for job in (listen,play,check_access)]
        await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks,return_exceptions=True)
        rooms[sid].pop(speaker,None)
        if not rooms[sid]:
            rooms.pop(sid,None)
        try:
            await socket.close()
        except (RuntimeError, OSError, WebSocketDisconnect):
            pass
