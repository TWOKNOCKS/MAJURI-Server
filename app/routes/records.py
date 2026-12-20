from datetime import date
from typing import Annotated
from uuid import UUID
from fastapi import APIRouter, Request, Response, Query
from ..auth import User
from ..runtime import runtime
from ..schemas import RestIn,RestOut,RecordsOut,DeleteAccountIn
from ..util import timestamp,ident,date_range,conflict,not_found
from ..storage import enqueue,drain

router=APIRouter(tags=["Records & privacy"])
MOOD_TITLE={"happy":"좋아","calm":"편안","tired":"지쳐","sad":"슬퍼","angry":"화나","anxious":"불안","surprised":"놀라","neutral":"보통"}
TOPIC_TITLE={"opinion":"의견 전달","refusal":"거절","apology":"사과","gratitude":"감사","hurt":"서운함","custom":"대화"}
LETTER_TITLE={"text":"편지","audio":"음성 편지","video":"영상 편지"}

@router.post("/rests",response_model=RestOut,status_code=201)
def rest(data:RestIn,request:Request,user:User):
    rt=runtime(request);cid=str(data.client_id)
    with rt.db.transaction(write=True) as db:
        db.execute("""INSERT INTO rests(id,user_id,client_id,local_date,duration_seconds,created_at)
            VALUES (?,?,?,?,?,?) ON CONFLICT(user_id,client_id) DO NOTHING""",
            (ident(),user.id,cid,data.local_date.isoformat(),data.duration_seconds,timestamp()))
        row=db.one("SELECT * FROM rests WHERE user_id=? AND client_id=?",(user.id,cid))
        if row["local_date"]!=data.local_date.isoformat() or row["duration_seconds"]!=data.duration_seconds:
            conflict("같은 기록 ID에 다른 내용을 보낼 수 없어요.")
        return {k:row[k] for k in ("id","client_id","local_date","duration_seconds","created_at")}

@router.delete("/rests/{rest_id}",status_code=204,response_class=Response)
def delete_rest(rest_id:UUID,request:Request,user:User):
    rt=runtime(request)
    with rt.db.transaction(write=True) as db:
        if db.execute("DELETE FROM rests WHERE id=? AND user_id=?",(str(rest_id),user.id)).rowcount==0: not_found()
    return Response(status_code=204)

@router.get("/records",response_model=RecordsOut)
def records(from_date:date,to_date:date,request:Request,user:User,
            limit:Annotated[int,Query(ge=1,le=100)]=50,offset:Annotated[int,Query(ge=0,le=10000)]=0):
    start,end=date_range(from_date,to_date)
    rt=runtime(request)
    # No private body, recipient or target in list summaries.
    with rt.db.transaction() as db:
        rows=db.all("""SELECT * FROM (
            SELECT id,'mood' AS kind,local_date,mood_enc,NULL AS topic,NULL AS format,updated_at AS created_at
              FROM moods WHERE user_id=? AND local_date BETWEEN ? AND ?
            UNION ALL
            SELECT id,CASE WHEN kind='practice' THEN 'practice' ELSE 'conversation' END,local_date,NULL,topic,NULL,updated_at
              FROM conversations WHERE user_id=? AND state='finished' AND local_date BETWEEN ? AND ?
            UNION ALL
            SELECT id,'letter',local_date,NULL,NULL,format,saved_at
              FROM letters WHERE user_id=? AND status='saved' AND local_date BETWEEN ? AND ?
            UNION ALL
            SELECT id,'rest',local_date,NULL,NULL,NULL,created_at FROM rests WHERE user_id=? AND local_date BETWEEN ? AND ?
            ) AS journal ORDER BY local_date DESC,created_at DESC,id DESC LIMIT ? OFFSET ?""",
            (user.id,start,end,user.id,start,end,user.id,start,end,user.id,start,end,limit,offset))
    result=[]
    for row in rows:
        mood=rt.cipher.decrypt(row["mood_enc"]) if row["mood_enc"] else None
        kind=row["kind"]
        title=MOOD_TITLE[mood] if mood else TOPIC_TITLE.get(row["topic"],"대화")+" 연습" if kind=="practice" else LETTER_TITLE[row["format"]] if kind=="letter" else "1분 휴식" if kind=="rest" else "멜로와 이야기"
        result.append({"id":row["id"],"kind":kind,"local_date":row["local_date"],"title":title,"mood":mood,
                       "topic":row["topic"],"format":row["format"],"created_at":row["created_at"]})
    return {"records":result,"limit":limit,"offset":offset}

def clear(rt,user_id,*,remove_account:bool):
    with rt.db.transaction(write=True) as db:
        media=db.all("SELECT file_name FROM media WHERE user_id=?",(user_id,))
        for item in media: enqueue(db,item["file_name"])
        # Remove shares/messages via foreign-key cascade; media after letters.
        for table in ("letters","media","conversations","moods","rests"):
            db.execute(f"DELETE FROM {table} WHERE user_id=?",(user_id,))
        if remove_account: db.execute("DELETE FROM users WHERE id=?",(user_id,))
    drain(rt,limit=200)

@router.delete("/me/records",status_code=204,response_class=Response)
def clear_records(data:DeleteAccountIn,request:Request,user:User):
    clear(runtime(request),user.id,remove_account=False)
    return Response(status_code=204)

@router.delete("/me",status_code=204,response_class=Response)
def delete_account(data:DeleteAccountIn,request:Request,user:User):
    clear(runtime(request),user.id,remove_account=True)
    return Response(status_code=204)
