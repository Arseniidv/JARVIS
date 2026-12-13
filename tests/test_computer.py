"""Tests for the Computer Control Layer and its tool/governance wiring."""

import json
import unittest
from datetime import datetime, timezone
from unittest import mock

from tgbot.computer.base import (
    ApplicationInfo,
    LaunchResult,
    ProcessInfo,
)
from tgbot.computer import intents as computer_intents
from tgbot.computer.service import ComputerControl
from tgbot.computer.tools import computer_tool_defs, run_computer_tool
from tgbot.governance.contracts import ActionRequest
from tgbot.domain.types import RiskLevel
from tgbot.governance.engine import GovernanceEngine
from tgbot.governance.tool_policy import get_tool_policy
from tgbot.tools import tool_defs


class FakePlatform:
    def __init__(self, apps=None, launch_pid=4321):
        self._apps = apps or []
        self._launch_pid = launch_pid
        self.launched = []

    def discover_applications(self, query=None):
        if query is None:
            return list(self._apps)
        q = query.lower()
        return [a for a in self._apps if q in a.name.lower()]

    def launch_application(self, app):
        self.launched.append(app)
        return LaunchResult(
            launched=True, app=app, pid=self._launch_pid,
            detail="process detected",
        )

    def find_process(self, name):
        return ProcessInfo(pid=1, name=name, command=f"/usr/bin/{name}")

    def list_processes(self, limit=50):
        return [ProcessInfo(pid=1, name="test", command="/usr/bin/test")]


def _apps(*names):
    return [
        ApplicationInfo(name=n, bundle_id=f"com.test.{n}", path=f"/Applications/{n}.app")
        for n in names
    ]


class ComputerServiceTests(unittest.TestCase):
    def test_exact_match_launches(self):
        platform = FakePlatform(_apps("Telegram", "Telegram Lite"))
        control = ComputerControl(platform=platform)
        result = control.launch("Telegram")
        # Exact name match wins over partial.
        self.assertEqual(result["status"], "launched")
        self.assertEqual(result["app"], "Telegram")
        self.assertTrue(result["verified"])
        self.assertEqual(len(platform.launched), 1)

    def test_ambiguous_query_returns_candidates(self):
        platform = FakePlatform(_apps("Foo App", "Foo Beta"))
        control = ComputerControl(platform=platform)
        result = control.launch("Foo")
        self.assertEqual(result["status"], "ambiguous")
        self.assertIn("Foo App", result["candidates"])
        self.assertEqual(platform.launched, [])

    def test_not_found(self):
        control = ComputerControl(platform=FakePlatform(_apps("Safari")))
        result = control.launch("Minecraft")
        self.assertEqual(result["status"], "not_found")

    def test_empty_query(self):
        control = ComputerControl(platform=FakePlatform())
        self.assertEqual(control.launch("")["status"], "error")

    def test_is_running_and_processes(self):
        control = ComputerControl(platform=FakePlatform())
        self.assertTrue(control.is_running("test")["running"])
        self.assertEqual(control.list_processes()["count"], 1)


class ComputerToolTests(unittest.TestCase):
    def test_tool_defs_registered(self):
        names = {t["function"]["name"] for t in tool_defs()}
        for expected in (
            "computer_find_application",
            "computer_launch_application",
            "computer_is_running",
            "computer_list_processes",
        ):
            self.assertIn(expected, names)
        defs = {d["function"]["name"] for d in computer_tool_defs()}
        self.assertEqual(len(defs), 10)

    def test_run_computer_tool_dispatch(self):
        platform = FakePlatform(_apps("Safari"))
        control = ComputerControl(platform=platform)
        with mock.patch(
            "tgbot.computer.get_control", return_value=control
        ):
            raw = run_computer_tool(
                "computer_launch_application", {"name": "Safari"}
            )
        result = json.loads(raw)
        self.assertEqual(result["status"], "launched")
        self.assertEqual(result["app"], "Safari")

    def test_run_computer_tool_unknown(self):
        self.assertIn("Неизвестный", run_computer_tool("computer_nope", {}))


class ComputerGovernanceTests(unittest.TestCase):
    def _action(self, tool_name, operation="launch"):
        return ActionRequest(
            request_id="test-1",
            user_id="u1",
            session_id="s1",
            tool_name=tool_name,
            operation=operation,
            arguments={"name": "Safari"},
            source="test",
            created_at=datetime.now(timezone.utc),
        )

    def test_launch_policy_registered_low_no_approval(self):
        policy = get_tool_policy("computer_launch_application")
        self.assertIsNotNone(policy)
        self.assertEqual(policy.operation, "launch")
        self.assertEqual(policy.risk_level, RiskLevel.LOW)
        self.assertFalse(policy.approval_required)

    def test_launch_allowed_by_governance(self):
        engine = GovernanceEngine()
        result = engine.evaluate_action(
            self._action("computer_launch_application")
        )
        self.assertEqual(result.decision.value, "allow")

    def test_find_application_allowed(self):
        engine = GovernanceEngine()
        result = engine.evaluate_action(
            self._action("computer_find_application", "read")
        )
        self.assertEqual(result.decision.value, "allow")

    def test_unregistered_tool_still_blocked(self):
        engine = GovernanceEngine()
        result = engine.evaluate_action(
            self._action("nonexistent_tool", "read")
        )
        self.assertNotEqual(result.decision.value, "allow")


class ComputerIntentTests(unittest.TestCase):
    def setUp(self):
        self.ctx = {"chat_id": "1", "state": {}}

    def _run_tool_result(self, payload):
        return json.dumps(payload, ensure_ascii=False)

    def test_launch_intent_calls_tool(self):
        captured = {}

        def fake_run_tool(name, args, ctx):
            captured["name"] = name
            captured["args"] = args
            return self._run_tool_result(
                {"status": "launched", "app": "Telegram",
                 "verified": True, "pid": 123}
            )

        with mock.patch("tgbot.tools.run_tool", side_effect=fake_run_tool):
            reply = computer_intents.try_computer_intent(
                "запусти telegram", self.ctx
            )
        self.assertEqual(captured["name"], "computer_launch_application")
        self.assertEqual(captured["args"], {"name": "telegram"})
        self.assertIn("Telegram", reply)
        self.assertIn("запущен", reply)

    def test_open_intent(self):
        with mock.patch(
            "tgbot.tools.run_tool",
            return_value=self._run_tool_result(
                {"status": "launched", "app": "Safari", "verified": True}
            ),
        ):
            reply = computer_intents.try_computer_intent(
                "открой Safari", self.ctx
            )
        self.assertIn("Safari", reply)

    def test_vague_request_lists_candidates(self):
        with mock.patch(
            "tgbot.tools.run_tool",
            return_value=self._run_tool_result(
                {"applications": [{"name": "Chess"}, {"name": "Solitaire"}]}
            ),
        ) as mocked:
            reply = computer_intents.try_computer_intent(
                "запусти игру", self.ctx
            )
        self.assertEqual(
            mocked.call_args[0][0], "computer_find_application"
        )
        self.assertIn("Chess", reply)

    def test_file_request_not_treated_as_launch(self):
        # «открой файл report.pdf» routes to computer_open_file, not launch.
        captured = {}

        def fake_run_tool(name, args, ctx):
            captured["name"] = name
            return self._run_tool_result(
                {"status": "not_found", "message": "Путь не найден"}
            )

        with mock.patch("tgbot.tools.run_tool", side_effect=fake_run_tool):
            reply = computer_intents.try_computer_intent(
                "открой файл report.pdf", self.ctx
            )
        self.assertEqual(captured["name"], "computer_open_file")
        self.assertIsNotNone(reply)

    def test_unrelated_text_returns_none(self):
        self.assertIsNone(
            computer_intents.try_computer_intent("какая погода?", self.ctx)
        )
        self.assertIsNone(
            computer_intents.try_computer_intent("/mem", self.ctx)
        )

    def test_ambiguous_status_reply(self):
        with mock.patch(
            "tgbot.tools.run_tool",
            return_value=self._run_tool_result(
                {"status": "ambiguous",
                 "candidates": ["Telegram", "Telegram Lite"]}
            ),
        ):
            reply = computer_intents.try_computer_intent(
                "запусти telegram lite", self.ctx
            )
        self.assertIn("уточните", reply.lower())


if __name__ == "__main__":
    unittest.main()
