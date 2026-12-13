"""One-time device pairing codes delivered to the owner's Telegram.

Flow: the desktop client calls ``start`` → the server generates a short
code and sends it to the owner's Telegram chat → the user types the code
into the desktop app → ``complete`` exchanges it for a normal revocable
session. No long-lived secret ever lives on the client.
"""
from __future__ import annotations

import json
import secrets
import threading
import time
import uuid
from pathlib import Path


class PairingError(Exception):
    pass


class PairingExpiredError(PairingError):
    pass


class PairingManager:
    def __init__(self, *, ttl_seconds: int = 300, notify=None):
        self.ttl_seconds = ttl_seconds
        self._notify = notify
        # code -> expiry timestamp; codes are single-use
        self._pending: dict[str, float] = {}

    def _purge(self, now: float) -> None:
        expired = [c for c, exp in self._pending.items() if exp <= now]
        for code in expired:
            del self._pending[code]

    def start(self, *, now: float | None = None) -> dict:
        """Create a pairing code and deliver it via the notify callback.

        The code itself is never returned to the caller — possession of
        the owner's Telegram account is the authorization factor.
        """
        now = now if now is not None else time.time()
        self._purge(now)
        code = f"{secrets.randbelow(1_000_000):06d}"
        self._pending[code] = now + self.ttl_seconds
        if self._notify is not None:
            self._notify(code)
        return {
            "status": "code_sent",
            "expires_in": self.ttl_seconds,
        }

    def complete(self, code: str, *, now: float | None = None) -> bool:
        """Consume a valid code. Returns True on success (single-use)."""
        now = now if now is not None else time.time()
        self._purge(now)
        normalized = str(code).strip()
        if normalized in self._pending:
            del self._pending[normalized]
            return True
        return False

    def pending_count(self) -> int:
        self._purge(time.time())
        return len(self._pending)


DEFAULT_DEVICE_PAIRINGS_PATH = (
    Path.home() / ".cache" / "jarvis_device_pairings.json"
)


class DevicePairingStore:
    """File-backed device pairing requests shared by the API and bot
    processes (they run separately, so state must live on disk).

    Flow: ``create`` → owner taps ✅/❌ in Telegram (bot callback calls
    ``confirm``/``deny``) → client polls ``status`` → ``consume`` issues
    the session exactly once.
    """

    PENDING = "pending"
    CONFIRMED = "confirmed"
    DENIED = "denied"
    EXPIRED = "expired"
    UNKNOWN = "unknown"

    def __init__(
        self,
        path=None,
        *,
        ttl_seconds: int = 600,
        now=None,
    ):
        self.path = Path(path) if path else DEFAULT_DEVICE_PAIRINGS_PATH
        self.ttl_seconds = ttl_seconds
        self._now = now or time.time
        self._lock = threading.Lock()

    def _load(self) -> dict:
        try:
            data = json.loads(self.path.read_text())
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    def _save(self, data: dict) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data))
        tmp.replace(self.path)

    @staticmethod
    def _purge(data: dict, now: float) -> None:
        for key in [
            k
            for k, v in data.items()
            if float(v.get("expires_at", 0)) <= now
        ]:
            del data[k]

    def create(self) -> dict:
        now = self._now()
        with self._lock:
            data = self._load()
            self._purge(data, now)
            pairing_id = uuid.uuid4().hex
            expires_at = now + self.ttl_seconds
            data[pairing_id] = {
                "status": self.PENDING,
                "expires_at": expires_at,
            }
            self._save(data)
        return {
            "pairing_id": pairing_id,
            "expires_at": expires_at,
            "expires_in": self.ttl_seconds,
        }

    def _entry_status(self, entry: dict, now: float) -> str:
        if float(entry.get("expires_at", 0)) <= now:
            return self.EXPIRED
        return str(entry.get("status", self.PENDING))

    def status(self, pairing_id: str) -> str:
        now = self._now()
        with self._lock:
            entry = self._load().get(pairing_id)
        if entry is None:
            return self.UNKNOWN
        return self._entry_status(entry, now)

    def confirm(self, pairing_id: str) -> bool:
        """Mark a pending pairing confirmed (Telegram ✅ callback)."""
        return self._decide(pairing_id, self.CONFIRMED)

    def deny(self, pairing_id: str) -> bool:
        return self._decide(pairing_id, self.DENIED)

    def _decide(self, pairing_id: str, status: str) -> bool:
        now = self._now()
        with self._lock:
            data = self._load()
            entry = data.get(pairing_id)
            if entry is None or self._entry_status(entry, now) != self.PENDING:
                return False
            entry["status"] = status
            self._save(data)
            return True

    def consume(self, pairing_id: str) -> bool:
        """Single-use completion: True only for a confirmed, live entry."""
        now = self._now()
        with self._lock:
            data = self._load()
            entry = data.get(pairing_id)
            if entry is None or self._entry_status(entry, now) != self.CONFIRMED:
                return False
            del data[pairing_id]
            self._save(data)
            return True
