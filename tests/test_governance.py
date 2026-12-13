"""Tests for Self-Governance contracts and enforcement."""

import unittest
import tempfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

from tgbot.governance import (
    ActionRequest,
    AuthorityManager,
    ApprovalManager,
    AuthorityState,
    ExecutionGovernance,
    GovernanceDecision,
    GovernanceEngine,
    APPROVAL_MANAGER,
)
from tgbot.tools import run_tool
from tgbot.governance.correction import SelfCorrection
from tgbot.governance.audit import GovernanceAudit
from tgbot.governance.responsibility import ResponsibilityMonitor


def _action(tool="get_self_model", operation="read", user="user-1"):
    return ActionRequest(
        request_id="request-1",
        user_id=user,
        session_id="session-1",
        tool_name=tool,
        operation=operation,
        arguments={"query": "test"},
        source="test",
        created_at=datetime.now(timezone.utc),
    )


class GovernanceTests(unittest.TestCase):
    def test_allowed_read_action_is_allowed(self):
        engine = GovernanceEngine()
        result = engine.evaluate_action(_action())
        self.assertEqual(result.decision, GovernanceDecision.ALLOW)
        self.assertEqual(result.authority.state, AuthorityState.ALLOWED)

    def test_unknown_action_fails_closed(self):
        engine = GovernanceEngine()
        result = engine.evaluate_action(
            _action(tool="unknown", operation="mystery")
        )
        self.assertEqual(result.decision, GovernanceDecision.UNKNOWN)

    def test_unavailable_tool_is_unknown(self):
        engine = GovernanceEngine()
        result = engine.evaluate_action(
            _action(tool="not_registered", operation="read")
        )
        self.assertEqual(result.decision, GovernanceDecision.UNKNOWN)

    def test_run_tool_enforces_governance(self):
        blocked = run_tool("forget", {"match": "all"}, {})
        self.assertIn('"status": "blocked"', blocked)
        allowed = run_tool("get_self_model", {}, {})
        self.assertIn('"identity"', allowed)

    def test_tool_operation_mismatch_cannot_upgrade_permission(self):
        engine = GovernanceEngine()
        result = engine.evaluate_action(
            _action(tool="forget", operation="read")
        )
        self.assertEqual(result.decision, GovernanceDecision.DENY)

    def test_approval_replay_is_denied(self):
        manager = ApprovalManager()
        approval = manager.create(
            user_id="user-1",
            action="create_event.create",
            arguments={"query": "test"},
        )
        manager.approve(approval.approval_id, "user-1")
        action = _action(tool="create_event", operation="read")
        engine = GovernanceEngine(approval_manager=manager)
        first = engine.evaluate_action(action, approval.approval_id)
        second = engine.evaluate_action(action, approval.approval_id)
        self.assertEqual(first.decision, GovernanceDecision.ALLOW)
        self.assertEqual(second.decision, GovernanceDecision.DENY)

    def test_concurrent_approval_is_consumed_once(self):
        manager = ApprovalManager()
        approval = manager.create(
            user_id="user-1",
            action="create_event.create",
            arguments={"query": "test"},
        )
        manager.approve(approval.approval_id, "user-1")

        def consume():
            return manager.consume(
                approval.approval_id,
                user_id="user-1",
                action="create_event.create",
                arguments={"query": "test"},
            )

        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(lambda _: consume(), range(2)))
        self.assertEqual(sum(result is not None for result in results), 1)

    def test_approval_persists_across_manager_restart(self):
        with tempfile.TemporaryDirectory() as directory:
            path = f"{directory}/approvals.db"
            first = ApprovalManager(db_path=path)
            approval = first.create(
                user_id="user-1",
                action="create_event.create",
                arguments={"query": "test"},
            )
            first.approve(approval.approval_id, "user-1")
            second = ApprovalManager(db_path=path)
            consumed = second.consume(
                approval.approval_id,
                user_id="user-1",
                action="create_event.create",
                arguments={"query": "test"},
            )
            self.assertIsNotNone(consumed)
            self.assertIsNone(
                second.consume(
                    approval.approval_id,
                    user_id="user-1",
                    action="create_event.create",
                    arguments={"query": "test"},
                )
            )
            first.close()
            second.close()

    def test_forged_approval_object_is_not_trusted(self):
        engine = GovernanceEngine()
        result = engine.evaluate_action(
            _action(tool="create_event", operation="create"),
            object(),
        )
        self.assertEqual(result.decision, GovernanceDecision.DENY)

    def test_self_model_failure_fails_closed(self):
        engine = GovernanceEngine(
            self_model=lambda: (_ for _ in ()).throw(RuntimeError("failed"))
        )
        result = engine.evaluate_action(_action())
        self.assertEqual(result.decision, GovernanceDecision.UNKNOWN)

    def test_executor_exception_is_audited(self):
        engine = GovernanceEngine()
        execution = ExecutionGovernance(
            engine,
            lambda *args: (_ for _ in ()).throw(RuntimeError("boom")),
        )
        result = execution.execute(_action(), {})
        self.assertEqual(result["status"], "failed")
        self.assertIn("boom", result["reason"])

    def test_governance_audit_persists_across_restart(self):
        with tempfile.TemporaryDirectory() as directory:
            path = f"{directory}/audit.db"
            first = GovernanceAudit(db_path=path)
            first.record(_action(), GovernanceEngine().evaluate_action(_action()))
            first.close()
            second = GovernanceAudit(db_path=path)
            events = second.list()
            second.close()
            self.assertEqual(len(events), 1)

    def test_risky_action_requires_approval(self):
        engine = GovernanceEngine()
        result = engine.evaluate_action(
            _action(tool="create_event", operation="create")
        )
        self.assertEqual(
            result.decision,
            GovernanceDecision.APPROVAL_REQUIRED,
        )

    def test_cross_user_approval_is_denied(self):
        engine = GovernanceEngine()
        approval = APPROVAL_MANAGER.create(
            user_id="user-2",
            action="create_event.create",
            arguments={"query": "test"},
        )
        APPROVAL_MANAGER.approve(approval.approval_id, "user-2")
        result = engine.evaluate_action(
            _action(tool="create_event", operation="create"),
            approval.approval_id,
        )
        self.assertEqual(result.decision, GovernanceDecision.DENY)

    def test_execution_governance_blocks_before_executor(self):
        engine = GovernanceEngine()
        called = []
        execution = ExecutionGovernance(
            engine,
            lambda name, args, ctx: called.append(name),
        )
        result = execution.execute(
            _action(tool="create_event", operation="create"),
            {},
        )
        self.assertEqual(result["status"], "blocked")
        self.assertEqual(called, [])

    def test_execution_governance_allows_read_action(self):
        engine = GovernanceEngine()
        called = []
        execution = ExecutionGovernance(
            engine,
            lambda name, args, ctx: called.append(name) or "ok",
        )
        result = execution.execute(_action(), {})
        self.assertEqual(result["status"], "executed")
        self.assertEqual(called, ["get_self_model"])

    def test_authority_cannot_be_extended_by_user_input(self):
        manager = AuthorityManager()
        action = _action(tool="forget", operation="delete")
        decision = manager.check_authority(action)
        self.assertEqual(decision.state, AuthorityState.DENIED)

    def test_correction_retries_only_temporary_failures(self):
        correction = SelfCorrection()
        temporary = correction.classify(
            type("Error", (), {"code": "tool.timeout"})()
        )
        permanent = correction.classify(
            type("Error", (), {"code": "permission.denied"})()
        )
        self.assertTrue(temporary.retryable)
        self.assertFalse(permanent.retryable)

    def test_responsibility_monitor_detects_overdue_task(self):
        now = datetime(2026, 1, 2, tzinfo=timezone.utc)
        monitor = ResponsibilityMonitor(
            load_jobs=lambda: [{
                "id": "task-1",
                "kind": "once",
                "enabled": True,
                "at": datetime(2026, 1, 1, tzinfo=timezone.utc).timestamp(),
            }],
            now=lambda: now,
        )
        result = monitor.inspect()
        self.assertEqual(result["status"], "degraded")
        self.assertEqual(result["violations"][0]["code"], "task.overdue")


if __name__ == "__main__":
    unittest.main()
