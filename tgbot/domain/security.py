"""Trusted principal and action models."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping
from tgbot.domain.immutable import immutable_mapping

@dataclass(frozen=True)
class Principal:
    principal_id: str
    kind: str
    trusted_channel: str
    user_id: str
    session_id: str


@dataclass(frozen=True)
class Action:
    action_id: str
    capability: str
    arguments: Mapping[str, object]
    resource_refs: tuple[str, ...]
    tool_name: str | None = None

    def __post_init__(self):
        object.__setattr__(self, "arguments", immutable_mapping(self.arguments))
        object.__setattr__(self, "resource_refs", tuple(self.resource_refs))

        if not self.action_id.strip():
            raise ValueError("action_id must be a non-empty string.")
        if not self.capability.strip():
            raise ValueError("capability must be a non-empty string.")
    tool_name: str | None = None
    operation: str | None = None