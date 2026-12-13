"""Telegram transport adapter — normalizes updates into ChannelEvent."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Any

from tgbot.channels.base import ChannelAdapter, ChannelEvent, ChannelReply
from tgbot.domain.requests import Attachment, ReplyContext
from tgbot.telegram import api, send_text, send_file, send_voice


class TelegramAdapter(ChannelAdapter):
    """Adapts Telegram updates to JARVIS channel protocol."""

    channel_name = "telegram"

    def __init__(self, token: str, chat_id: int) -> None:
        self._token = token
        self._chat_id = chat_id

    async def normalize(self, raw_event: dict[str, Any]) -> ChannelEvent:
        msg = raw_event.get("message", {}) or {}
        sender = msg.get("from", {}) or {}
        chat = msg.get("chat", {}) or {}

        event_id = str(raw_event.get("update_id", 0))
        user_id = str(sender.get("id", chat.get("id", 0)))
        session_id = str(chat.get("id", self._chat_id))
        thread_id = msg.get("message_thread_id")

        text = (msg.get("text") or "").strip()
        attachments: tuple[Attachment, ...] = ()

        if not text:
            for kind in ("voice", "audio", "video_note"):
                media = msg.get(kind)
                if media and media.get("file_id"):
                    attachments = (
                        Attachment(
                            attachment_id=media["file_id"],
                            kind=kind,
                            name=media.get("file_name", f"{kind}.bin"),
                            mime_type=media.get("mime_type", "application/octet-stream"),
                            size_bytes=int(media.get("file_size", 0)),
                            storage_ref=media["file_id"],
                            trusted=False,
                        ),
                    )
                    break

        reply_context = None
        rt = msg.get("reply_to_message") or {}
        quote = (rt.get("text") or rt.get("caption") or "").strip()
        if quote:
            reply_context = ReplyContext(
                source="reply",
                content=quote[:300],
                trusted=True,
            )

        return ChannelEvent(
            event_id=event_id,
            channel=self.channel_name,
            user_id=user_id,
            session_id=session_id,
            content=text,
            attachments=attachments,
            reply_context=reply_context,
            metadata={
                "chat_id": str(chat.get("id", "")),
                "thread_id": str(thread_id) if thread_id else "",
                "message_id": str(msg.get("message_id", "")),
            },
            created_at=datetime.now(timezone.utc),
        )

    async def deliver(self, reply: ChannelReply) -> None:
        thread_id = reply.metadata.get("thread_id") or None
        target_thread = int(thread_id) if thread_id and thread_id.isdigit() else None

        if reply.attachments:
            for file_path in reply.attachments:
                await asyncio.to_thread(
                    send_file,
                    self._token,
                    reply.user_id,
                    file_path,
                    target_thread,
                )

        if reply.content:
            await asyncio.to_thread(
                send_text,
                self._token,
                reply.user_id,
                reply.content,
                target_thread,
            )

            if reply.metadata.get("voice_mode"):
                await asyncio.to_thread(
                    send_voice,
                    self._token,
                    reply.user_id,
                    reply.content,
                    target_thread,
                )