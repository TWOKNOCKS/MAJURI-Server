from uuid import UUID
from fastapi import APIRouter, Request, Response
from ..auth import User
from ..runtime import runtime
from ..schemas import ConversationIn, ConversationOut, MessageIn, TurnOut, FinishIn
from ..guide import opening
from ..util import ident, timestamp, fail, conflict, not_found

router=APIRouter(tags=["Conversation"])

def owned(db,user_id:str,conversation_id:str):
    row=db.one("SELECT * FROM conversations WHERE id=? AND user_id=?",(conversation_id,user_id))
    if row is None: not_found()
    return row

def msg(rt,row):
    return {"id":row["id"],"seq":row["seq"],"role":row["role"],"text":rt.cipher.decrypt(row["body_enc"]),
            "provider":row["provider"],"created_at":row["created_at"]}

def messages(db,rt,cid):
    return [msg(rt,r) for r in db.all("SELECT * FROM messages WHERE conversation_id=? ORDER BY seq",(cid,))]

def out(db,rt,row):
    return {
        "id":row["id"],"kind":row["kind"],"topic":row["topic"],"target":rt.cipher.decrypt(row["target_enc"]),
        "custom_topic":rt.cipher.decrypt(row["custom_topic_enc"]),"external_ai":bool(row["external_ai"]),
        "state":row["state"],"reflection":rt.cipher.decrypt(row["reflection_enc"]),"version":row["version"],
        "local_date":row["local_date"],"created_at":row["created_at"],"updated_at":row["updated_at"],
        "messages":messages(db,rt,row["id"])
    }

def add_message(db,rt,cid,seq,role,text,provider,client_id=None):
    mid=ident()
    db.execute("""INSERT INTO messages(id,conversation_id,seq,role,body_enc,client_message_id,provider,created_at)
        VALUES (?,?,?,?,?,?,?,?)""",(mid,cid,seq,role,rt.cipher.encrypt(text),client_id,provider,timestamp()))
    return msg(rt,db.one("SELECT * FROM messages WHERE id=?",(mid,)))

def already(db,rt,cid,client_id,text):
    user_msg=db.one("SELECT * FROM messages WHERE conversation_id=? AND client_message_id=?",(cid,client_id))
    if not user_msg: return None
    if rt.cipher.decrypt(user_msg["body_enc"])!=text: conflict("같은 메시지 ID에 다른 내용을 보낼 수 없어요.")
    reply=db.one("SELECT * FROM messages WHERE conversation_id=? AND seq=?",(cid,user_msg["seq"]+1))
    if reply is None: conflict()
    return [msg(rt,user_msg),msg(rt,reply)]

@router.post("/conversations",response_model=ConversationOut,status_code=201)
def create(data:ConversationIn,request:Request,user:User):
    rt=runtime(request);current=timestamp();cid=ident();client_id=str(data.client_id) if data.client_id else None
    if data.external_ai and not user.ai_consent:
        fail(403,"ai_consent_required","외부 AI 사용 동의가 필요해요.")
    if data.external_ai and rt.guide.external is None:
        fail(409,"ai_unavailable","현재 외부 AI를 사용할 수 없어요. 로컬 가이드를 이용해 주세요.")
    rt.limiter.check("conv:"+user.id,30,3600)
    with rt.db.transaction(write=True) as db:
        cur=db.execute("""INSERT INTO conversations(id,user_id,client_id,kind,topic,target_enc,custom_topic_enc,external_ai,state,reflection_enc,version,local_date,created_at,updated_at)
            VALUES (?,?,?,?,?,?,?,?,'active',?,0,?,?,?) ON CONFLICT(user_id,client_id) DO NOTHING""",
            (cid,user.id,client_id,data.kind,data.topic.value if data.topic else None,rt.cipher.encrypt(data.target),
             rt.cipher.encrypt(data.custom_topic),int(data.external_ai),rt.cipher.encrypt(""),data.local_date.isoformat(),current,current))
        if cur.rowcount==1:
            add_message(db,rt,cid,0,"guide",opening(data.kind,data.topic.value if data.topic else None),"local")
        else:
            existing=db.one("SELECT id FROM conversations WHERE user_id=? AND client_id=?",(user.id,client_id))
            cid=existing["id"]
        return out(db,rt,owned(db,user.id,cid))

@router.get("/conversations/{conversation_id}",response_model=ConversationOut)
def get_conversation(conversation_id:UUID,request:Request,user:User):
    rt=runtime(request)
    with rt.db.transaction() as db:
        return out(db,rt,owned(db,user.id,str(conversation_id)))

@router.post("/conversations/{conversation_id}/messages",response_model=TurnOut)
def send(conversation_id:UUID,data:MessageIn,request:Request,user:User):
    rt=runtime(request);cid=str(conversation_id);client_id=str(data.client_message_id)
    rt.limiter.check("message:"+user.id,30,60)
    with rt.db.transaction() as db:
        row=owned(db,user.id,cid)
        previous=already(db,rt,cid,client_id,data.text)
        if previous: return {"conversation_id":cid,"version":row["version"],"messages":previous}
        if row["state"]!="active": conflict("이미 마친 대화예요.")
        history=messages(db,rt,cid)
        if len(history)>=101: fail(409,"conversation_limit","이번 대화를 돌아보고 새로 시작해 주세요.")
        consent=db.one("SELECT ai_consent FROM users WHERE id=?",(user.id,))
    # No write transaction is held across the external provider call.
    allow_external=bool(row["external_ai"] and consent and consent["ai_consent"])
    reply=rt.guide.reply(history+[{"role":"user","text":data.text}],row["kind"],row["topic"],allow_external=allow_external)
    with rt.db.transaction(write=True) as db:
        latest=owned(db,user.id,cid)
        previous=already(db,rt,cid,client_id,data.text)
        if previous: return {"conversation_id":cid,"version":latest["version"],"messages":previous}
        cur=db.execute("""UPDATE conversations SET version=version+1,updated_at=?
            WHERE id=? AND user_id=? AND state='active' AND version=?""",(timestamp(),cid,user.id,row["version"]))
        if cur.rowcount!=1: conflict()
        seq=len(history)
        pair=[add_message(db,rt,cid,seq,"user",data.text,"user",client_id),
              add_message(db,rt,cid,seq+1,"guide",reply.text,reply.provider)]
        return {"conversation_id":cid,"version":row["version"]+1,"messages":pair}

@router.post("/conversations/{conversation_id}/finish",response_model=ConversationOut)
def finish(conversation_id:UUID,data:FinishIn,request:Request,user:User):
    rt=runtime(request);cid=str(conversation_id)
    with rt.db.transaction(write=True) as db:
        row=owned(db,user.id,cid)
        if row["state"]=="finished":
            if rt.cipher.decrypt(row["reflection_enc"])==data.reflection: return out(db,rt,row)
            conflict("이미 마친 대화예요.")
        cur=db.execute("""UPDATE conversations SET state='finished',reflection_enc=?,version=version+1,updated_at=?
            WHERE id=? AND user_id=? AND state='active' AND version=?""",
            (rt.cipher.encrypt(data.reflection),timestamp(),cid,user.id,data.version))
        if cur.rowcount!=1: conflict()
        return out(db,rt,owned(db,user.id,cid))

@router.delete("/conversations/{conversation_id}",status_code=204,response_class=Response)
def delete_conversation(conversation_id:UUID,request:Request,user:User):
    rt=runtime(request)
    with rt.db.transaction(write=True) as db:
        owned(db,user.id,str(conversation_id))
        db.execute("DELETE FROM conversations WHERE id=? AND user_id=?",(str(conversation_id),user.id))
    return Response(status_code=204)
