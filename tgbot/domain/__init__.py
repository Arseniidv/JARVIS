"""Immutable domain models and application contracts for JARVIS V2.0."""
from __future__ import annotations

from tgbot.domain.contracts import RequestHandler
from tgbot.domain.errors import JarvisError
from tgbot.domain.requests import (
    Attachment,
    AutomationRequest,
    ReplyContext,
    UserRequest,
)
from tgbot.domain.security import Action, Principal
from tgbot.domain.results import (
    ApprovalRequest,
    Artifact,
    CoreResult,
    NextAction,
    PartialResult,
    PendingInput,
    ToolResult,
)
from tgbot.domain.types import (
    ApprovalStatus,
    CoreStatus,
    MemoryKind,
    MemoryScope,
    RiskLevel,
    TaskKind,
    TaskState,
    ToolStatus,
    WorkflowState,
)

__all__ = [
    "Action",
    "ApprovalRequest",
    "ApprovalStatus",
    "Artifact",
    "Attachment",
    "AutomationRequest",
    "CoreResult",
    "CoreStatus",
    "JarvisError",
    "MemoryKind",
    "MemoryScope",
    "NextAction",
    "PartialResult",
    "PendingInput",
    "Principal",
    "ReplyContext",
    "RequestHandler",
    "RiskLevel",
    "TaskKind",
    "TaskState",
    "ToolResult",
    "ToolStatus",
    "UserRequest",
    "WorkflowState",
]
