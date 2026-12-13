"""Canonical conversation and message store shared by all channels.

One SQLite database (~/.cache/tg_jarvis.db) holds ``conversations`` and
``messages``. Every channel writes the same rows; ``channel`` records where a
message originated without fragmenting history.
"""
from __future__ import annotations

import json
import os
import sqlite3
import time
import uuid
from pathlib import Path

from tgbot.knowledge import DB_PATH

PRIMARY_CONVERSATION_TITLE = "General"


def _db_path() -> Path:
    override = os.environ.get("JARVIS_DB_PATH")
    return Path(override) if override else DB_PATH


def _connect():
    path = _db_path()
    path.parent.mkdir(exist_ok=True)
    conn = sqlite3.connect(str(path), check_same_thread=False)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS conversations(
            id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL,
            title TEXT NOT NULL DEFAULT '',
            channel TEXT NOT NULL DEFAULT 'api',
            created_at REAL NOT NULL,
            updated_at REAL NOT NULL,
            archived INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS messages(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            conversation_id TEXT NOT NULL
                REFERENCES conversations(id) ON DELETE CASCADE,
            user_id TEXT NOT NULL,
            role TEXT NOT NULL,
            content TEXT NOT NULL,
            channel TEXT NOT NULL,
            ts REAL NOT NULL,
            metadata TEXT NOT NULL DEFAULT '{}');
        CREATE INDEX IF NOT EXISTS idx_messages_conv
            ON messages(conversation_id, id);
        CREATE INDEX IF NOT EXISTS idx_conv_user
            ON conversations(user_id, updated_at);
        """
    )
    return conn


def _row_to_conversation(row) -> dict:
    return {
        "id": row[0],
        "user_id": row[1],
        "title": row[2],
        "channel": row[3],
        "created_at": row[4],
        "updated_at": row[5],
        "archived": bool(row[6]),
    }


def _row_to_message(row) -> dict:
    try:
        metadata = json.loads(row[7] or "{}")
    except (TypeError, json.JSONDecodeError):
        metadata = {}
    return {
        "id": str(row[0]),
        "conversation_id": row[1],
        "user_id": row[2],
        "role": row[3],
        "content": row[4],
        "channel": row[5],
        "ts": row[6],
        "metadata": metadata,
    }


def create_conversation(
    user_id: str,
    *,
    title: str = "",
    channel: str = "api",
) -> dict:
    conn = _connect()
    try:
        conv_id = uuid.uuid4().hex
        now = time.time()
        conn.execute(
            "INSERT INTO conversations"
            "(id,user_id,title,channel,created_at,updated_at,archived)"
            " VALUES(?,?,?,?,?,?,0)",
            (conv_id, str(user_id), title, channel, now, now),
        )
        conn.commit()
        return get_conversation(conv_id, user_id=str(user_id))
    finally:
        conn.close()


def get_conversation(conversation_id: str, *, user_id: str | None = None):
    conn = _connect()
    try:
        query = (
            "SELECT id,user_id,title,channel,created_at,updated_at,archived"
            " FROM conversations WHERE id=?"
        )
        params = [conversation_id]
        if user_id is not None:
            query += " AND user_id=?"
            params.append(str(user_id))
        row = conn.execute(query, params).fetchone()
        return _row_to_conversation(row) if row else None
    finally:
        conn.close()


def list_conversations(user_id: str, *, include_archived: bool = False):
    conn = _connect()
    try:
        query = (
            "SELECT id,user_id,title,channel,created_at,updated_at,archived"
            " FROM conversations WHERE user_id=?"
        )
        params = [str(user_id)]
        if not include_archived:
            query += " AND archived=0"
        query += " ORDER BY updated_at DESC"
        rows = conn.execute(query, params).fetchall()
        return [_row_to_conversation(row) for row in rows]
    finally:
        conn.close()


def touch_conversation(conversation_id: str) -> None:
    conn = _connect()
    try:
        conn.execute(
            "UPDATE conversations SET updated_at=? WHERE id=?",
            (time.time(), conversation_id),
        )
        conn.commit()
    finally:
        conn.close()


def ensure_primary_conversation(user_id: str, *, channel: str = "api"):
    """Return the user's shared 'primary' conversation, creating it once.

    The primary conversation is the cross-channel thread: messages from
    Telegram and desktop land in the same place.
    """
    conn = _connect()
    try:
        row = conn.execute(
            "SELECT id FROM conversations"
            " WHERE user_id=? AND title=? AND archived=0"
            " ORDER BY created_at LIMIT 1",
            (str(user_id), PRIMARY_CONVERSATION_TITLE),
        ).fetchone()
        if row:
            return row[0]
        conv_id = uuid.uuid4().hex
        now = time.time()
        conn.execute(
            "INSERT INTO conversations"
            "(id,user_id,title,channel,created_at,updated_at,archived)"
            " VALUES(?,?,?,?,?,?,0)",
            (conv_id, str(user_id), PRIMARY_CONVERSATION_TITLE,
             channel, now, now),
        )
        conn.commit()
        return conv_id
    finally:
        conn.close()


def record_message(
    conversation_id: str,
    *,
    user_id: str,
    role: str,
    content: str,
    channel: str,
    metadata: dict | None = None,
) -> dict:
    conn = _connect()
    try:
        cursor = conn.execute(
            "INSERT INTO messages"
            "(conversation_id,user_id,role,content,channel,ts,metadata)"
            " VALUES(?,?,?,?,?,?,?)",
            (
                conversation_id,
                str(user_id),
                role,
                str(content)[:8000],
                channel,
                time.time(),
                json.dumps(metadata or {}, ensure_ascii=False),
            ),
        )
        conn.execute(
            "UPDATE conversations SET updated_at=? WHERE id=?",
            (time.time(), conversation_id),
        )
        conn.commit()
        message_id = cursor.lastrowid
        row = conn.execute(
            "SELECT id,conversation_id,user_id,role,content,channel,ts,metadata"
            " FROM messages WHERE id=?",
            (message_id,),
        ).fetchone()
        return _row_to_message(row)
    finally:
        conn.close()


def list_messages(
    conversation_id: str,
    *,
    user_id: str | None = None,
    before_id: int | None = None,
    limit: int = 50,
):
    conn = _connect()
    try:
        if get_conversation(conversation_id, user_id=user_id) is None:
            return []
        query = (
            "SELECT id,conversation_id,user_id,role,content,channel,ts,metadata"
            " FROM messages WHERE conversation_id=?"
        )
        params = [conversation_id]
        if before_id is not None:
            query += " AND id<?"
            params.append(int(before_id))
        query += " ORDER BY id DESC LIMIT ?"
        params.append(max(1, min(int(limit), 200)))
        rows = conn.execute(query, params).fetchall()
        return [_row_to_message(row) for row in reversed(rows)]
    finally:
        conn.close()


def record_exchange(
    user_id: str,
    *,
    channel: str,
    user_text: str,
    assistant_text: str | None,
    metadata: dict | None = None,
    conversation_id: str | None = None,
):
    """Record a full user→assistant exchange in the canonical store."""
    conv_id = conversation_id or ensure_primary_conversation(
        user_id, channel=channel
    )
    record_message(
        conv_id,
        user_id=user_id,
        role="user",
        content=user_text,
        channel=channel,
        metadata=metadata,
    )
    if assistant_text:
        record_message(
            conv_id,
            user_id=user_id,
            role="assistant",
            content=assistant_text,
            channel=channel,
            metadata=metadata,
        )
    return conv_id
