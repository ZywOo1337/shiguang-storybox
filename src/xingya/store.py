"""Small SQLite repository. Every write uses a separate transaction."""
import json
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path


def now():
    return datetime.now(timezone.utc).isoformat()


class Store:
    def __init__(self, data_dir: Path, recover_interrupted: bool = True):
        data_dir.mkdir(parents=True, exist_ok=True)
        self.path = data_dir / "xingya.sqlite3"
        self.lock = threading.RLock()
        with self.connection() as db:
            db.executescript("""
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS books (id TEXT PRIMARY KEY, content TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS jobs (id TEXT PRIMARY KEY, content TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS logs (id INTEGER PRIMARY KEY, book_id TEXT, timestamp TEXT, step TEXT, message TEXT);
                CREATE TABLE IF NOT EXISTS cache (key TEXT PRIMARY KEY, content TEXT NOT NULL);
            """)
            # Interrupted work cannot continue across process restarts.
            for row in db.execute("SELECT id,content FROM jobs").fetchall() if recover_interrupted else ():
                item = json.loads(row[1])
                if item["status"] in ("queued", "running"):
                    item.update(status="failed", message="任务被应用重启中断，请重新发起", error="任务被应用重启中断，请重新发起")
                    db.execute("UPDATE jobs SET content=? WHERE id=?", (json.dumps(item, ensure_ascii=False), row[0]))

    @contextmanager
    def connection(self):
        db = sqlite3.connect(self.path, timeout=20)
        db.execute("PRAGMA busy_timeout=20000")
        try:
            with db:
                yield db
        finally:
            db.close()

    def get(self, table, identity):
        if table not in {"books", "jobs", "cache"}:
            raise ValueError("Unknown table")
        column = "key" if table == "cache" else "id"
        with self.connection() as db:
            row = db.execute(f"SELECT content FROM {table} WHERE {column}=?", (identity,)).fetchone()
        return json.loads(row[0]) if row else None

    def put(self, table, identity, content):
        if table not in {"books", "jobs", "cache"}:
            raise ValueError("Unknown table")
        column = "key" if table == "cache" else "id"
        with self.lock, self.connection() as db:
            db.execute(f"INSERT OR REPLACE INTO {table} ({column},content) VALUES (?,?)", (identity, json.dumps(content, ensure_ascii=False)))

    def list_books(self):
        with self.connection() as db:
            items = [json.loads(row[0]) for row in db.execute("SELECT content FROM books")]
        return sorted(items, key=lambda x: x["updated_at"], reverse=True)

    def delete_book(self, identity):
        with self.lock, self.connection() as db:
            db.execute("DELETE FROM books WHERE id=?", (identity,))
            db.execute("DELETE FROM logs WHERE book_id=?", (identity,))

    def log(self, book_id, step, message):
        with self.lock, self.connection() as db:
            db.execute("INSERT INTO logs (book_id,timestamp,step,message) VALUES (?,?,?,?)", (book_id, now(), step, message))

    def logs(self, book_id):
        with self.connection() as db:
            return [dict(zip(("timestamp", "step", "message"), row)) for row in db.execute(
                "SELECT timestamp,step,message FROM logs WHERE book_id=? ORDER BY id", (book_id,))]
