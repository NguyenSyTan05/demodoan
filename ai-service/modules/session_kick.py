"""Flask báo giảng viên đã mời một sinh viên ra khỏi buổi học (docs/KE_HOACH_KICK.md, Bước 3).

POST /internal/sessions/{session}/kick  {"sub": "<email sinh viên>"}
Chỉ nhận token dịch vụ của Flask (core.auth.verify_service_token). Xóa quyền đã nhớ của phiên rồi đóng mọi
WebSocket của người đó trong phiên với mã 4003; các lần kết nối lại bị Flask trả 403 session_kicked.
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field

from core import auth

router = APIRouter(tags=["internal"])
_bearer = HTTPBearer(auto_error=False)


class KickBody(BaseModel):
    sub: str = Field(min_length=1, max_length=320)


async def require_service(credentials: HTTPAuthorizationCredentials | None = Depends(_bearer)) -> None:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(status_code=401, detail="Not authenticated", headers={"WWW-Authenticate": "Bearer"})
    auth.verify_service_token(credentials.credentials)


@router.post("/internal/sessions/{session}/kick")
async def kick(session: str, body: KickBody, _: None = Depends(require_service)):
    if not auth.is_uuid(session):
        raise HTTPException(status_code=422, detail="Invalid session id")
    closed = await auth.kick_user(str(uuid.UUID(session)), body.sub)
    return {"closed": closed}
