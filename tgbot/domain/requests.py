"""User and automation request models."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Mapping

from tgbot.domain.immutable import immutable_mapping


@dataclass(frozen=True)
class Attachment:
    attachment_id: str
    kind: str
    name: str
    mime_type: str
    size_bytes: int
    storage_ref: str
    trusted: bool


@dataclass(frozen=True)
class ReplyContext:
    source: str
    content: str
    trusted: bool


@dataclass(frozen=True)
class UserRequest:
    request_id: str
    user_id: str
    session_id: str
    channel: str
    content: str
    attachments: tuple[Attachment, ...]
    reply_context: ReplyContext | None
    preferences: Mapping[str, object]
    metadata: Mapping[str, object]
    timezone: str
    created_at: datetime

    def __post_init__(self):
        object.__setattr__(self, "attachments", tuple(self.attachments))
        object.__setattr__(self, "preferences", immutable_mapping(self.preferences))
        object.__setattr__(self, "metadata", immutable_mapping(self.metadata))


@dataclass(frozen=True)
class AutomationRequest:
    task_id: str
    user_id: str
    session_id: str
    action: str
    payload: Mapping[str, object]
    policy_scope: str
    timeout_seconds: int
    trace_id: str

    def __post_init__(self):
        object.__setattr__(self, "payload", immutable_mapping(self.payload))
