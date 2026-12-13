"""JARVIS sound pack (openpeon-jarvis, CC-BY-NC-4.0).

Готовые реплики по событиям: session.start, task.acknowledge,
task.complete, task.error, input.required, resource.limit.
"""
from __future__ import annotations

import random
from pathlib import Path

SOUND_DIR = Path(__file__).resolve().parent / "sounds"

PREFIX = {
    "session.start": "session_start",
    "task.acknowledge": "acknowledge",
    "task.complete": "complete",
    "task.error": "error",
    "input.required": "input",
    "resource.limit": "resource",
    "user.spam": "spam",
}

_cache = {}


def _files(event):
    prefix = PREFIX.get(event)
    if not prefix:
        return []
    if prefix not in _cache:
        en = sorted(SOUND_DIR.glob(f"{prefix}_*.ogg"))
        # оригинальный JARVIS-пак (ElevenLabs) в приоритете, RU — fallback
        _cache[prefix] = en or sorted((SOUND_DIR / "ru").glob(f"{prefix}_*.ogg"))
    return _cache[prefix]


def play(token, chat_id, thread_id, event, enabled=True):
    """Проигрывает случайную реплику события как voice-сообщение."""
    if not enabled:
        return
    files = _files(event)
    if not files:
        return
    from tgbot.telegram import api
    try:
        f = random.choice(files)
        params = {"chat_id": chat_id}
        if thread_id:
            params["message_thread_id"] = thread_id
        api(token, "sendVoice", params, timeout=30,
            files={"voice": (f.name, f.read_bytes(), "audio/ogg")})
    except Exception as e:
        print(f"sfx {event}: {e}", flush=True)
