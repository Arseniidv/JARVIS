"""Core and tool result models."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Mapping

from tgbot.domain.errors import JarvisError
from tgbot.domain.immutable import immutable_mapping
from tgbot.domain.security import Action, Principal
from tgbot.domain.types import ApprovalStatus, CoreStatus, RiskLevel, ToolStatus


@dataclass(frozen=True)
class Artifact:
    artifact_id: str
    kind: str
    storage_ref: str
    name: str
    mime_type: str
    metadata: Mapping[str, object]

    def __post_init__(self):
        object.__setattr__(self, "metadata", immutable_mapping(self.metadata))


@dataclass(frozen=True)
class NextAction:
    action_id: str
    label: str
    command: str | None
    requires_approval: bool


@dataclass(frozen=True)
class PendingInput:
    field: str
    prompt: str
    expected_schema: Mapping[str, object]

    def __post_init__(self):
        object.__setattr__(
            self,
            "expected_schema",
            immutable_mapping(self.expected_schema),
        )


@dataclass(frozen=True)
class PartialResult:
    step_id: str
    output: Mapping[str, object]

    def __post_init__(self):
        object.__setattr__(self, "output", immutable_mapping(self.output))


@dataclass(frozen=True)
class ApprovalRequest:
    approval_id: str
    workflow_id: str
    step_id: str
    requested_by: Principal
    confirmed_by: Principal | None
    action: Action
    arguments_hash: str
    resource_refs: tuple[str, ...]
    risk_level: RiskLevel
    status: ApprovalStatus
    one_time: bool
    expires_at: datetime
    created_at: datetime
    updated_at: datetime

    def __post_init__(self):
        object.__setattr__(self, "resource_refs", tuple(self.resource_refs))


@dataclass(frozen=True)
class CoreResult:
    request_id: str
    status: CoreStatus
    answer: str | None
    artifacts: tuple[Artifact, ...]
    next_actions: tuple[NextAction, ...]
    pending_input: PendingInput | None
    approval_requests: tuple[ApprovalRequest, ...]
    partial_results: tuple[PartialResult, ...]
    trace_id: str
    error: JarvisError | None

    def __post_init__(self):
        object.__setattr__(self, "artifacts", tuple(self.artifacts))
        object.__setattr__(self, "next_actions", tuple(self.next_actions))
        object.__setattr__(
            self,
            "approval_requests",
            tuple(self.approval_requests),
        )
        object.__setattr__(self, "partial_results", tuple(self.partial_results))


@dataclass(frozen=True)
class SideEffect:
    kind: str
    resource_ref: str
    outcome: str
    reconciliation_status: str


@dataclass(frozen=True)
class ToolResult:
    tool_name: str
    tool_version: str
    status: ToolStatus
    output: Mapping[str, object] | None
    error: JarvisError | None
    duration_ms: int
    retry_count: int
    side_effects: tuple[SideEffect, ...]
    idempotency_key: str | None
    trace_id: str

    def __post_init__(self):
        object.__setattr__(
            self,
            "output",
            immutable_mapping(self.output) if self.output is not None else None,
        )
        object.__setattr__(self, "side_effects", tuple(self.side_effects))
