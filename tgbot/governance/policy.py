"""Action Policy Engine for concrete tool calls."""
from __future__ import annotations

from datetime import datetime, timezone
from tgbot.governance.authority import AuthorityManager
from tgbot.governance.contracts import (
    AuthorityState,
    GovernanceDecision,
    GovernanceResult,
)
from tgbot.governance.tool_policy import get_tool_policy


class ActionPolicyEngine:
    def __init__(self, authority=None, approval_manager=None, now=None):
        self.authority = authority or AuthorityManager()
        self.approvals = approval_manager
        self._now = now or (lambda: datetime.now(timezone.utc))

    def evaluate(self, action, approval_id=None) -> GovernanceResult:
        approval = None
        authority = self.authority.check_authority(action)
        if authority.state == AuthorityState.DENIED:
            return self._result(
                action,
                GovernanceDecision.DENY,
                authority,
                authority.reason,
            )
        if authority.state == AuthorityState.UNKNOWN:
            return self._result(
                action,
                GovernanceDecision.UNKNOWN,
                authority,
                authority.reason,
            )
        if authority.state == AuthorityState.REQUIRES_APPROVAL:
            if approval_id is None or self.approvals is None:
                return self._result(
                    action,
                    GovernanceDecision.APPROVAL_REQUIRED,
                    authority,
                    authority.reason,
                )
            tool_policy = get_tool_policy(action.tool_name)
            approval = self.approvals.consume(
                approval_id,
                user_id=action.user_id,
                action=f"{action.tool_name}.{tool_policy.operation}",
                arguments=action.arguments,
            )
            if approval is None:
                return self._result(
                    action,
                    GovernanceDecision.DENY,
                    authority,
                    "Approval is invalid, expired, or already consumed",
                )
        return self._result(
            action,
            GovernanceDecision.ALLOW,
            authority,
            "Action allowed by authority policy",
            approval,
        )

    def _result(
        self,
        action,
        decision,
        authority,
        reason,
        approval=None,
    ):
        return GovernanceResult(
            decision=decision,
            authority=authority,
            reason=reason,
            approval_id=approval.approval_id if approval else None,
            audit_id=f"gov-{action.request_id}",
            evaluated_at=self._now(),
        )
