from pathlib import Path
from typing import Literal
from uuid import UUID
from fastapi import APIRouter, Request, Response, Query
from fastapi.responses import FileResponse
from ..auth import User
from ..runtime import runtime
from ..schemas import MediaOut
from ..storage import file_path, enqueue, drain
from ..util import ident, timestamp, fail, not_found, conflict

router=APIRouter(tags=["Media"])
TYPES={
    "audio/mp4":("audio","m4a"),
    "audio/x-m4a":("audio","m4a"),
    "video/quicktime":("video","mov"),
    "video/mp4":("video","mp4"),
}
def out(row):
    return {k:row[k] for k in ("id","format","content_type","size_bytes","created_at")}

def owned(db,user_id,mid):
    row=db.one("SELECT * FROM media WHERE id=? AND user_id=?",(mid,user_id))
    if row is None: not_found()
    return row

def response(rt,row):
    path=file_path(rt,row["file_name"])
    if not path.is_file(): not_found()
    return FileResponse(path,media_type=row["content_type"],filename=row["file_name"],
                       content_disposition_type="inline",headers={"Cache-Control":"no-store","X-Content-Type-Options":"nosniff"})

@router.post("/media",response_model=MediaOut,status_code=201,
    openapi_extra={"requestBody":{"required":True,"content":{t:{"schema":{"type":"string","format":"binary"}} for t in TYPES}}})
async def upload(request:Request,user:User,format:Literal["audio","video"]):
    # Raw bytes, not multipart. iOS sends resource content type and its upload stream.
    rt=runtime(request)
    rt.limiter.check("upload:"+user.id,20,3600)
    ct=request.headers.get("content-type","").split(";")[0].strip().lower()
    if ct not in TYPES or TYPES[ct][0]!=format:
        fail(415,"unsupported_media","지원하는 음성 또는 영상 파일을 선택해 주세요.")
    size_hint=request.headers.get("content-length")
    if size_hint:
        try: claimed=int(size_hint)
        except ValueError: fail(400,"invalid_length","파일 크기를 확인해 주세요.")
        if claimed<=0 or claimed>rt.settings.upload_limit_bytes:
            fail(413,"media_too_large","파일 크기 제한을 확인해 주세요.")
    mid=ident();name=mid+"."+TYPES[ct][1]
    final=file_path(rt,name);part=final.with_suffix(final.suffix+".part")
    size=0;head=bytearray();committed=False
    try:
        with part.open("xb") as f:
            part.chmod(0o600)
            async for chunk in request.stream():
                size+=len(chunk)
                if size>rt.settings.upload_limit_bytes:
                    fail(413,"media_too_large","파일 크기 제한을 확인해 주세요.")
                if len(head)<32: head.extend(chunk[:32-len(head)])
                f.write(chunk)
        # Basic ISO BMFF/QuickTime container check, not a full media scan.
        if size<12 or bytes(head[4:8]) not in {b"ftyp",b"moov",b"mdat",b"wide",b"free"}:
            fail(415,"invalid_media","올바른 음성 또는 영상 파일이 아니에요.")
        part.replace(final)
        with rt.db.transaction(write=True) as db:
            # Lock account row to serialize the quota check in PostgreSQL.
            if db.postgres:
                if db.one("SELECT id FROM users WHERE id=? FOR UPDATE",(user.id,)) is None: not_found()
            used=db.one("SELECT COALESCE(SUM(size_bytes),0) AS total FROM media WHERE user_id=?",(user.id,))["total"]
            if int(used)+size>rt.settings.media_quota_bytes:
                fail(413,"media_quota","개인 미디어 저장 한도를 초과했어요.")
            db.execute("INSERT INTO media(id,user_id,file_name,format,content_type,size_bytes,created_at) VALUES (?,?,?,?,?,?,?)",
                (mid,user.id,name,format,ct,size,timestamp()))
            result=out(owned(db,user.id,mid))
        committed=True
        return result
    finally:
        part.unlink(missing_ok=True)
        if not committed: final.unlink(missing_ok=True)

@router.get("/media/{media_id}",response_model=MediaOut)
def get_media(media_id:UUID,request:Request,user:User):
    rt=runtime(request)
    with rt.db.transaction() as db: return out(owned(db,user.id,str(media_id)))

@router.get("/media/{media_id}/content",response_class=FileResponse)
def content(media_id:UUID,request:Request,user:User):
    rt=runtime(request)
    with rt.db.transaction() as db: row=owned(db,user.id,str(media_id))
    return response(rt,row)

@router.delete("/media/{media_id}",status_code=204,response_class=Response)
def delete_media(media_id:UUID,request:Request,user:User):
    rt=runtime(request);mid=str(media_id)
    with rt.db.transaction(write=True) as db:
        row=owned(db,user.id,mid)
        if db.one("SELECT id FROM letters WHERE user_id=? AND media_id=?",(user.id,mid)):
            conflict("편지에 연결된 파일은 편지를 먼저 삭제하거나 분리해 주세요.")
        enqueue(db,row["file_name"])
        db.execute("DELETE FROM media WHERE id=? AND user_id=?",(mid,user.id))
    drain(rt)
    return Response(status_code=204)
