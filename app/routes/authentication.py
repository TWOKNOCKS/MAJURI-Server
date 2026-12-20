from fastapi import APIRouter, Request, Response
from ..auth import User, issue
from ..crypto import digest
from ..runtime import runtime, ip_key
from ..schemas import SessionOut, RefreshIn, UserOut, ConsentIn
from ..util import ident, timestamp, fail

router=APIRouter(tags=["Authentication"])

@router.post("/auth/guest", response_model=SessionOut, status_code=201)
def guest(request: Request):
    rt=runtime(request)
    rt.limiter.check("guest:"+ip_key(request),10,3600)
    with rt.db.transaction(write=True) as db:
        user={"id":ident(),"created_at":timestamp(),"ai_consent":0}
        db.execute("INSERT INTO users(id,created_at) VALUES (?,?)",(user["id"],user["created_at"]))
        return issue(db,rt,user)

@router.post("/auth/refresh",response_model=SessionOut)
def refresh(data:RefreshIn,request:Request):
    rt=runtime(request)
    rt.limiter.check("refresh:"+ip_key(request),60,60)
    hashed=digest(data.refresh_token)
    with rt.db.transaction(write=True) as db:
        row=db.one("""SELECT u.id,u.ai_consent,u.created_at,s.id AS session_id
            FROM sessions s JOIN users u ON u.id=s.user_id
            WHERE s.refresh_hash=? AND s.revoked_at IS NULL AND s.refresh_expires_at>?""",(hashed,timestamp()))
        if row is None: fail(401,"invalid_refresh","세션이 만료되었어요.")
        return issue(db,rt,row,session_id=row["session_id"],old_refresh_hash=hashed)

@router.post("/auth/logout",status_code=204,response_class=Response)
def logout(request:Request,user:User):
    rt=runtime(request)
    with rt.db.transaction(write=True) as db:
        db.execute("UPDATE sessions SET revoked_at=? WHERE id=? AND user_id=?",(timestamp(),user.session_id,user.id))
    return Response(status_code=204)

@router.get("/me",response_model=UserOut)
def me(user:User): return user.user()

@router.put("/me/ai-consent",response_model=UserOut)
def consent(data:ConsentIn,request:Request,user:User):
    rt=runtime(request)
    with rt.db.transaction(write=True) as db:
        db.execute("UPDATE users SET ai_consent=?,ai_consent_at=? WHERE id=?",
            (int(data.allow_external_ai),timestamp(),user.id))
        if not data.allow_external_ai:
            # Prior opt-in conversation flags are cleared on revocation.
            db.execute("UPDATE conversations SET external_ai=0,version=version+1 WHERE user_id=? AND external_ai=1",(user.id,))
        row=db.one("SELECT id,ai_consent,created_at FROM users WHERE id=?",(user.id,))
    if row is None: fail(401,"unauthorized","다시 로그인해 주세요.")
    return row
