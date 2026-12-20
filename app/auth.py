from dataclasses import dataclass
from typing import Annotated
from fastapi import Depends, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from .crypto import digest, token
from .runtime import Runtime, runtime
from .util import ident, timestamp, expiry, fail

bearer = HTTPBearer(auto_error=False)

@dataclass(frozen=True, slots=True)
class Principal:
    id: str
    session_id: str
    ai_consent: bool
    created_at: str

    def user(self) -> dict:
        return {"id": self.id, "ai_consent": self.ai_consent, "created_at": self.created_at}

def principal(request: Request, credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]) -> Principal:
    rt = runtime(request)
    if credentials is None or credentials.scheme.lower() != "bearer" or not 32 <= len(credentials.credentials) <= 128:
        fail(401,"unauthorized","다시 로그인해 주세요.")
    with rt.db.transaction() as db:
        row = db.one(
            """SELECT u.id,u.created_at,u.ai_consent,s.id AS session_id
               FROM sessions s JOIN users u ON u.id=s.user_id
               WHERE s.access_hash=? AND s.revoked_at IS NULL AND s.access_expires_at>?""",
            (digest(credentials.credentials), timestamp())
        )
    if row is None:
        fail(401,"unauthorized","다시 로그인해 주세요.")
    return Principal(row["id"],row["session_id"],bool(row["ai_consent"]),row["created_at"])

User = Annotated[Principal, Depends(principal)]

def issue(db, rt: Runtime, user: dict, *, session_id: str | None = None, old_refresh_hash: str | None = None) -> dict:
    access, refresh = token(), token()
    now = timestamp()
    access_expire = expiry(rt.settings.access_ttl_seconds)
    refresh_expire = expiry(rt.settings.refresh_ttl_seconds)
    if session_id:
        cur = db.execute(
            """UPDATE sessions SET access_hash=?,refresh_hash=?,access_expires_at=?,refresh_expires_at=?
               WHERE id=? AND refresh_hash=? AND revoked_at IS NULL AND refresh_expires_at>?""",
            (digest(access),digest(refresh),access_expire,refresh_expire,session_id,old_refresh_hash,now)
        )
        if cur.rowcount != 1:
            fail(401,"invalid_refresh","세션이 만료되었어요.")
    else:
        db.execute(
            """INSERT INTO sessions(id,user_id,access_hash,refresh_hash,access_expires_at,refresh_expires_at,created_at)
               VALUES (?,?,?,?,?,?,?)""",
            (ident(),user["id"],digest(access),digest(refresh),access_expire,refresh_expire,now)
        )
    return {
        "user":{"id":user["id"],"ai_consent":bool(user["ai_consent"]),"created_at":user["created_at"]},
        "access_token":access,"refresh_token":refresh,"token_type":"bearer","expires_in":rt.settings.access_ttl_seconds
    }
