import sqlite3
from contextlib import contextmanager, nullcontext
import os
import psycopg
from pathlib import Path

from .config import database_path


class Database:
    def __init__(self, path: str | None = None):
        self.path = path or os.getenv("DATABASE_URL") or database_path()
        self.postgres = self.path.startswith(("postgresql://", "postgres://"))
        if self.postgres:
            with self.connect(write=True) as conn:
                conn.executescript(Path(__file__).with_name("schema_postgres.sql").read_text())
            return
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as conn:
            conn.executescript(Path(__file__).with_name("schema.sql").read_text())

    @contextmanager
    def connect(self, write: bool = False):
        if self.postgres:
            with psycopg.connect(self.path, connect_timeout=15, row_factory=postgres_row) as raw:
                if write:
                    # Preserve SQLite's serialized read/validate/write transaction semantics.
                    raw.execute("SELECT pg_advisory_xact_lock(7340291)")
                yield PostgresConnection(raw)
            return
        conn = sqlite3.connect(self.path, timeout=15)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("PRAGMA journal_mode=WAL")
        try:
            if write:
                conn.execute("BEGIN IMMEDIATE")
            yield conn
            conn.commit()
        except BaseException:
            conn.rollback()
            raise
        finally:
            conn.close()


    def bulk(self, conn):
        return conn.raw.pipeline() if self.postgres else nullcontext()


class Record(dict):
    def __getitem__(self, key):
        if isinstance(key, int):
            return list(self.values())[key]
        return super().__getitem__(key)


def postgres_row(cursor):
    names = [column.name for column in cursor.description] if cursor.description else []
    return lambda values: Record(zip(names, values))


class PostgresConnection:
    def __init__(self, raw):
        self.raw = raw

    def execute(self, sql, parameters=()):
        return self.raw.execute(sql.replace("?", "%s"), parameters)

    def executescript(self, sql):
        return self.raw.execute(sql, prepare=False)
