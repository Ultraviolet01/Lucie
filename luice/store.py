"""SQLite storage: who the users are, what Lucie remembers about them, and recent chat.

One connection shared by the whole program, guarded by a lock. Every change is committed at once.
Deleting a user removes everything stored about them.
"""
from __future__ import annotations

import json
import sqlite3
import threading
import time
from typing import Any

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    user_key   TEXT PRIMARY KEY,           -- "<channel>:<chat id>", e.g. "telegram:12345"
    profile    TEXT NOT NULL DEFAULT '{}', -- JSON object of remembered facts
    session    TEXT NOT NULL DEFAULT '{}', -- JSON object: where the conversation is, settings, last results
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS messages (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_key   TEXT NOT NULL REFERENCES users(user_key) ON DELETE CASCADE,
    role       TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
    content    TEXT NOT NULL,
    created_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS messages_by_user ON messages(user_key, id);
"""

MAX_MESSAGE_CHARS = 4000


def _as_dict(raw: str) -> dict[str, Any]:
    try:
        value = json.loads(raw)
    except (TypeError, ValueError):
        return {}
    return value if isinstance(value, dict) else {}


class Store:
    def __init__(self, path: str = ":memory:"):
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._lock = threading.Lock()
        with self._lock:
            self._db.execute("PRAGMA foreign_keys = ON")
            self._db.execute("PRAGMA busy_timeout = 5000")
            if path != ":memory:":
                self._db.execute("PRAGMA journal_mode = WAL")
            self._db.executescript(SCHEMA)

    def close(self) -> None:
        with self._lock:
            self._db.close()

    # -- users ---------------------------------------------------------------------------
    def ensure_user(self, user_key: str) -> None:
        with self._lock, self._db:
            self._db.execute("INSERT OR IGNORE INTO users (user_key, created_at) VALUES (?, ?)",
                             (user_key, time.time()))

    def exists(self, user_key: str) -> bool:
        with self._lock:
            return self._db.execute("SELECT 1 FROM users WHERE user_key = ?", (user_key,)).fetchone() is not None

    def profile(self, user_key: str) -> dict[str, Any]:
        return self._read(user_key, "profile")

    def session(self, user_key: str) -> dict[str, Any]:
        return self._read(user_key, "session")

    def update_profile(self, user_key: str, changes: dict[str, Any]) -> dict[str, Any]:
        """Set the given keys (a None value removes a key) and return the new profile."""
        return self._update(user_key, "profile", changes)

    def update_session(self, user_key: str, changes: dict[str, Any]) -> dict[str, Any]:
        """Same as update_profile, for the conversation state and settings."""
        return self._update(user_key, "session", changes)

    def sessions_with(self, setting: str) -> list[tuple[str, dict[str, Any]]]:
        """(user_key, session) for every user whose session has a value for `setting`."""
        with self._lock:
            rows = self._db.execute("SELECT user_key, session FROM users WHERE session LIKE ?",
                                    (f'%"{setting}"%',)).fetchall()
        found = [(r["user_key"], _as_dict(r["session"])) for r in rows]
        return [(k, s) for k, s in found if s.get(setting)]

    def _read(self, user_key: str, column: str) -> dict[str, Any]:
        with self._lock:
            row = self._db.execute(f"SELECT {column} FROM users WHERE user_key = ?", (user_key,)).fetchone()
        return _as_dict(row[column]) if row else {}

    def _update(self, user_key: str, column: str, changes: dict[str, Any]) -> dict[str, Any]:
        """Read and write under one lock, so two updates can't overwrite each other."""
        with self._lock, self._db:
            row = self._db.execute(f"SELECT {column} FROM users WHERE user_key = ?", (user_key,)).fetchone()
            if not row:
                return {}
            current = _as_dict(row[column])
            for key, value in changes.items():
                if value is None:
                    current.pop(key, None)
                else:
                    current[key] = value
            self._db.execute(f"UPDATE users SET {column} = ? WHERE user_key = ?",
                             (json.dumps(current, ensure_ascii=False), user_key))
            return current

    def delete_user(self, user_key: str) -> bool:
        """Remove the user, their profile and their messages. False if there was no such user."""
        with self._lock, self._db:
            return self._db.execute("DELETE FROM users WHERE user_key = ?", (user_key,)).rowcount > 0

    # -- messages ------------------------------------------------------------------------
    def add_message(self, user_key: str, role: str, content: str, now: float | None = None) -> bool:
        """Store a message for an existing user. False (nothing stored) if the user was deleted."""
        with self._lock, self._db:
            return self._db.execute(
                "INSERT INTO messages (user_key, role, content, created_at) "
                "SELECT ?, ?, ?, ? WHERE EXISTS (SELECT 1 FROM users WHERE user_key = ?)",
                (user_key, role, content[:MAX_MESSAGE_CHARS], time.time() if now is None else now, user_key),
            ).rowcount > 0

    def recent_messages(self, user_key: str, limit: int = 10) -> list[dict[str, str]]:
        with self._lock:
            rows = self._db.execute(
                "SELECT role, content FROM messages WHERE user_key = ? ORDER BY id DESC LIMIT ?",
                (user_key, limit)).fetchall()
        return [{"role": r["role"], "content": r["content"]} for r in reversed(rows)]

    def prune_messages(self, older_than_days: float, now: float | None = None) -> int:
        cutoff = (time.time() if now is None else now) - older_than_days * 86400
        with self._lock, self._db:
            return self._db.execute("DELETE FROM messages WHERE created_at < ?", (cutoff,)).rowcount
