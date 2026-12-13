"""Phase F.3 — Execution Lifecycle: records, transitions, cancel, recovery."""

import os
import tempfile
import unittest

os.environ.setdefault("JARVIS_API_SESSION_SECRET", "test-import-secret")

from tgbot.executions import (
    BLOCKED,
    CANCELLED,
    COMPLETED,
    FAILED,
    INTERRUPTED,
    RUNNING,
    ExecutionManager,
    ExecutionStore,
)


class ExecutionManagerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db = os.path.join(self.temp.name, "exec.db")
        self.manager = ExecutionManager(db_path=self.db)

    def tearDown(self):
        self.manager.close()
        self.temp.cleanup()

    def _begin(self, **kw):
        params = dict(
            user_id="u1",
            tool_name="computer_is_running",
            operation="read",
            arguments={"name": "Safari"},
            describe="проверить процесс",
            channel="api",
        )
        params.update(kw)
        return self.manager.begin(**params)

    def test_begin_finish_completed(self):
        eid = self._begin()
        record = self.manager.get(eid)
        self.assertEqual(record["status"], RUNNING)
        self.assertEqual(record["user_id"], "u1")
        self.assertEqual(record["tool_name"], "computer_is_running")
        self.manager.finish(eid, {"status": "executed",
                                  "result": {"status": "running"}})
        record = self.manager.get(eid)
        self.assertEqual(record["status"], COMPLETED)
        self.assertIsNotNone(record["finished_at"])
        self.assertIn("running", record["result_summary"] or "")

    def test_blocked_and_failed_outcomes(self):
        eid1 = self._begin()
        self.manager.finish(eid1, {"status": "blocked",
                                   "reason": "approval required"})
        self.assertEqual(self.manager.get(eid1)["status"], BLOCKED)

        eid2 = self._begin()
        self.manager.finish(eid2, {"status": "failed",
                                   "reason": "boom"})
        record = self.manager.get(eid2)
        self.assertEqual(record["status"], FAILED)
        self.assertEqual(record["error"], "boom")

    def test_terminal_states_are_final(self):
        eid = self._begin()
        self.manager.finish(eid, {"status": "executed", "result": "ok"})
        # A second finish must not overwrite the terminal record.
        self.manager.finish(eid, {"status": "failed", "reason": "late"})
        self.assertEqual(self.manager.get(eid)["status"], COMPLETED)

    def test_list_filter_and_pagination(self):
        for _ in range(3):
            eid = self._begin()
            self.manager.finish(eid, {"status": "executed",
                                      "result": "ok"})
        pending = self._begin()
        items = self.manager.list("u1")
        self.assertEqual(len(items), 4)
        completed = self.manager.list("u1", status=COMPLETED)
        self.assertEqual(len(completed), 3)
        page = self.manager.list("u1", limit=2, offset=1)
        self.assertEqual(len(page), 2)
        # User isolation
        self.assertEqual(self.manager.list("u2"), [])

    def test_cancel_unsupported_for_running_without_hook(self):
        eid = self._begin()
        result = self.manager.request_cancel(eid, "u1")
        self.assertEqual(result["status"], "unsupported")
        self.assertEqual(self.manager.get(eid)["status"], RUNNING)

    def test_cancel_with_hook(self):
        eid = self._begin()
        called = []
        self.manager.register_cancel_hook(eid, lambda: called.append(1))
        result = self.manager.request_cancel(eid, "u1")
        self.assertEqual(result["status"], "cancelled")
        self.assertEqual(called, [1])
        self.assertEqual(self.manager.get(eid)["status"], CANCELLED)

    def test_cancel_terminal_is_honest(self):
        eid = self._begin()
        self.manager.finish(eid, {"status": "executed", "result": "ok"})
        result = self.manager.request_cancel(eid, "u1")
        self.assertEqual(result["status"], "already_finished")
        self.assertEqual(result["execution_status"], COMPLETED)

    def test_cancel_wrong_user(self):
        eid = self._begin()
        result = self.manager.request_cancel(eid, "intruder")
        self.assertEqual(result["status"], "invalid")

    def test_restart_recovery_marks_interrupted(self):
        eid = self._begin()
        self.manager.close()
        # Simulate restart: new manager on same DB + explicit recovery.
        recovered = ExecutionManager(db_path=self.db)
        self.addCleanup(recovered.close)
        recovered.recover()
        record = recovered.get(eid)
        self.assertEqual(record["status"], INTERRUPTED)
        self.assertIsNotNone(record["finished_at"])

    def test_arguments_stored_as_hash_and_preview(self):
        eid = self._begin(arguments={"path": "/tmp/x", "secret": "y"})
        record = self.manager.get(eid)
        self.assertEqual(len(record["arguments_hash"]), 64)
        self.assertIn("/tmp/x", record["arguments_preview"])


if __name__ == "__main__":
    unittest.main()
