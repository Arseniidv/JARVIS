"""SQLite-backed server session store."""
from __future__ import annotations

import hashlib
import sqlite3
from pathlib import Path


class SQLiteSessionStore:
    def __init__(self, db_path: str):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS api_sessions("
            "token_hash TEXT PRIMARY KEY,"
            "user_id TEXT NOT NULL,"
            "expires_at INTEGER NOT NULL)"
        )
        self._db.execute(
            "CREATE INDEX IF NOT EXISTS idx_api_sessions_user "
            "ON api_sessions(user_id)"
        )
        self._db.commit()

    def save(self, token: str, user_id: str, expires_at: int) -> None:
        token_hash = hashlib.sha256(token.encode()).hexdigest()
        self._db.execute(
            "INSERT OR REPLACE INTO api_sessions"
            "(token_hash,user_id,expires_at) VALUES(?,?,?)",
            (token_hash, user_id, expires_at),
        )
        self._db.commit()

    def exists(self, token: str, now: int) -> bool:
        token_hash = hashlib.sha256(token.encode()).hexdigest()
        row = self._db.execute(
            "SELECT expires_at FROM api_sessions WHERE token_hash=?",
            (token_hash,),
        ).fetchone()
        return bool(row and row[0] > now)

    def revoke(self, token: str) -> None:
        token_hash = hashlib.sha256(token.encode()).hexdigest()
        self._db.execute(
            "DELETE FROM api_sessions WHERE token_hash=?",
            (token_hash,),
        )
        self._db.commit()
