from html import escape
from uuid import UUID
from fastapi import APIRouter, Request, Response
from fastapi.responses import HTMLResponse,FileResponse
from ..auth import User
from ..crypto import token,digest
from ..runtime import runtime,ip_key
from ..schemas import ShareIn,ShareOut,ShareStatus,PublicLetter
from ..util import ident,timestamp,expiry,not_found,conflict
from .letters import owned
from .media import response as media_response

router=APIRouter(tags=["Sharing"])
public_router=APIRouter(tags=["Public sharing"])

@router.post("/letters/{letter_id}/shares",response_model=ShareOut,status_code=201)
def create(letter_id:UUID,data:ShareIn,request:Request,user:User):
    rt=runtime(request);cid=str(letter_id);raw=token();sid=ident()
    rt.limiter.check("share:"+user.id,20,3600)
    expires=expiry(data.expires_in_hours*3600)
    with rt.db.transaction(write=True) as db:
        row=owned(db,user.id,cid)
        if row["status"]!="saved": conflict("편지를 먼저 비공개로 보관해 주세요.")
        db.execute("INSERT INTO shares(id,letter_id,token_hash,expires_at,created_at) VALUES (?,?,?,?,?)",
                   (sid,cid,digest(raw),expires,timestamp()))
    return {"id":sid,"url":rt.settings.public_base_url+"/s/"+raw,"expires_at":expires}

@router.get("/letters/{letter_id}/shares",response_model=list[ShareStatus])
def list_shares(letter_id:UUID,request:Request,user:User):
    rt=runtime(request)
    with rt.db.transaction() as db:
        owned(db,user.id,str(letter_id))
        return db.all("SELECT id,expires_at,revoked_at,created_at FROM shares WHERE letter_id=? ORDER BY created_at DESC",(str(letter_id),))

@router.delete("/letters/{letter_id}/shares/{share_id}",status_code=204,response_class=Response)
def revoke(letter_id:UUID,share_id:UUID,request:Request,user:User):
    rt=runtime(request)
    with rt.db.transaction(write=True) as db:
        owned(db,user.id,str(letter_id))
        db.execute("UPDATE shares SET revoked_at=? WHERE id=? AND letter_id=? AND revoked_at IS NULL",
                   (timestamp(),str(share_id),str(letter_id)))
    return Response(status_code=204)

def shared(rt,db,raw):
    if not 32<=len(raw)<=128: not_found()
    row=db.one("""SELECT l.*,s.expires_at FROM shares s JOIN letters l ON s.letter_id=l.id
        WHERE s.token_hash=? AND s.revoked_at IS NULL AND s.expires_at>? AND l.status='saved'""",(digest(raw),timestamp()))
    if row is None: not_found()
    return row

def public_data(rt,row,raw):
    return {
        "format":row["format"],"body":rt.cipher.decrypt(row["body_enc"]),
        "media_url":rt.settings.public_base_url+"/v1/public/shares/"+raw+"/media" if row["media_id"] else None,
        "expires_at":row["expires_at"]
    }

@router.get("/public/shares/{share_token}",response_model=PublicLetter)
def get_public(share_token:str,request:Request):
    rt=runtime(request);rt.limiter.check("public:"+ip_key(request),120,60)
    with rt.db.transaction() as db:
        return public_data(rt,shared(rt,db,share_token),share_token)

@router.get("/public/shares/{share_token}/media",response_class=FileResponse)
def public_media(share_token:str,request:Request):
    rt=runtime(request);rt.limiter.check("public_media:"+ip_key(request),120,60)
    with rt.db.transaction() as db:
        letter=shared(rt,db,share_token)
        row=db.one("SELECT * FROM media WHERE id=? AND user_id=?",(letter["media_id"],letter["user_id"])) if letter["media_id"] else None
    if row is None: not_found()
    return media_response(rt,row)

@public_router.get("/s/{share_token}",response_class=HTMLResponse,include_in_schema=False)
def landing(share_token:str,request:Request):
    rt=runtime(request)
    rt.limiter.check("public_page:"+ip_key(request),120,60)
    with rt.db.transaction() as db:
        data=public_data(rt,shared(rt,db,share_token),share_token)
    content=escape(data["body"])
    media=""
    if data["media_url"]:
        src=escape("/v1/public/shares/"+share_token+"/media",quote=True)
        media=(f'<audio controls preload="metadata" src="{src}"></audio>' if data["format"]=="audio"
               else f'<video controls preload="metadata" playsinline src="{src}"></video>')
    # User-authored text is escaped. No recipient/account details or third-party assets.
    page=f"""<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex,nofollow,noarchive"><title>마주리 편지</title>
<style>body{{margin:0;background:#F8F4EB;color:#20211F;font-family:system-ui,sans-serif;padding:24px}}
main{{max-width:560px;margin:48px auto;background:#FFFBF5;border:1px solid #E3DACD;border-radius:24px;padding:28px}}
h1{{font-size:22px;margin:12px 0 22px}}.brand{{font-weight:700;letter-spacing:.1em;font-size:13px}}p{{white-space:pre-wrap;line-height:1.8;overflow-wrap:anywhere}}
audio,video{{width:100%;margin:12px 0;max-height:65vh}}small{{color:#69685F}}</style></head><body><main><div class="brand">majuri.</div><h1>전하고 싶은 말</h1>
<p>{content}</p>{media}<small>이 편지는 보낸 사람이 공유한 링크로 열렸어요.</small></main></body></html>"""
    return HTMLResponse(page,headers={"Content-Security-Policy":"default-src 'none'; style-src 'unsafe-inline'; media-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
                                     "Referrer-Policy":"no-referrer","X-Robots-Tag":"noindex, nofollow, noarchive"})
