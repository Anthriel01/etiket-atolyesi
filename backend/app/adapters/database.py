import json
import sqlite3
import threading
import time
import uuid
from pathlib import Path

from app.domain.errors import NotFound

SCHEMA = """
CREATE TABLE IF NOT EXISTS audio_sources(
  id TEXT PRIMARY KEY, kind TEXT, path TEXT, text_field TEXT, label TEXT, added_at REAL);
CREATE TABLE IF NOT EXISTS image_projects(id TEXT PRIMARY KEY, path TEXT, label TEXT, added_at REAL);
CREATE TABLE IF NOT EXISTS marks(
  source_id TEXT, key TEXT, status TEXT, PRIMARY KEY(source_id, key));
CREATE TABLE IF NOT EXISTS edits(
  id INTEGER PRIMARY KEY, source_id TEXT, key TEXT, old TEXT, new TEXT,
  author TEXT, created_at REAL, applied_at REAL);
CREATE INDEX IF NOT EXISTS edits_open ON edits(source_id, applied_at);
CREATE TABLE IF NOT EXISTS suggestions(
  id INTEGER PRIMARY KEY, kind TEXT, target_id TEXT, key TEXT, payload TEXT,
  author TEXT, note TEXT, status TEXT, created_at REAL);
"""


class Database:
    """One WAL connection guarded by a lock: a single local user needs no pool."""

    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._db = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.execute("PRAGMA synchronous=FULL")
        self._db.executescript(SCHEMA)

    def rows(self, sql: str, *args) -> list[dict]:
        with self._lock:
            return [dict(r) for r in self._db.execute(sql, args)]

    def run(self, sql: str, *args) -> int:
        with self._lock:
            return self._db.execute(sql, args).lastrowid or 0

    def close(self) -> None:
        with self._lock:
            self._db.close()


class _PathRepo:
    table: str
    missing: str

    def __init__(self, db: Database):
        self._db = db

    def list(self) -> list[dict]:
        return self._db.rows(f"SELECT * FROM {self.table} ORDER BY added_at")

    def get(self, id: str) -> dict:
        rows = self._db.rows(f"SELECT * FROM {self.table} WHERE id=?", id)
        if not rows:
            raise NotFound(self.missing)
        return rows[0]

    def remove(self, id: str) -> None:
        self.get(id)
        self._db.run(f"DELETE FROM {self.table} WHERE id=?", id)


class AudioSourceRepo(_PathRepo):
    table = "audio_sources"
    missing = "Ses kaynağı bulunamadı."

    def add(self, kind: str, path: str, text_field: str | None, label: str) -> dict:
        same = self._db.rows(
            "SELECT * FROM audio_sources WHERE kind=? AND path=? AND text_field IS ?", kind, path, text_field
        )
        if same:
            return same[0]
        id = uuid.uuid4().hex[:10]
        self._db.run(
            "INSERT INTO audio_sources VALUES(?,?,?,?,?,?)", id, kind, path, text_field, label, time.time()
        )
        return self.get(id)


class ImageProjectRepo(_PathRepo):
    table = "image_projects"
    missing = "Görsel projesi bulunamadı."

    def add(self, path: str, label: str) -> dict:
        same = self._db.rows("SELECT * FROM image_projects WHERE path=?", path)
        if same:
            return same[0]
        id = uuid.uuid4().hex[:10]
        self._db.run("INSERT INTO image_projects VALUES(?,?,?,?)", id, path, label, time.time())
        return self.get(id)


class ReviewRepo:
    """Edits and review marks of audio records."""

    def __init__(self, db: Database):
        self._db = db

    def marks(self, source_id: str) -> dict[str, str]:
        rows = self._db.rows("SELECT key,status FROM marks WHERE source_id=?", source_id)
        return {r["key"]: r["status"] for r in rows}

    def mark(self, source_id: str, key: str, status: str) -> None:
        self._db.run("INSERT OR REPLACE INTO marks VALUES(?,?,?)", source_id, key, status)

    def add_edit(self, source_id: str, key: str, old: str, new: str, author: str) -> None:
        self._db.run(
            "INSERT INTO edits(source_id,key,old,new,author,created_at) VALUES(?,?,?,?,?,?)",
            source_id, key, old, new, author, time.time(),
        )

    def open_edits(self, source_id: str) -> list[dict]:
        return self._db.rows(
            "SELECT * FROM edits WHERE source_id=? AND applied_at IS NULL ORDER BY id", source_id
        )

    def close_edits(self, source_id: str, up_to: int) -> None:
        self._db.run(
            "UPDATE edits SET applied_at=? WHERE source_id=? AND applied_at IS NULL AND id<=?",
            time.time(), source_id, up_to,
        )

    def drop_edit(self, id: int) -> None:
        self._db.run("DELETE FROM edits WHERE id=? AND applied_at IS NULL", id)


class SuggestionRepo:
    def __init__(self, db: Database):
        self._db = db

    def add(self, kind: str, target_id: str, key: str, payload: dict, author: str, note: str) -> dict:
        id = self._db.run(
            "INSERT INTO suggestions(kind,target_id,key,payload,author,note,status,created_at)"
            " VALUES(?,?,?,?,?,?,'open',?)",
            kind, target_id, key, json.dumps(payload, ensure_ascii=False), author, note, time.time(),
        )
        return self.get(id)

    def get(self, id: int) -> dict:
        rows = self._db.rows("SELECT * FROM suggestions WHERE id=?", id)
        if not rows:
            raise NotFound("Öneri bulunamadı.")
        return self._out(rows[0])

    def list(self, **filters: str | None) -> list[dict]:
        used = {k: v for k, v in filters.items() if v is not None}
        where = " AND ".join(f"{k}=?" for k in used) or "1"
        rows = self._db.rows(f"SELECT * FROM suggestions WHERE {where} ORDER BY id", *used.values())
        return [self._out(r) for r in rows]

    def resolve(self, id: int, status: str) -> None:
        self._db.run("UPDATE suggestions SET status=? WHERE id=?", status, id)

    @staticmethod
    def _out(row: dict) -> dict:
        return {**row, "payload": json.loads(row["payload"])}
