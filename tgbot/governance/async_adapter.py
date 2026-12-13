
"""Async adapter between ToolExecutor and the legacy Governance engine."""
from __future__ import annotations

import asyncio
from collections.abc import Mapping
from datetime import datetime, timezone

from tgbot.domain.security import Action
from tgbot.governance.approvals import APPROVAL_MANAGER
from tgbot.governance.contracts import ActionRequest, GovernanceDecision
from tgbot.governance.engine import GovernanceEngine
from tgbot.governance.tool_policy import get_tool_policy
from tgbot.security.contracts import AuthorizationDecision


class AsyncGovernanceAdapter:
    """Expose the legacy Governance engine through the async contract."""

    def __init__(
        self,
        engine: GovernanceEngine | None = None,
        approval_manager=None,
    ):
        self._approval_manager = approval_manager or APPROVAL_MANAGER
        self._engine = engine or GovernanceEngine(
            approval_manager=self._approval_manager
        )

    async def authorize(self, context, action: Action) -> AuthorizationDecision:
        if not action.tool_name:
            return self._denied("Action has no registered tool name")

        legacy_action = self._build_legacy_action(context, action)

        # The existing Governance engine is synchronous.
        result = await asyncio.to_thread(
            self._engine.evaluate_action,
            legacy_action,
        )

        authority = result.authority
        decision = result.decision

        if decision == GovernanceDecision.ALLOW:
            allow = True
            approval_required = False
            deny_reason = None

        elif decision == GovernanceDecision.APPROVAL_REQUIRED:
            allow = False
            approval_required = True
            deny_reason = result.reason or "Approval is required"

        else:
            allow = False
            approval_required = False
            deny_reason = result.reason or "Governance denied the action"

        return AuthorizationDecision(
            allow=allow,
            deny_reason=deny_reason,
            approval_required=approval_required,
            permissions=frozenset(
                getattr(authority, "required_permissions", ()) or ()
            ),
            scope=f"tool:{action.tool_name}",
            expires_at=getattr(authority, "expires_at", None),
            audit_id=result.audit_id,
            approval_id=result.approval_id,
        )

    async def consume_approval(
        self,
        approval_id: str,
        principal,
        action: Action,
    ) -> bool:
        if not action.tool_name:
            return False

        policy = get_tool_policy(action.tool_name)
        if policy is None:
            return False

        operation = (
            policy.get("operation")
            if isinstance(policy, Mapping)
            else getattr(policy, "operation", None)
        )

        if not operation:
            return False

        # The operation is taken from the server-side policy,
        # never from planner-supplied arguments.
        return bool(
            await asyncio.to_thread(
                self._approval_manager.consume,
                approval_id=approval_id,
                user_id=principal.user_id,
                action=f"{action.tool_name}.{operation}",
                arguments=dict(action.arguments),
            )
        )

    @staticmethod
    def _build_legacy_action(context, action: Action) -> ActionRequest:
        policy = get_tool_policy(action.tool_name)

        operation = (
            policy.get("operation")
            if isinstance(policy, Mapping)
            else getattr(policy, "operation", None)
        ) if policy is not None else "unknown"

        return ActionRequest(
            request_id=context.request_id,
            user_id=context.principal.user_id,
            session_id=context.session_id,
            tool_name=action.tool_name,
            operation=operation or "unknown",
            arguments=dict(action.arguments),
            source=context.principal.trusted_channel,
            created_at=datetime.now(timezone.utc),
        )

    @staticmethod
    def _denied(reason: str) -> AuthorizationDecision:
        return AuthorizationDecision(
            allow=False,
            deny_reason=reason,
            approval_required=False,
            permissions=frozenset(),
            scope="unknown",
            expires_at=None,
            audit_id="",
            approval_id=None,
        )
