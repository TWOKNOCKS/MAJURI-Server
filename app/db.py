from contextlib import contextmanager
from pathlib import Path
import sqlite3
from typing import Any, Iterator

MIGRATION_DIR = Path(__file__).resolve().parent.parent / "migrations"

class Connection:
    def __init__(self, raw: Any, postgres: bool):
        self.raw = raw
        self.postgres = postgres

    def execute(self, sql: str, parameters: tuple = ()):
        return self.raw.execute(sql.replace("?", "%s") if self.postgres else sql, parameters)

    def one(self, sql: str, parameters: tuple = ()) -> dict | None:
        row = self.execute(sql, parameters).fetchone()
        return dict(row) if row is not None else None

    def all(self, sql: str, parameters: tuple = ()) -> list[dict]:
        return [dict(row) for row in self.execute(sql, parameters).fetchall()]

class Database:
    def __init__(self, url: str):
        self.url = url
        self.postgres = url.startswith(("postgresql://", "postgres://"))
        if not self.postgres:
            self.path = Path(url.removeprefix("sqlite:///")).expanduser().resolve()
            self.path.parent.mkdir(parents=True, exist_ok=True)

    @contextmanager
    def transaction(self, *, write: bool = False) -> Iterator[Connection]:
        if self.postgres:
            import psycopg
            from psycopg.rows import dict_row
            raw = psycopg.connect(self.url, row_factory=dict_row, connect_timeout=5)
        else:
            raw = sqlite3.connect(self.path, timeout=10)
            raw.row_factory = sqlite3.Row
            raw.execute("PRAGMA foreign_keys = ON")
            raw.execute("PRAGMA busy_timeout = 10000")
            raw.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        try:
            yield Connection(raw, self.postgres)
            raw.commit()
        except BaseException:
            raw.rollback()
            raise
        finally:
            raw.close()

    def migrate(self):
        with self.transaction(write=True) as conn:
            # Serialize schema initialization if multiple PostgreSQL workers start.
            if self.postgres:
                conn.execute("SELECT pg_advisory_xact_lock(718423290)")
            conn.execute("CREATE TABLE IF NOT EXISTS schema_migrations (version TEXT PRIMARY KEY)")
            current = {r["version"] for r in conn.all("SELECT version FROM schema_migrations")}
            for path in sorted(MIGRATION_DIR.glob("*.sql")):
                if path.name in current:
                    continue
                for statement in path.read_text(encoding="utf-8").split(";"):
                    if statement.strip():
                        conn.execute(statement)
                conn.execute("INSERT INTO schema_migrations(version) VALUES (?)", (path.name,))
