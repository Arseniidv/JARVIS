"""Base contracts for all channel adapters."""

from __future__ import annotations

import abc
from dataclasses import dataclass
from datetime import datetime
from typing import Mapping, Protocol, runtime_checkable

from tgbot.domain.requests import Attachment, ReplyContext, UserRequest


@dataclass(frozen=True)
class ChannelEvent:
    """Raw event received from a channel."""

    event_id: str
    channel: str
    user_id: str
    session_id: str
    content: str
    attachments: tuple[Attachment, ...]
    reply_context: ReplyContext | None
    metadata: Mapping[str, object]
    created_at: datetime

    def __post_init__(self):
        object.__setattr__(self, "attachments", tuple(self.attachments))
        object.__setattr__(self, "metadata", dict(self.metadata))


@dataclass(frozen=True)
class ChannelReply:
    """Reply to deliver back to a channel."""

    event_id: str
    channel: str
    user_id: str
    session_id: str
    content: str
    attachments: tuple[str, ...]
    metadata: Mapping[str, object]

    def __post_init__(self):
        object.__setattr__(self, "attachments", tuple(self.attachments))
        object.__setattr__(self, "metadata", dict(self.metadata))


@runtime_checkable
class ChannelAdapter(Protocol):
    """Protocol every channel adapter must implement."""

    @property
    def channel_name(self) -> str:
        ...

    async def normalize(self, raw_event: object) -> ChannelEvent:
        """Convert a raw channel event into a normalized ChannelEvent."""
        ...

    async def deliver(self, reply: ChannelReply) -> None:
        """Deliver a ChannelReply back to the channel."""
        ...


class BaseChannelAdapter(abc.ABC):
    """Abstract base for channel adapters with shared helpers."""

    @property
    @abc.abstractmethod
    def channel_name(self) -> str:
        ...

    @abc.abstractmethod
    async def normalize(self, raw_event: object) -> ChannelEvent:
        ...

    @abc.abstractmethod
    async def deliver(self, reply: ChannelReply) -> None:
        ...


@dataclass(frozen=True)
class ChannelGatewayConfig:
    """Configuration for the ChannelGateway."""

    core_handler: object
    default_session_ttl_seconds: int = 86400


class ChannelGateway:
    """Routes normalized events to the Intelligence Core and delivers replies."""

    def __init__(
        self,
        *,
        adapters: tuple[ChannelAdapter, ...] = (),
        core_handler: object | None = None,
    ) -> None:
        self._adapters = {adapter.channel_name: adapter for adapter in adapters}
        self._core_handler = core_handler

    def register(self, adapter: ChannelAdapter) -> None:
        self._adapters[adapter.channel_name] = adapter

    def set_core_handler(self, handler: object) -> None:
        self._core_handler = handler

    async def handle_event(self, channel: str, raw_event: object) -> ChannelReply | None:
        adapter = self._adapters.get(channel)
        if adapter is None:
            return None

        event = await adapter.normalize(raw_event)

        if self._core_handler is None:
            return ChannelReply(
                event_id=event.event_id,
                channel=event.channel,
                user_id=event.user_id,
                session_id=event.session_id,
                content="Core handler is not configured.",
                attachments=(),
                metadata={},
            )

        request = UserRequest(
            request_id=event.event_id,
            user_id=event.user_id,
            session_id=event.session_id,
            channel=event.channel,
            content=event.content,
            attachments=event.attachments,
            reply_context=event.reply_context,
            preferences=dict(event.metadata),
            metadata=dict(event.metadata),
            timezone=event.metadata.get("timezone", "UTC"),
            created_at=event.created_at,
        )

        result = await self._core_handler.handle(request)

        artifact_refs = tuple(
            artifact.storage_ref for artifact in result.artifacts
        )

        return ChannelReply(
            event_id=event.event_id,
            channel=event.channel,
            user_id=event.user_id,
            session_id=event.session_id,
            content=result.answer or "",
            attachments=artifact_refs,
            metadata={
                "status": result.status.value,
                "trace_id": result.trace_id,
            },
        )