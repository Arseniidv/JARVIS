"""Telegram long-polling loop — transport only, no business logic."""

from __future__ import annotations

import asyncio
import time
from typing import Any, Callable

from tgbot.channels.base import ChannelEvent, ChannelReply
from tgbot.channels.telegram.adapter import TelegramAdapter
from tgbot.config import OFFSET_PATH
from tgbot.telegram import api


class TelegramPoller:
    """Runs Telegram getUpdates long-polling and dispatches to a handler."""

    def __init__(
        self,
        *,
        token: str,
        chat_id: int,
        adapter: TelegramAdapter,
        on_event: Callable[[ChannelEvent], Any],
        timeout: int = 50,
    ) -> None:
        self._token = token
        self._chat_id = chat_id
        self._adapter = adapter
        self._on_event = on_event
        self._timeout = timeout
        self._offset = 0
        self._running = False

    @property
    def offset(self) -> int:
        return self._offset

    def load_offset(self) -> int:
        if OFFSET_PATH.exists():
            try:
                return int(OFFSET_PATH.read_text().strip())
            except ValueError:
                pass
        return 0

    def save_offset(self, value: int) -> None:
        OFFSET_PATH.parent.mkdir(parents=True, exist_ok=True)
        OFFSET_PATH.write_text(str(value))

    async def poll_once(self) -> None:
        """Single polling iteration."""
        resp = await asyncio.to_thread(
            api,
            self._token,
            "getUpdates",
            {
                "offset": self._offset,
                "timeout": self._timeout,
                "allowed_updates": '["message","callback_query"]',
            },
        )
        if not resp.get("ok"):
            return

        for upd in resp.get("result", []):
            self._offset = upd["update_id"] + 1
            self.save_offset(self._offset)

            cb = upd.get("callback_query")
            if cb:
                await asyncio.to_thread(self._on_callback, cb)
                continue

            event = await self._adapter.normalize(upd)
            if self._on_event:
                result = self._on_event(event)
                if asyncio.iscoroutine(result):
                    await result

    def _on_callback(self, cb: dict[str, Any]) -> None:
        """Handle callback queries (approvals, buttons)."""
        from tgbot import approvals
        from tgbot.telegram import handle_callback
        from tgbot.store import load_state

        state = load_state()
        if not approvals.respond(self._token, cb, state):
            handle_callback(self._token, cb, state)

    async def run_forever(self) -> None:
        """Run the polling loop until cancelled."""
        self._running = True
        self._offset = self.load_offset()
        while self._running:
            try:
                await self.poll_once()
            except Exception as exc:
                print(f"[poller] error: {exc}", flush=True)
                await asyncio.sleep(5)

    def stop(self) -> None:
        self._running = False