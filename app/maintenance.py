"""Run periodically as a private operational job; never exposed as a public HTTP route."""
from datetime import timedelta
from .config import Settings
from .runtime import Runtime
from .storage import drain,enqueue
from .util import timestamp,now

def run(rt:Runtime):
    cutoff=timestamp(now()-timedelta(hours=24))
    current=timestamp()
    with rt.db.transaction(write=True) as db:
        db.execute("DELETE FROM sessions WHERE refresh_expires_at<=?",(current,))
        db.execute("DELETE FROM shares WHERE expires_at<=?",(current,))
        # Unattached old uploads; no attached drafts or saved letters are removed.
        rows=db.all("""SELECT m.id,m.file_name FROM media m WHERE m.created_at<? 
            AND NOT EXISTS(SELECT 1 FROM letters l WHERE l.media_id=m.id) LIMIT 500""",(cutoff,))
        for row in rows:
            if db.postgres:
                locked=db.one("SELECT id FROM media WHERE id=? FOR UPDATE",(row["id"],))
                if not locked: continue
            if db.one("SELECT id FROM letters WHERE media_id=?",(row["id"],)):continue
            enqueue(db,row["file_name"])
            db.execute("DELETE FROM media WHERE id=?",(row["id"],))
    return drain(rt,limit=1000)

if __name__=="__main__":
    print("Removed queued media files:",run(Runtime.build(Settings.from_env())))
