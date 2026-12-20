from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse
import os

@dataclass(frozen=True, slots=True)
class Settings:
    environment: str = "development"
    database_url: str = "sqlite:///./data/majuri.sqlite3"
    media_dir: Path = Path("./data/media")
    public_base_url: str = "http://127.0.0.1:8000"
    data_key: str | None = None
    key_path: Path = Path("./data/.data-key")
    access_ttl_seconds: int = 900
    refresh_ttl_seconds: int = 2_592_000
    upload_limit_bytes: int = 33_554_432
    media_quota_bytes: int = 268_435_456
    ai_provider: str = "local"
    openai_api_key: str | None = None
    ai_model: str | None = None
    rate_limit_enabled: bool = True

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            environment=os.getenv("MAJURI_ENV", "development"),
            database_url=os.getenv("MAJURI_DATABASE_URL", "sqlite:///./data/majuri.sqlite3"),
            media_dir=Path(os.getenv("MAJURI_MEDIA_DIR", "./data/media")),
            public_base_url=os.getenv("MAJURI_PUBLIC_BASE_URL", "http://127.0.0.1:8000").rstrip("/"),
            data_key=os.getenv("MAJURI_DATA_KEY") or None,
            key_path=Path(os.getenv("MAJURI_KEY_PATH", "./data/.data-key")),
            access_ttl_seconds=int(os.getenv("MAJURI_ACCESS_TTL_SECONDS", "900")),
            refresh_ttl_seconds=int(os.getenv("MAJURI_REFRESH_TTL_SECONDS", "2592000")),
            upload_limit_bytes=int(os.getenv("MAJURI_UPLOAD_LIMIT_BYTES", "33554432")),
            media_quota_bytes=int(os.getenv("MAJURI_MEDIA_QUOTA_BYTES", "268435456")),
            ai_provider=os.getenv("MAJURI_AI_PROVIDER", "local"),
            openai_api_key=os.getenv("OPENAI_API_KEY") or None,
            ai_model=os.getenv("MAJURI_AI_MODEL") or None,
        )

    def validate(self) -> None:
        if self.environment not in {"development", "test", "production"}:
            raise ValueError("Unsupported environment")
        if not self.database_url.startswith(("sqlite:///", "postgresql://", "postgres://")):
            raise ValueError("Use sqlite:/// or postgresql://")
        if not (60 <= self.access_ttl_seconds <= 86400):
            raise ValueError("Invalid access token lifetime")
        if not (self.access_ttl_seconds < self.refresh_ttl_seconds <= 90 * 86400):
            raise ValueError("Invalid refresh token lifetime")
        if not (1024 <= self.upload_limit_bytes <= 128 * 1024 * 1024):
            raise ValueError("Invalid upload limit")
        if not self.upload_limit_bytes <= self.media_quota_bytes <= 2 * 1024**3:
            raise ValueError("Invalid media quota")
        url = urlparse(self.public_base_url)
        if url.scheme not in {"http", "https"} or not url.netloc or url.path not in {"", "/"} or url.query or url.fragment or url.username or url.password:
            raise ValueError("Public base URL must be an HTTP(S) origin")
        if self.ai_provider not in {"local", "openai"}:
            raise ValueError("Unsupported AI provider")
        if self.ai_provider == "openai" and not (self.openai_api_key and self.ai_model):
            raise ValueError("OpenAI provider requires key and model")
        if self.environment == "production":
            if url.scheme != "https" or not self.database_url.startswith(("postgresql://", "postgres://")) or not self.data_key:
                raise ValueError("Production requires HTTPS origin, PostgreSQL, and a persistent external data key")
