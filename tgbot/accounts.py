"""Canonical user identity across channels.

Every authenticated channel resolves to one canonical ``user_id``. Today the
canonical id is the owner's Telegram user id; the ``user_links`` table keeps
the mapping explicit so future channels/providers can link accounts without
changing call sites.
"""
from __future__ import annotations

import os
import sqlite3
import time
from pathlib import Path

from tgbot.config import read_env_file
from tgbot.knowledge import DB_PATH


def _db_path() -> Path:
    override = os.environ.get("JARVIS_DB_PATH")
    return Path(override) if override else DB_PATH


def _db():
    path = _db_path()
    path.parent.mkdir(exist_ok=True)
    conn = sqlite3.connect(str(path), check_same_thread=False)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS user_links(
            channel TEXT NOT NULL,
            external_id TEXT NOT NULL,
            canonical_user_id TEXT NOT NULL,
            created_at REAL NOT NULL,
            PRIMARY KEY(channel, external_id));
        """
    )
    return conn


def owner_external_id() -> str:
    """Telegram user id of the bot owner from env/config."""
    cfg = read_env_file()
    return str(
        os.environ.get("TELEGRAM_USER_ID")
        or cfg.get("TELEGRAM_USER_ID")
        or os.environ.get("TELEGRAM_CHAT_ID")
        or cfg.get("TELEGRAM_CHAT_ID")
        or ""
    )


def link(channel: str, external_id: str, canonical_user_id: str) -> None:
    conn = _db()
    try:
        conn.execute(
            "INSERT OR REPLACE INTO user_links"
            "(channel,external_id,canonical_user_id,created_at)"
            " VALUES(?,?,?,?)",
            (channel, str(external_id), str(canonical_user_id), time.time()),
        )
        conn.commit()
    finally:
        conn.close()


def resolve(channel: str, external_id: str) -> str | None:
    """Return the canonical user id linked to a channel identity, if any."""
    conn = _db()
    try:
        row = conn.execute(
            "SELECT canonical_user_id FROM user_links"
            " WHERE channel=? AND external_id=?",
            (channel, str(external_id)),
        ).fetchone()
        return row[0] if row else None
    finally:
        conn.close()


def canonical_user_id(channel: str, external_id: str) -> str:
    """Resolve a channel identity to the canonical user id.

    Telegram identities are already canonical (the Telegram user id is the
    account id). Unknown channels fall back to their external id so callers
    never lose isolation.
    """
    if channel == "telegram":
        return str(external_id)
    linked = resolve(channel, external_id)
    if linked is not None:
        return linked
    if channel == "desktop":
        owner = owner_external_id()
        if owner:
            return owner
    return str(external_id)


def ensure_owner_link() -> None:
    """Link the configured owner identity; safe to call repeatedly."""
    owner = owner_external_id()
    if owner:
        link("telegram", owner, owner)
