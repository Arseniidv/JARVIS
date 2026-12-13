"""Tests for Projects, Devices and Automations runtimes."""

import json
import sqlite3
import tempfile
import time
import unittest
from datetime import datetime, timedelta
from pathlib import Path

from tgbot import automations, devices, projects


def _tmp_db(name: str) -> str:
    return str(Path("/tmp") / f"jarvis_test_{name}_{time.time_ns()}.db")


class ProjectsTests(unittest.TestCase):
    def setUp(self):
        self.manager = projects.ProjectManager(db_path=_tmp_db("proj"))
        self.root = Path(tempfile.mkdtemp(dir="/tmp"))
        (self.root / "src").mkdir()
        (self.root / "src" / "main.py").write_text(
            "def main():\n    print('hello jarvis')\n"
        )
        (self.root / "README.md").write_text("# Demo\n")
        (self.root / "package.json").write_text(
            json.dumps({"name": "demo", "dependencies": {"react": "1"}})
        )
        (self.root / "node_modules").mkdir()
        (self.root / "node_modules" / "junk.js").write_text("x")

    def test_register_index_analysis_search(self):
        project = self.manager.register(
            user_id="u1", name="demo", path=str(self.root),
        )
        self.assertEqual(project["status"], "ready")
        self.assertGreaterEqual(project["file_count"], 3)

        analysis = self.manager.analysis(project["id"], "u1")
        self.assertIn("python", analysis["languages"])
        self.assertTrue(
            any(m["ecosystem"] == "node"
                for m in analysis["manifests"])
        )
        self.assertIn("main.py", analysis["entry_candidates"])
        self.assertEqual(analysis["readme"], "README.md")

        # node_modules must be excluded from the index
        tree = self.manager.tree(project["id"], "u1")
        paths = [f["path"] for f in tree["files"]]
        self.assertNotIn("node_modules/junk.js", paths)

        # filename search
        by_name = self.manager.search(project["id"], "u1", "main.py")
        self.assertTrue(any(r["kind"] == "filename"
                            for r in by_name["results"]))
        # content search
        by_content = self.manager.search(
            project["id"], "u1", "hello jarvis",
        )
        self.assertTrue(any(
            r["kind"] == "content" and r["line"] == 2
            for r in by_content["results"]
        ))

    def test_user_isolation_and_delete(self):
        project = self.manager.register(
            user_id="u1", name="demo", path=str(self.root),
        )
        self.assertIsNone(self.manager.get(project["id"], "u2"))
        self.assertIsNone(self.manager.analysis(project["id"], "u2"))
        self.assertIsNone(self.manager.search(project["id"], "u2", "x"))
        self.assertTrue(self.manager.delete(project["id"], "u1"))
        self.assertIsNone(self.manager.get(project["id"], "u1"))

    def test_register_rejects_non_directory(self):
        with self.assertRaises(ValueError):
            self.manager.register(
                user_id="u1", name="bad", path="/tmp/no_such_dir_xyz",
            )


class DevicesTests(unittest.TestCase):
    def setUp(self):
        self.manager = devices.DeviceManager(db_path=_tmp_db("dev"))

    def test_local_device_is_implicit_and_online(self):
        items = self.manager.list("u1")
        self.assertEqual(len(items), 1)
        local = items[0]
        self.assertEqual(local["kind"], "local")
        self.assertTrue(local["online"])
        self.assertIn("computer.list_directory",
                      local["capabilities"])
        self.assertNotIn("token_hash", local)

    def test_agent_register_heartbeat_lifecycle(self):
        device = self.manager.register(
            user_id="u1", name="studio", platform="macos",
            capabilities=["screen.capture"],
        )
        self.assertIn("token", device)
        items = self.manager.list("u1")
        agent = [d for d in items if d["kind"] == "agent"][0]
        self.assertFalse(agent["online"])  # never seen

        result = self.manager.heartbeat(
            device["device_id"], device["token"],
        )
        self.assertIsNotNone(result)
        agent = [d for d in self.manager.list("u1")
                 if d["device_id"] == device["device_id"]][0]
        self.assertTrue(agent["online"])

        # wrong token rejected
        self.assertIsNone(self.manager.heartbeat(
            device["device_id"], "wrong-token"))

    def test_stale_device_goes_offline(self):
        device = self.manager.register(
            user_id="u1", name="old", platform="linux",
        )
        # Force last_seen far in the past.
        self.manager._store.update(device["device_id"], {
            "status": "online",
            "last_seen": time.time() - 9999,
        })
        agent = [d for d in self.manager.list("u1")
                 if d["device_id"] == device["device_id"]][0]
        self.assertFalse(agent["online"])


class AutomationsTests(unittest.TestCase):
    def setUp(self):
        self.manager = automations.AutomationManager(
            db_path=_tmp_db("auto"),
        )
        self.sent = []
        automations.set_event_sink(
            lambda uid, et, data: self.sent.append((et, data))
        )

    def test_create_run_message_action(self):
        rule = self.manager.create(
            user_id="u1", name="ping",
            trigger={"type": "manual"},
            conditions=[],
            actions=[{"type": "notify", "text": "hello {now}"}],
        )
        result = self.manager.run(rule["id"], "u1")
        self.assertEqual(result["status"], "completed")
        self.assertTrue(any(e[0] == "automation.notify"
                            for e in self.sent))
        detail = self.manager.get(rule["id"], "u1")
        self.assertEqual(detail["run_count"], 1)
        self.assertEqual(len(detail["runs"]), 1)
        self.assertEqual(detail["runs"][0]["status"], "completed")

    def test_conditions_block_scheduled_run(self):
        rule = self.manager.create(
            user_id="u1", name="weekday-only",
            trigger={"type": "daily", "time": "00:00"},
            conditions=[{"field": "weekday", "op": "eq", "value": 999}],
            actions=[{"type": "notify", "text": "x"}],
        )
        result = self.manager.run(
            rule["id"], "u1", triggered_by="schedule",
        )
        self.assertEqual(result["status"], "skipped")
        # manual run bypasses schedule gating but still executes actions
        result = self.manager.run(rule["id"], "u1")
        self.assertEqual(result["status"], "completed")

    def test_tick_fires_due_interval_rule(self):
        rule = self.manager.create(
            user_id="u1", name="every-minute",
            trigger={"type": "interval", "seconds": 1},
            conditions=[],
            actions=[{"type": "notify", "text": "tick"}],
        )
        # last_run is None → due immediately
        fired = self.manager.tick()
        self.assertEqual(fired, 1)
        # second tick right away → not due (last_run just set)
        fired = self.manager.tick()
        self.assertEqual(fired, 0)

    def test_tool_action_uses_runner(self):
        calls = []
        automations.set_action_runner(
            lambda uid, tool, args: calls.append((uid, tool, args))
            or {"ok": True}
        )
        try:
            rule = self.manager.create(
                user_id="u7", name="tool-rule",
                trigger={"type": "manual"}, conditions=[],
                actions=[{"type": "tool", "tool": "computer_is_running",
                          "args": {"name": "Safari"}}],
            )
            result = self.manager.run(rule["id"], "u7")
            self.assertEqual(result["status"], "completed")
            self.assertEqual(calls, [("u7", "computer_is_running",
                                      {"name": "Safari"})])
        finally:
            automations.set_action_runner(None)

    def test_user_isolation(self):
        rule = self.manager.create(
            user_id="u1", name="r", trigger={"type": "manual"},
            conditions=[], actions=[{"type": "notify", "text": "x"}],
        )
        self.assertIsNone(self.manager.get(rule["id"], "u2"))
        self.assertIsNone(self.manager.run(rule["id"], "u2"))
        self.assertFalse(self.manager.delete(rule["id"], "u2"))

    def test_validation_requires_actions(self):
        with self.assertRaises(ValueError):
            self.manager.create(
                user_id="u1", name="empty",
                trigger={"type": "manual"}, conditions=[],
                actions=[],
            )


if __name__ == "__main__":
    unittest.main()
