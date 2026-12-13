"""Controlled tool execution through Governance."""
from __future__ import annotations

from tgbot.governance.contracts import GovernanceDecision


class ExecutionGovernance:
    def __init__(self, governance, executor):
        self.governance = governance
        self.executor = executor

    def execute(self, action, context, approval=None):
        decision = self.governance.evaluate_action(action, approval)
        if decision.decision != GovernanceDecision.ALLOW:
            return {
                "status": "blocked",
                "decision": decision.decision.value,
                "reason": decision.reason,
                "audit_id": decision.audit_id,
            }
        try:
            result = self.executor(action.tool_name, action.arguments, context)
            if not isinstance(result, (str, dict, list, tuple)):
                raise TypeError("Executor result has unsupported structure")
            self.governance.audit.record_result(
                action,
                decision.decision.value,
                result,
            )
            return {
                "status": "executed",
                "decision": decision.decision.value,
                "result": result,
                "audit_id": decision.audit_id,
            }
        except Exception as exc:
            self.governance.audit.record_result(
                action,
                decision.decision.value,
                None,
                error={
                    "type": type(exc).__name__,
                    "message": str(exc),
                },
            )
            return {
                "status": "failed",
                "decision": decision.decision.value,
                "reason": str(exc),
                "audit_id": decision.audit_id,
            }
      