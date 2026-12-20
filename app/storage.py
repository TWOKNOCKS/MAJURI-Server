from pathlib import Path
import re
from .runtime import Runtime
from .util import timestamp

FILE_RE=re.compile(r"^[0-9a-f-]{36}\.(?:m4a|mov|mp4)$")

def file_path(rt:Runtime,name:str) -> Path:
    if not FILE_RE.fullmatch(name): raise ValueError("Invalid storage file name")
    return rt.media_dir / name

def enqueue(db,name:str):
    db.execute("INSERT INTO media_gc(file_name,created_at) VALUES (?,?) ON CONFLICT(file_name) DO NOTHING",(name,timestamp()))

def drain(rt:Runtime,limit:int=100)->int:
    with rt.db.transaction() as db:
        entries=db.all("SELECT file_name FROM media_gc ORDER BY created_at LIMIT ?",(limit,))
    removed=0
    for entry in entries:
        name=entry["file_name"]
        try:
            file_path(rt,name).unlink(missing_ok=True)
        except (OSError,ValueError):
            continue
        with rt.db.transaction(write=True) as db:
            db.execute("DELETE FROM media_gc WHERE file_name=?",(name,))
        removed+=1
    return removed
