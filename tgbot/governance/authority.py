"""Formal authority states derived from the Operating Charter."""
from __future__ import annotations

from datetime import datetime

from tgbot.charter import get_charter
from tgbot.governance.contracts import (
    AuthorityDecision,
    AuthorityState,
    RiskLevel,
)
from tgbot.governance.tool_policy import get_tool_policy


class AuthorityManager:
    def __init__(self, self_model=None):
        self._self_model = self_model

    def check_authority(self, action) -> AuthorityDecision:
        tool_name = action.tool_name
        policy = get_tool_policy(tool_name)
        if policy is None:
            return AuthorityDecision(
                state=AuthorityState.UNKNOWN,
                reason="Tool policy is not registered",
                required_permissions=frozenset(),
                risk_level=RiskLevel.MEDIUM,
                approval_required=True,
                expires_at=None,
            )
        operation = policy.operation
        if self._self_model:
            try:
                model = self._self_model()
            except Exception:
                return AuthorityDecision(
                    state=AuthorityState.UNKNOWN,
                    reason="Self-Model unavailable",
                    required_permissions=frozenset(),
                    risk_level=RiskLevel.MEDIUM,
                    approval_required=True,
                    expires_at=None,
                )
            if not isinstance(model, dict):
                return AuthorityDecision(
                    state=AuthorityState.UNKNOWN,
                    reason="Self-Model is incomplete",
                    required_permissions=frozenset(),
                    risk_level=RiskLevel.MEDIUM,
                    approval_required=True,
                    expires_at=None,
                )
            charter = model.get("operating_charter", {})
            capabilities = model.get("capabilities")
            if not isinstance(capabilities, list):
                return AuthorityDecision(
                    state=AuthorityState.UNKNOWN,
                    reason="Self-Model capabilities are incomplete",
                    required_permissions=frozenset(),
                    risk_level=RiskLevel.MEDIUM,
                    approval_required=True,
                    expires_at=None,
                )
            capability_names = {
                item.get("name")
                for item in capabilities
                if isinstance(item, dict)
            }
        else:
            charter = get_charter()
            capability_names = None
        if capability_names is not None and tool_name not in capability_names:
            return AuthorityDecision(
                state=AuthorityState.UNKNOWN,
                reason="Tool is unavailable in the current Self-Model",
                required_permissions=frozenset(),
                risk_level=RiskLevel.MEDIUM,
                approval_required=True,
                expires_at=None,
            )
        authority = charter.get("authority", {})

        if operation in ("launch", "open", "activate"):
            # Local application launch is LOW risk: reversible, user-visible,
            # and audited. Destructive or externally-visible actions still
            # require approval through their own operations.
            return AuthorityDecision(
                state=AuthorityState.ALLOWED,
                reason="Local application launch allowed by charter",
                required_permissions=frozenset({"computer.launch"}),
                risk_level=RiskLevel.LOW,
                approval_required=False,
                expires_at=None,
            )
        if operation == "read":
            return AuthorityDecision(
                state=AuthorityState.ALLOWED,
                reason="Self-Model is read-only",
                required_permissions=frozenset({"self_model.read"}),
                risk_level=RiskLevel.LOW,
                approval_required=False,
                expires_at=None,
            )
        if operation in ("delete", "remove", "disconnect", "revoke"):
            if not authority.get("delete_user_data", False):
                return AuthorityDecision(
                    state=AuthorityState.DENIED,
                    reason="Charter denies destructive user-data actions",
                    required_permissions=frozenset(),
                    risk_level=RiskLevel.CRITICAL,
                    approval_required=False,
                    expires_at=None,
                )
        if operation in (
            "modify",
            "write",
            "create",
            "send",
            "execute",
            "terminate",
        ):
            if not authority.get("use_registered_tools", False):
                return AuthorityDecision(
                    state=AuthorityState.DENIED,
                    reason="Charter denies registered tool use",
                    required_permissions=frozenset(),
                    risk_level=RiskLevel.HIGH,
                    approval_required=False,
                    expires_at=None,
                )
            if authority.get("execute_external_actions_without_approval", False):
                return AuthorityDecision(
                    state=AuthorityState.ALLOWED,
                    reason="External action is allowed by charter",
                    required_permissions=frozenset({"tool.execute"}),
                    risk_level=RiskLevel.HIGH,
                    approval_required=False,
                    expires_at=None,
                )
            return AuthorityDecision(
                state=AuthorityState.REQUIRES_APPROVAL,
                reason="External action requires user approval",
                required_permissions=frozenset({"tool.execute"}),
                risk_level=policy.risk_level,
                approval_required=True,
                expires_at=None,
            )
        return AuthorityDecision(
            state=AuthorityState.UNKNOWN,
            reason="No authority rule matches the action",
            required_permissions=frozenset(),
            risk_level=RiskLevel.MEDIUM,
            approval_required=True,
            expires_at=None,
        )
