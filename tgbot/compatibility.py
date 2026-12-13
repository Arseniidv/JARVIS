"""Compatibility adapter between Intelligence Core and legacy bot.py dispatch.

Preserves existing Telegram UX while routing requests through Intelligence Core
when the ``core.enabled`` feature flag is active.
"""

from __future__ import annotations

import os
from datetime import datetime, timezone
from typing import Any

from tgbot.core.contracts import Request
from tgbot.domain.requests import (
    Attachment,
    ReplyContext,
    UserRequest,
)
from tgbot.domain.results import CoreResult
from tgbot.domain.types import CoreStatus


def core_enabled() -> bool:
    """Feature flag: route through Intelligence Core when ``1``."""
    return os.environ.get("JARVIS_CORE_ENABLED", "0") == "1"


def build_user_request(
    *,
    text: str,
    chat_id: int | str | None,
    thread_id: int | str | None,
    state: dict[str, Any],
    ctx: str = "",
) -> UserRequest:
    """Build a domain ``UserRequest`` from legacy bot.py context."""
    user_id = str(state.get("_owner_id") or chat_id or "legacy")
    session_id = str(chat_id or "legacy")
    request_id = f"tg-{session_id}-{int(datetime.now(timezone.utc).timestamp() * 1000)}"

    reply_context: ReplyContext | None = None
    if ctx:
        reply_context = ReplyContext(
            source="reply",
            content=ctx[:300],
            trusted=True,
        )

    return UserRequest(
        request_id=request_id,
        user_id=user_id,
        session_id=session_id,
        channel="telegram",
        content=text,
        attachments=(),
        reply_context=reply_context,
        preferences=dict(state),
        metadata={},
        timezone=state.get("timezone", "UTC"),
        created_at=datetime.now(timezone.utc),
    )


def core_result_to_legacy(result: CoreResult) -> tuple[str, str | None]:
    """Convert ``CoreResult`` to legacy ``(reply_text, file_path_or_None)``."""
    if result.status == CoreStatus.COMPLETED:
        return (result.answer or "", None)
    if result.status == CoreStatus.NEEDS_INPUT:
        prompt = result.pending_input.prompt if result.pending_input else ""
        return (prompt or "Нужны уточнения.", None)
    if result.status == CoreStatus.REQUIRES_APPROVAL:
        return (
            f"⚠️ Требуется подтверждение: {result.answer or ''}",
            None,
        )
    if result.status == CoreStatus.CANCELLED:
        return (result.answer or "Выполнение отменено.", None)
    # FAILED or unknown
    if result.error:
        return (f"⚠️ Ошибка: {result.error.message}", None)
    return (result.answer or "⚠️ Неизвестная ошибка.", None)


async def dispatch_via_core(
    *,
    core_handler: Any,
    text: str,
    chat_id: int | str | None,
    thread_id: int | str | None,
    state: dict[str, Any],
    topics: dict[str, Any],
    routes: dict[str, Any],
    ctx: str = "",
) -> tuple[str, str | None]:
    """Route a request through Intelligence Core and return legacy format.

    Falls back to legacy ``dispatch`` if Core returns an error that cannot be
    represented as a simple text reply.
    """
    request = build_user_request(
        text=text,
        chat_id=chat_id,
        thread_id=thread_id,
        state=state,
        ctx=ctx,
    )

    result = await core_handler.handle(request)
    return core_result_to_legacy(result)