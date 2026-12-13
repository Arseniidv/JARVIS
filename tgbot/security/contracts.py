"""Minimal Security Contract used before the full policy engine is implemented."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol, runtime_checkable

from tgbot.domain.security import Action, Principal


@dataclass(frozen=True)
class SecurityContext:
    principal: Principal
    trace_id: str
    request_id: str
    workflow_id: str | None
    step_id: str | None
    policy_scope: str


@dataclass(frozen=True)
class AuthorizationDecision:
    allow: bool
    deny_reason: str | None
    approval_required: bool
    permissions: frozenset[str]
    scope: str
    expires_at: datetime | None
    audit_id: str
    approval_id: str | None = None

    def __post_init__(self):
        object.__setattr__(self, "permissions", frozenset(self.permissions))


@dataclass(frozen=True)
class CancellationToken:
    token_id: str
    cancelled: bool


@dataclass(frozen=True)
class ExecutionContext:
    trace_id: str
    request_id: str
    workflow_id: str | None
    step_id: str | None
    principal: Principal
    session_id: str
    permissions: frozenset[str]
    idempotency_key: str | None
    deadline: datetime | None
    cancellation_token: CancellationToken | None

    def __post_init__(self):
        object.__setattr__(self, "permissions", frozenset(self.permissions))


@runtime_checkable
class SecurityEngine(Protocol):
    async def authorize(
        self,
        principal: Principal,
        action: Action,
        context: SecurityContext,
    ) -> AuthorizationDecision:
        ...
