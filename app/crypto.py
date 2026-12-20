from pathlib import Path
from cryptography.fernet import Fernet
import os
import secrets
import hashlib

def token() -> str:
    return secrets.token_urlsafe(32)

def digest(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()

class TextCipher:
    def __init__(self, key: str | None, key_path: Path):
        if key:
            raw = key.encode()
        else:
            key_path.parent.mkdir(parents=True, exist_ok=True)
            # Only development: create once, never rotate a key silently.
            try:
                fd = os.open(key_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
                with os.fdopen(fd, "wb") as handle:
                    handle.write(Fernet.generate_key())
            except FileExistsError:
                pass
            raw = key_path.read_bytes().strip()
        self.cipher = Fernet(raw)

    def encrypt(self, value: str) -> str:
        return self.cipher.encrypt(value.encode()).decode()

    def decrypt(self, value: str) -> str:
        return self.cipher.decrypt(value.encode()).decode()
