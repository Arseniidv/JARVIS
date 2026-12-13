"""Self-Governance contracts and runtime."""
from __future__ import annotations

from tgbot.governance.authority import AuthorityManager
from tgbot.governance.audit import GOVERNANCE_AUDIT
from tgbot.governance.approvals import APPROVAL_MANAGER, ApprovalManager
from tgbot.governance.contracts import (
    ActionRequest,
    AuthorityDecision,
    AuthorityState,
    GovernanceDecision,
    GovernanceResult,
    RiskLevel,
)
from tgbot.governance.engine import GovernanceEngine
from tgbot.governance.execution import ExecutionGovernance
from tgbot.governance.policy import ActionPolicyEngine

__all__ = [
    "ActionPolicyEngine",
    "ActionRequest",
    "AuthorityDecision",
    "AuthorityManager",
    "GOVERNANCE_AUDIT",
    "ApprovalManager",
    "APPROVAL_MANAGER",
    "AuthorityState",
    "ExecutionGovernance",
    "GovernanceDecision",
    "GovernanceEngine",
    "GovernanceResult",
    "RiskLevel",
]
