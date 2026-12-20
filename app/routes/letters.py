from uuid import UUID
from typing import Literal, Annotated
from fastapi import APIRouter, Request, Response, Query
from ..auth import User
from ..runtime import runtime
from ..schemas import LetterCreate, LetterUpdate, LetterOut, SaveIn
from ..util import ident,timestamp,fail,conflict,not_found
from ..storage import enqueue,drain,file_path

router=APIRouter(tags=["Letters"])

def owned(db,user_id,cid):
    row=db.one("SELECT * FROM letters WHERE id=? AND user_id=?",(cid,user_id))
    if row is None: not_found()
    return row

def out(rt,row):
    return {"id":row["id"],"format":row["format"],"recipient":rt.cipher.decrypt(row["recipient_enc"]),
            "body":rt.cipher.decrypt(row["body_enc"]),"media_id":row["media_id"],"status":row["status"],
            "version":row["version"],"local_date":row["local_date"],"created_at":row["created_at"],
            "updated_at":row["updated_at"],"saved_at":row["saved_at"]}

def validate_media(db,rt,user_id,format,media_id):
    if media_id is None: return
    row=db.one("SELECT * FROM media WHERE id=? AND user_id=?",(media_id,user_id))
    if row is None: not_found()
    if row["format"]!=format or not file_path(rt,row["file_name"]).is_file():
        fail(422,"media_mismatch","편지 형식과 파일을 확인해 주세요.")

@router.post("/letters",response_model=LetterOut,status_code=201)
def create(data:LetterCreate,request:Request,user:User):
    rt=runtime(request);cid=ident();current=timestamp();media_id=str(data.media_id) if data.media_id else None
    client_id=str(data.client_id) if data.client_id else None
    with rt.db.transaction(write=True) as db:
        validate_media(db,rt,user.id,data.format,media_id)
        cur=db.execute("""INSERT INTO letters(id,user_id,client_id,format,recipient_enc,body_enc,media_id,status,version,local_date,created_at,updated_at)
               VALUES (?,?,?,?,?,?,?,'draft',0,?,?,?) ON CONFLICT(user_id,client_id) DO NOTHING""",
               (cid,user.id,client_id,data.format,rt.cipher.encrypt(data.recipient),rt.cipher.encrypt(data.body),
                media_id,data.local_date.isoformat(),current,current))
        if cur.rowcount==0: cid=db.one("SELECT id FROM letters WHERE user_id=? AND client_id=?",(user.id,client_id))["id"]
        return out(rt,owned(db,user.id,cid))

@router.get("/letters",response_model=list[LetterOut])
def list_letters(request:Request,user:User,status:Literal["draft","saved"]|None=None,
                 limit:Annotated[int,Query(ge=1,le=50)]=20,offset:Annotated[int,Query(ge=0,le=10000)]=0):
    rt=runtime(request)
    with rt.db.transaction() as db:
        if status:
            rows=db.all("SELECT * FROM letters WHERE user_id=? AND status=? ORDER BY updated_at DESC LIMIT ? OFFSET ?",(user.id,status,limit,offset))
        else:
            rows=db.all("SELECT * FROM letters WHERE user_id=? ORDER BY updated_at DESC LIMIT ? OFFSET ?",(user.id,limit,offset))
    return [out(rt,row) for row in rows]

@router.get("/letters/{letter_id}",response_model=LetterOut)
def get_letter(letter_id:UUID,request:Request,user:User):
    rt=runtime(request)
    with rt.db.transaction() as db: return out(rt,owned(db,user.id,str(letter_id)))

@router.put("/letters/{letter_id}",response_model=LetterOut)
def update(letter_id:UUID,data:LetterUpdate,request:Request,user:User):
    rt=runtime(request);cid=str(letter_id);mid=str(data.media_id) if data.media_id else None
    with rt.db.transaction(write=True) as db:
        row=owned(db,user.id,cid)
        if row["status"]!="draft": conflict("보관된 편지는 변경할 수 없어요.")
        validate_media(db,rt,user.id,data.format,mid)
        cur=db.execute("""UPDATE letters SET format=?,recipient_enc=?,body_enc=?,media_id=?,local_date=?,version=version+1,updated_at=?
             WHERE id=? AND user_id=? AND status='draft' AND version=?""",
             (data.format,rt.cipher.encrypt(data.recipient),rt.cipher.encrypt(data.body),mid,data.local_date.isoformat(),timestamp(),cid,user.id,data.version))
        if cur.rowcount!=1: conflict()
        return out(rt,owned(db,user.id,cid))

@router.post("/letters/{letter_id}/save",response_model=LetterOut)
def save(letter_id:UUID,data:SaveIn,request:Request,user:User):
    rt=runtime(request);cid=str(letter_id)
    with rt.db.transaction(write=True) as db:
        row=owned(db,user.id,cid)
        if row["status"]=="saved": return out(rt,row)
        if row["format"]=="text" and not rt.cipher.decrypt(row["body_enc"]).strip():
            fail(422,"empty_letter","전하고 싶은 말을 적어 주세요.")
        if row["format"]!="text":
            if not row["media_id"]: fail(422,"missing_media","음성 또는 영상 파일을 첨부해 주세요.")
            validate_media(db,rt,user.id,row["format"],row["media_id"])
        t=timestamp()
        cur=db.execute("""UPDATE letters SET status='saved',version=version+1,saved_at=?,updated_at=?
                WHERE id=? AND user_id=? AND status='draft' AND version=?""",(t,t,cid,user.id,data.version))
        if cur.rowcount!=1: conflict()
        return out(rt,owned(db,user.id,cid))

@router.delete("/letters/{letter_id}",status_code=204,response_class=Response)
def delete_letter(letter_id:UUID,request:Request,user:User):
    rt=runtime(request);cid=str(letter_id)
    with rt.db.transaction(write=True) as db:
        row=owned(db,user.id,cid)
        mid=row["media_id"]
        db.execute("DELETE FROM letters WHERE id=? AND user_id=?",(cid,user.id))
        if mid and not db.one("SELECT id FROM letters WHERE user_id=? AND media_id=?",(user.id,mid)):
            media=db.one("SELECT file_name FROM media WHERE user_id=? AND id=?",(user.id,mid))
            if media:
                enqueue(db,media["file_name"])
                db.execute("DELETE FROM media WHERE user_id=? AND id=?",(user.id,mid))
    drain(rt)
    return Response(status_code=204)
