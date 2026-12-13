"""Device registry — paired devices and their capabilities.

Devices are rows in SQLite: a stable ``device_id``, an owner ``user_id``,
a bearer ``token`` (stored hashed) for heartbeats, declared capabilities
and a last-seen timestamp. The API host itself is exposed as a built-in
``local`` device whose capabilities mirror the ``computer_*`` toolset —
its liveness is implicit while the API process runs.

Honesty rule: ``online`` is derived from ``last_seen`` freshness, never
asserted. A device that stops heartbeating flips to ``offline``.
"""
from __future__ import annotations

import hashlib
import json
import secrets
import sqlite3
import threading
import time
import uuid
from pathlib import Path

from tgbot.config import DEVICES_DB_PATH

ONLINE_WINDOW_SECONDS = 120

# Capabilities of the built-in local device: the computer_* toolset that
# the backend can execute on this host through the governance pipeline.
LOCAL_CAPABILITIES = [
    "computer.list_applications",
    "computer.is_running",
    "computer.launch_application",
    "computer.quit_application",
    "computer.close_application",
    "computer.list_processes",
    "computer.list_directory",
    "computer.read_file",
    "computer.write_file",
    "computer.create_directory",
]


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class DeviceStore:
    def __init__(self, db_path=None):
        path = str(db_path or DEVICES_DB_PATH)
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS devices("
            "device_id TEXT PRIMARY KEY,"
            "user_id TEXT NOT NULL,"
            "name TEXT NOT NULL,"
            "platform TEXT NOT NULL DEFAULT '',"
            "kind TEXT NOT NULL DEFAULT 'agent',"
            "capabilities TEXT NOT NULL DEFAULT '[]',"
            "token_hash TEXT,"
            "status TEXT NOT NULL DEFAULT 'offline',"
            "last_seen REAL,"
            "created_at REAL NOT NULL)"
        )
        self._db.commit()

    def insert(self, record: dict) -> None:
        self._db.execute(
            "INSERT INTO devices(device_id,user_id,name,platform,kind,"
            "capabilities,token_hash,status,last_seen,created_at) "
            "VALUES(?,?,?,?,?,?,?,?,?,?)",
            (record["device_id"], record["user_id"], record["name"],
             record.get("platform", ""), record.get("kind", "agent"),
             json.dumps(record.get("capabilities") or [],
                        ensure_ascii=False),
             record.get("token_hash"), record.get("status", "offline"),
             record.get("last_seen"), record["created_at"]),
        )
        self._db.commit()

    def get(self, device_id: str):
        row = self._db.execute(
            "SELECT * FROM devices WHERE device_id=?", (device_id,)
        ).fetchone()
        return self._row(row) if row else None

    def get_by_token(self, token: str):
        row = self._db.execute(
            "SELECT * FROM devices WHERE token_hash=?",
            (_hash_token(token),),
        ).fetchone()
        return self._row(row) if row else None

    def list(self, user_id: str):
        rows = self._db.execute(
            "SELECT * FROM devices WHERE user_id=? ORDER BY created_at",
            (str(user_id),),
        ).fetchall()
        return [self._row(r) for r in rows]

    def find_local(self, user_id: str):
        for d in self.list(user_id):
            if d["kind"] == "local":
                return d
        return None

    def token_matches(self, device_id: str, token: str) -> bool:
        row = self._db.execute(
            "SELECT token_hash FROM devices WHERE device_id=?",
            (device_id,),
        ).fetchone()
        if row is None or not row[0]:
            return False
        return secrets.compare_digest(row[0], _hash_token(token))

    def update(self, device_id: str, fields: dict) -> None:
        cols = ",".join(f"{k}=?" for k in fields)
        self._db.execute(
            f"UPDATE devices SET {cols} WHERE device_id=?",
            (*fields.values(), device_id),
        )
        self._db.commit()

    @staticmethod
    def _row(row) -> dict:
        keys = ("device_id", "user_id", "name", "platform", "kind",
                "capabilities", "token_hash", "status", "last_seen",
                "created_at")
        data = dict(zip(keys, row))
        try:
            data["capabilities"] = json.loads(data["capabilities"])
        except (TypeError, ValueError):
            data["capabilities"] = []
        data.pop("token_hash", None)
        return data


class DeviceManager:
    def __init__(self, db_path=None, store=None):
        self._store = store or DeviceStore(db_path)
        self._lock = threading.Lock()

    # -- built-in local device -------------------------------------------

    def ensure_local_device(self, user_id: str) -> dict:
        """The API host acts as a local device with computer_* tools."""
        with self._lock:
            existing = self._store.find_local(user_id)
            if existing is not None:
                self._store.update(existing["device_id"], {
                    "last_seen": time.time(),
                    "status": "online",
                })
                return self._store.get(existing["device_id"])
            record = {
                "device_id": f"local-{user_id}",
                "user_id": str(user_id),
                "name": "This Mac",
                "platform": "macos",
                "kind": "local",
                "capabilities": list(LOCAL_CAPABILITIES),
                "status": "online",
                "last_seen": time.time(),
                "created_at": time.time(),
            }
            self._store.insert(record)
            return self._store.get(record["device_id"])

    # -- agent devices ----------------------------------------------------

    def register(self, *, user_id, name: str, platform: str = "",
                 capabilities: list | None = None) -> dict:
        token = secrets.token_urlsafe(24)
        record = {
            "device_id": uuid.uuid4().hex,
            "user_id": str(user_id),
            "name": name or platform or "device",
            "platform": platform,
            "kind": "agent",
            "capabilities": capabilities or [],
            "token_hash": _hash_token(token),
            "status": "offline",
            "last_seen": None,
            "created_at": time.time(),
        }
        with self._lock:
            self._store.insert(record)
        device = self._store.get(record["device_id"])
        device["token"] = token  # returned once, never stored plain
        return device

    def heartbeat(self, device_id: str, token: str) -> dict | None:
        device = self._store.get(device_id)
        if device is None or device.get("kind") == "local":
            return None
        if not self._store.token_matches(device_id, token):
            return None
        self._store.update(device_id, {
            "last_seen": time.time(),
            "status": "online",
        })
        return self._store.get(device_id)

    def list(self, user_id: str) -> list[dict]:
        self.ensure_local_device(user_id)
        now = time.time()
        devices = []
        for d in self._store.list(user_id):
            online = (
                d["status"] == "online"
                and d["last_seen"] is not None
                and now - d["last_seen"] < ONLINE_WINDOW_SECONDS
            )
            d["online"] = online
            devices.append(d)
        return devices

    def capabilities(self) -> dict:
        return {"local": list(LOCAL_CAPABILITIES)}


DEVICES = DeviceManager()
