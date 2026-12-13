"""Central Governance Engine."""
from __future__ import annotations

from tgbot.governance.audit import GOVERNANCE_AUDIT
from tgbot.governance.approvals import APPROVAL_MANAGER
from tgbot.governance.policy import ActionPolicyEngine


class GovernanceEngine:
    def __init__(
        self,
        policy=None,
        audit=None,
        self_model=None,
        approval_manager=None,
    ):
        if self_model is None:
            from tgbot.self_model import get_self_model

            self_model = get_self_model
        if policy is None:
            from tgbot.governance.authority import AuthorityManager
            from tgbot.governance.policy import ActionPolicyEngine

            policy = ActionPolicyEngine(
                authority=AuthorityManager(self_model=self_model),
                approval_manager=approval_manager or APPROVAL_MANAGER,
            )
        self.policy = policy or ActionPolicyEngine()
        if audit is None:
            audit = GOVERNANCE_AUDIT
        self.audit = audit

    def evaluate_action(self, action, approval_id=None):
        result = self.policy.evaluate(action, approval_id)
        self.audit.record(action, result)
        return result

    def check_authority(self, action):
        return self.policy.authority.check_authority(action)

    def get_governance_state(self):
        return {
            "decisions": len(self.audit.list()),
            "latest": (
                self.audit.list()[-1].decision.value
                if self.audit.list()
                else None
            ),
        }
