"""Per-user persistent state for the HTTP API."""
from __future__ import annotations

import hashlib
from pathlib import Path

from tgbot.store import load_state, save_state


class UserStateStore:
    def __init__(self, root: str):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, user_id: str) -> Path:
        digest = hashlib.sha256(user_id.encode()).hexdigest()
        return self.root / f"{digest}.json"

    def load(self, user_id: str) -> dict:
        path = self._path(user_id)
        state = load_state(path)
        state["_state_path"] = str(path)
        state["_owner_id"] = user_id
        return state

    def save(self, user_id: str, state: dict) -> None:
        path = self._path(user_id)
        state["_state_path"] = str(path)
        state["_owner_id"] = user_id
        save_state(state)
