"""Phase F.2 — approval continuation: approve → execute stored action."""

import os
import tempfile
import unittest
import uuid
from unittest import mock

os.environ.setdefault("JARVIS_API_SESSION_SECRET", "test-import-secret")

from tgbot.governance.approvals import ApprovalManager
from tgbot.governance import continuation


class ApprovalContextTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.manager = ApprovalManager(
            db_path=os.path.join(self.temp.name, "approvals.db")
        )

    def tearDown(self):
        self.manager.close()
        self.temp.cleanup()

    def test_context_is_stored_and_listed(self):
        approval = self.manager.create(
            user_id="u1",
            action="computer_terminate_application.terminate",
            arguments={"name": "sleep"},
            context={
                "tool": "computer_terminate_application",
                "args": {"name": "sleep"},
                "describe": "завершить процесс «sleep»",
                "record": {"channel": "api"},
            },
        )
        context = self.manager.get_context(approval.approval_id)
        self.assertEqual(context["tool"], "computer_terminate_application")
        self.assertEqual(context["args"], {"name": "sleep"})
        details = self.manager.list_pending_details("u1")
        self.assertEqual(len(details), 1)
        self.assertEqual(details[0]["context"]["describe"],
                         "завершить процесс «sleep»")

    def test_legacy_rows_have_empty_context(self):
        approval = self.manager.create(
            user_id="u1", action="t.op", arguments={}
        )
        self.assertEqual(self.manager.get_context(approval.approval_id), {})


class ContinuationTests(unittest.TestCase):
    """Continuation runs the REAL run_tool pipeline so governance
    consume() enforces exact-argument, single-use semantics."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.manager = ApprovalManager(
            db_path=os.path.join(self.temp.name, "approvals.db")
        )
        for target in (
            "tgbot.governance.continuation.APPROVAL_MANAGER",
            "tgbot.governance.engine.APPROVAL_MANAGER",
        ):
            patcher = mock.patch(target, self.manager)
            patcher.start()
            self.addCleanup(patcher.stop)
        # /tmp is inside the computer-control ALLOWED_ROOTS sandbox
        # (tempfile.gettempdir() resolves to /var/folders — outside it).
        self.test_dir = f"/tmp/jarvis_f2_{uuid.uuid4().hex[:8]}"

    def tearDown(self):
        import shutil
        shutil.rmtree(self.test_dir, ignore_errors=True)
        self.manager.close()
        self.temp.cleanup()

    def _make_approved(self):
        approval = self.manager.create(
            user_id="u1",
            action="computer_create_directory.create",
            arguments={"path": self.test_dir},
            context={
                "tool": "computer_create_directory",
                "args": {"path": self.test_dir},
                "describe": f"создать папку «{self.test_dir}»",
                "record": {"channel": "api"},
            },
        )
        self.manager.approve(approval.approval_id, "u1")
        return approval

    def test_execute_approved_runs_stored_action_once(self):
        approval = self._make_approved()
        first = continuation.try_execute_approved(
            approval.approval_id, "u1"
        )
        self.assertEqual(first["status"], "executed")
        self.assertTrue(os.path.isdir(self.test_dir))
        self.assertIn("создать папку", first["summary"])

        # Approval consumed — second continuation must not re-execute.
        second = continuation.try_execute_approved(
            approval.approval_id, "u1"
        )
        self.assertEqual(second["status"], "not_approved")

    def test_pending_approval_is_not_executed(self):
        approval = self.manager.create(
            user_id="u1",
            action="computer_create_directory.create",
            arguments={"path": self.test_dir},
            context={"tool": "computer_create_directory",
                     "args": {"path": self.test_dir}},
        )
        result = continuation.try_execute_approved(
            approval.approval_id, "u1"
        )
        self.assertEqual(result["status"], "not_approved")
        self.assertFalse(os.path.exists(self.test_dir))

    def test_wrong_user_cannot_execute(self):
        approval = self._make_approved()
        result = continuation.try_execute_approved(
            approval.approval_id, "someone-else"
        )
        self.assertEqual(result["status"], "invalid")
        self.assertFalse(os.path.exists(self.test_dir))

    def test_tampered_arguments_fail_closed(self):
        """Approval is bound to exact args — a different arg set must be
        rejected by governance consume() even if context were swapped."""
        approval = self.manager.create(
            user_id="u1",
            action="computer_create_directory.create",
            arguments={"path": self.test_dir},
            context={
                "tool": "computer_create_directory",
                "args": {"path": "/tmp/should_not_exist_f2"},
            },
        )
        self.manager.approve(approval.approval_id, "u1")
        result = continuation.try_execute_approved(
            approval.approval_id, "u1"
        )
        # consume() compares the hash of the *executed* args against the
        # approved hash → mismatch → governance denies.
        self.assertNotEqual(result["status"], "executed")
        self.assertFalse(os.path.exists("/tmp/should_not_exist_f2"))

    def test_no_context_returns_none(self):
        approval = self.manager.create(
            user_id="u1", action="t.op", arguments={}
        )
        self.manager.approve(approval.approval_id, "u1")
        self.assertIsNone(
            continuation.try_execute_approved(approval.approval_id, "u1")
        )


if __name__ == "__main__":
    unittest.main()
