"""SQLite session storage for chat history persistence."""

import shutil
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

DB_PATH = Path(__file__).parent / "data" / "sessions.db"
DATA_DIR = Path(__file__).parent / "data"


def _get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


@contextmanager
def _db():
    conn = _get_conn()
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db():
    """Create sessions table if it doesn't exist."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with _db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS sessions (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                thread_id TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_messages_session ON messages(session_id)")


def create_session(thread_id: str, title: str) -> dict:
    """Create a new session and return it."""
    now = datetime.now(timezone.utc).isoformat()
    session_id = str(uuid.uuid4())
    with _db() as conn:
        conn.execute(
            "INSERT INTO sessions (id, title, thread_id, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
            (session_id, title, thread_id, now, now),
        )
    return {"id": session_id, "title": title, "thread_id": thread_id, "created_at": now, "updated_at": now}


def add_message(session_id: str, role: str, content: str):
    """Add a message to a session."""
    now = datetime.now(timezone.utc).isoformat()
    with _db() as conn:
        conn.execute(
            "INSERT INTO messages (session_id, role, content, created_at) VALUES (?, ?, ?, ?)",
            (session_id, role, content, now),
        )
        conn.execute("UPDATE sessions SET updated_at = ? WHERE id = ?", (now, session_id))


def update_session_title(session_id: str, title: str):
    """Update session title."""
    now = datetime.now(timezone.utc).isoformat()
    with _db() as conn:
        conn.execute("UPDATE sessions SET title = ?, updated_at = ? WHERE id = ?", (title, now, session_id))


def list_sessions(limit: int = 50) -> list[dict]:
    """List sessions ordered by most recent."""
    with _db() as conn:
        rows = conn.execute(
            "SELECT id, title, thread_id, created_at, updated_at FROM sessions ORDER BY updated_at DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return [dict(r) for r in rows]


def get_session(session_id: str) -> dict | None:
    """Get a session with its messages."""
    with _db() as conn:
        row = conn.execute("SELECT * FROM sessions WHERE id = ?", (session_id,)).fetchone()
        if not row:
            return None
        messages = conn.execute(
            "SELECT role, content, created_at FROM messages WHERE session_id = ? ORDER BY id",
            (session_id,),
        ).fetchall()
    result = dict(row)
    result["messages"] = [dict(m) for m in messages]
    return result


def delete_session(session_id: str) -> bool:
    """Delete a session, its messages, and its data directory."""
    thread_id = None
    with _db() as conn:
        row = conn.execute("SELECT thread_id FROM sessions WHERE id = ?", (session_id,)).fetchone()
        if row:
            thread_id = row["thread_id"]
        conn.execute("PRAGMA foreign_keys = ON")
        cur = conn.execute("DELETE FROM sessions WHERE id = ?", (session_id,))
        conn.execute("DELETE FROM messages WHERE session_id = ?", (session_id,))
    # Remove data directory for this thread
    if thread_id:
        thread_dir = DATA_DIR / thread_id
        if thread_dir.is_dir():
            shutil.rmtree(thread_dir, ignore_errors=True)
    return cur.rowcount > 0


def get_session_files(session_id: str) -> list[dict] | None:
    """List all files generated for a session's thread."""
    with _db() as conn:
        row = conn.execute("SELECT thread_id FROM sessions WHERE id = ?", (session_id,)).fetchone()
    if not row:
        return None
    thread_dir = DATA_DIR / row["thread_id"]
    if not thread_dir.is_dir():
        return []
    files = []
    for p in sorted(thread_dir.rglob("*")):
        if p.is_file():
            rel = "/" + str(p.relative_to(thread_dir))
            files.append({
                "path": rel,
                "size": p.stat().st_size,
                "modified": datetime.fromtimestamp(p.stat().st_mtime, tz=timezone.utc).isoformat(),
            })
    return files


def read_session_file(session_id: str, file_path: str) -> str | None:
    """Read a file generated for a session's thread."""
    with _db() as conn:
        row = conn.execute("SELECT thread_id FROM sessions WHERE id = ?", (session_id,)).fetchone()
    if not row:
        return None
    # Sanitize: strip leading slash, block traversal
    clean = file_path.lstrip("/")
    if ".." in clean:
        return None
    target = (DATA_DIR / row["thread_id"] / clean).resolve()
    thread_dir = (DATA_DIR / row["thread_id"]).resolve()
    if not str(target).startswith(str(thread_dir)):
        return None
    if target.is_file():
        return target.read_text(errors="replace")
    return None
