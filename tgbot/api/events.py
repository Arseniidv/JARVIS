"""Per-user event bus feeding the /api/ws WebSocket endpoint.

Channels publish events; connected sockets for the same canonical user
receive them. Events are best-effort realtime notifications — REST stays
the source of truth, so a dropped event never loses data.
"""
from __future__ import annotations

import asyncio
import json
import time
import uuid
from typing import Any


class EventBus:
    def __init__(self):
        self._subscribers: dict[str, set[asyncio.Queue]] = {}
        self._loop: asyncio.AbstractEventLoop | None = None

    def subscribe(self, user_id: str) -> asyncio.Queue:
        queue: asyncio.Queue = asyncio.Queue(maxsize=256)
        self._subscribers.setdefault(str(user_id), set()).add(queue)
        try:
            self._loop = asyncio.get_running_loop()
        except RuntimeError:
            pass
        return queue

    def unsubscribe(self, user_id: str, queue: asyncio.Queue) -> None:
        subs = self._subscribers.get(str(user_id))
        if subs is not None:
            subs.discard(queue)
            if not subs:
                del self._subscribers[str(user_id)]

    def publish(
        self,
        user_id: str,
        event_type: str,
        data: dict[str, Any] | None = None,
    ) -> dict:
        """Broadcast an event to all sockets of a user. Thread-safe."""
        event = {
            "id": uuid.uuid4().hex,
            "type": event_type,
            "ts": time.time(),
            "user_id": str(user_id),
            "data": data or {},
        }
        loop = self._loop
        if loop is None or loop.is_closed():
            return event
        for queue in list(self._subscribers.get(str(user_id), ())):
            try:
                loop.call_soon_threadsafe(_safe_put, queue, event)
            except RuntimeError:
                continue
        return event


def _safe_put(queue: asyncio.Queue, event: dict) -> None:
    try:
        queue.put_nowait(event)
    except asyncio.QueueFull:
        pass


def dumps_event(event: dict) -> str:
    return json.dumps(event, ensure_ascii=False)
