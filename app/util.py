from datetime import datetime, timezone, timedelta, date
from uuid import uuid4
from fastapi import HTTPException

def now() -> datetime:
    return datetime.now(timezone.utc)

def timestamp(value: datetime | None = None) -> str:
    return (value or now()).isoformat(timespec="microseconds").replace("+00:00", "Z")

def expiry(seconds: int) -> str:
    return timestamp(now() + timedelta(seconds=seconds))

def ident() -> str:
    return str(uuid4())

def fail(status: int, code: str, message: str):
    headers = {"WWW-Authenticate": "Bearer"} if status == 401 else None
    raise HTTPException(status_code=status, detail={"code": code, "message": message}, headers=headers)

def not_found():
    # Do not reveal existence of someone else's resource.
    fail(404, "not_found", "기록을 찾을 수 없어요.")

def conflict(message: str = "기록이 변경되었어요. 다시 불러와 주세요."):
    fail(409, "conflict", message)

def date_range(start: date, end: date, maximum: int = 366):
    if start > end or (end - start).days >= maximum:
        fail(422, "invalid_date_range", "조회 기간을 확인해 주세요.")
    return start.isoformat(), end.isoformat()
