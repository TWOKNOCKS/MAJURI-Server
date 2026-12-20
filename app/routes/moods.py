from datetime import date
from fastapi import APIRouter, Request, Response
from ..auth import User
from ..runtime import runtime
from ..schemas import MoodIn, MoodOut
from ..util import timestamp, ident, date_range, not_found

router=APIRouter(tags=["Mood"])

def out(rt,row):
    return {"id":row["id"],"local_date":row["local_date"],"mood":rt.cipher.decrypt(row["mood_enc"]),
            "note":rt.cipher.decrypt(row["note_enc"]),"created_at":row["created_at"],"updated_at":row["updated_at"]}

@router.put("/moods/{local_date}", response_model=MoodOut)
def upsert(local_date:date,data:MoodIn,request:Request,user:User):
    from ..util import fail
    if data.local_date != local_date: fail(422,"date_mismatch","날짜가 일치하지 않아요.")
    rt=runtime(request)
    current=timestamp()
    with rt.db.transaction(write=True) as db:
        db.execute("""INSERT INTO moods(id,user_id,local_date,mood_enc,note_enc,created_at,updated_at)
            VALUES (?,?,?,?,?,?,?) ON CONFLICT(user_id,local_date)
            DO UPDATE SET mood_enc=excluded.mood_enc,note_enc=excluded.note_enc,updated_at=excluded.updated_at""",
            (ident(),user.id,local_date.isoformat(),rt.cipher.encrypt(data.mood.value),rt.cipher.encrypt(data.note),current,current))
        row=db.one("SELECT * FROM moods WHERE user_id=? AND local_date=?",(user.id,local_date.isoformat()))
    return out(rt,row)

@router.get("/moods",response_model=list[MoodOut])
def list_moods(from_date:date,to_date:date,request:Request,user:User):
    start,end=date_range(from_date,to_date)
    rt=runtime(request)
    with rt.db.transaction() as db:
        rows=db.all("SELECT * FROM moods WHERE user_id=? AND local_date BETWEEN ? AND ? ORDER BY local_date DESC",(user.id,start,end))
    return [out(rt,row) for row in rows]

@router.get("/moods/{local_date}",response_model=MoodOut)
def get_mood(local_date:date,request:Request,user:User):
    rt=runtime(request)
    with rt.db.transaction() as db:
        row=db.one("SELECT * FROM moods WHERE user_id=? AND local_date=?",(user.id,local_date.isoformat()))
    if row is None: not_found()
    return out(rt,row)

@router.delete("/moods/{local_date}",status_code=204,response_class=Response)
def delete_mood(local_date:date,request:Request,user:User):
    rt=runtime(request)
    with rt.db.transaction(write=True) as db:
        db.execute("DELETE FROM moods WHERE user_id=? AND local_date=?",(user.id,local_date.isoformat()))
    return Response(status_code=204)
