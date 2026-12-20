from dataclasses import dataclass
from pathlib import Path
from threading import Lock
from time import monotonic
import os
from fastapi import Request
from .config import Settings
from .db import Database
from .crypto import TextCipher
from .guide import GuideService, OpenAIResponsesGuide
from .util import fail

class RateLimiter:
    """Bounded single-process fixed windows; replace with shared gateway/Redis in multi-worker production."""
    def __init__(self, enabled: bool):
        self.enabled = enabled
        self.lock = Lock()
        self.windows: dict[str, tuple[float, int]] = {}

    def check(self, key: str, limit: int, seconds: int) -> None:
        if not self.enabled:
            return
        current = monotonic()
        with self.lock:
            if len(self.windows) >= 10000:
                self.windows = {k:v for k,v in self.windows.items() if v[0] > current}
                if len(self.windows) >= 10000 and key not in self.windows:
                    fail(429, "rate_limit", "잠시 후 다시 시도해 주세요.")
            end, count = self.windows.get(key, (current + seconds, 0))
            if current >= end:
                end, count = current + seconds, 0
            if count >= limit:
                fail(429, "rate_limit", "잠시 후 다시 시도해 주세요.")
            self.windows[key] = (end,count+1)

@dataclass
class Runtime:
    settings: Settings
    db: Database
    cipher: TextCipher
    guide: GuideService
    limiter: RateLimiter
    media_dir: Path

    @classmethod
    def build(cls, settings: Settings):
        settings.validate()
        db = Database(settings.database_url)
        cipher = TextCipher(settings.data_key, settings.key_path)
        media = settings.media_dir.resolve()
        media.mkdir(parents=True, exist_ok=True, mode=0o700)
        external = OpenAIResponsesGuide(settings.openai_api_key, settings.ai_model) if settings.ai_provider == "openai" else None
        db.migrate()
        return cls(settings,db,cipher,GuideService(external),RateLimiter(settings.rate_limit_enabled),media)

def runtime(request: Request) -> Runtime:
    return request.app.state.runtime

def ip_key(request: Request) -> str:
    return request.client.host if request.client else "unknown"
