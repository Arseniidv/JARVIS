"""Governance domain models and target execution contract."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Mapping, Protocol, runtime_checkable

from tgbot.domain.immutable import immutable_mapping
from tgbot.domain.security import Action, Principal
from tgbot.security.contracts import AuthorizationDecision, ExecutionContext


class AuthorityState(str, Enum):
    ALLOWED = "allowed"
    REQUIRES_APPROVAL = "requires_approval"
    DENIED = "denied"
    UNKNOWN = "unknown"


class RiskLevel(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class GovernanceDecision(str, Enum):
    ALLOW = "allow"
    APPROVAL_REQUIRED = "approval_required"
    DENY = "deny"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class ActionRequest:
    request_id: str
    user_id: str
    session_id: str
    tool_name: str
    operation: str
    arguments: Mapping[str, object]
    source: str
    created_at: datetime

    def __post_init__(self):
        object.__setattr__(
            self,
            "arguments",
            immutable_mapping(self.arguments),
        )


@dataclass(frozen=True)
class AuthorityDecision:
    state: AuthorityState
    reason: str
    required_permissions: frozenset[str]
    risk_level: RiskLevel
    approval_required: bool
    expires_at: datetime | None

    def __post_init__(self):
        object.__setattr__(
            self,
            "required_permissions",
            frozenset(self.required_permissions),
        )


@dataclass(frozen=True)
class GovernanceResult:
    decision: GovernanceDecision
    authority: AuthorityDecision
    reason: str
    approval_id: str | None
    audit_id: str
    evaluated_at: datetime


@dataclass(frozen=True)
class GovernanceAuditEvent:
    audit_id: str
    request_id: str
    user_id: str
    tool_name: str
    operation: str
    arguments_hash: str
    decision: GovernanceDecision
    authority_state: AuthorityState
    reason: str
    created_at: datetime


@runtime_checkable
class GovernanceEngineContract(Protocol):
    """Async execution-facing contract; legacy engine needs an adapter."""

    async def authorize(
        self,
        context: ExecutionContext,
        action: Action,
    ) -> AuthorizationDecision:
        ...

    async def consume_approval(
        self,
        *,
        approval_id: str,
        principal: Principal,
        action: Action,
    ) -> bool:
        ...
