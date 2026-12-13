"""Phase B tests: process termination, file-system access, approvals."""

import json
import os
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

from tgbot.computer import intents as computer_intents
from tgbot.computer.base import (
    FileMatch,
    OpenResult,
    PathInfo,
    ProcessInfo,
    TerminateResult,
    WriteResult,
)
from tgbot.computer.service import ComputerControl, _PROTECTED_PROCESSES
from tgbot.governance.contracts import ActionRequest
from tgbot.governance.engine import GovernanceEngine
from tgbot.governance.tool_policy import get_tool_policy
from tgbot.domain.types import RiskLevel
from tgbot.tools import tool_defs


class FakePlatformB:
    """Extended fake covering the Phase B platform surface."""

    def __init__(self):
        self.processes = {}
        self.terminated = []
        self.files = {}
        self.opened = []
        self.dirs_created = []
        self.writes = []

    def discover_applications(self, query=None):
        return []

    def launch_application(self, app):
        raise NotImplementedError

    def find_process(self, name):
        return self.processes.get(name.lower())

    def list_processes(self, limit=50):
        return list(self.processes.values())[:limit]

    def terminate_process(self, pid):
        self.terminated.append(pid)
        for key, proc in list(self.processes.items()):
            if proc.pid == pid:
                del self.processes[key]
        return TerminateResult(terminated=True, pid=pid, detail="ok")

    def search_files(self, query, limit=20):
        return [
            FileMatch(path=p, name=Path(p).name, is_dir=False)
            for p in self.files.get(query, [])[:limit]
        ]

    def open_path(self, path):
        self.opened.append(path)
        return OpenResult(opened=True, path=path, detail="opened")

    def create_directory(self, path):
        self.dirs_created.append(path)
        return WriteResult(ok=True, path=path, detail="created")

    def write_file(self, path, content, overwrite):
        self.writes.append((path, content, overwrite))
        return WriteResult(ok=True, path=path, detail="written")

    def path_info(self, path):
        return PathInfo(
            path=path,
            exists=path in self.files.get("*", []),
            is_dir=False,
            is_file=True,
            size=10,
            modified=None,
        )


def _proc(name, pid=100):
    return ProcessInfo(pid=pid, name=name, command=f"/usr/bin/{name}")


class TerminateServiceTests(unittest.TestCase):
    def test_terminate_running_process(self):
        platform = FakePlatformB()
        platform.processes["telegram"] = _proc("Telegram", 555)
        control = ComputerControl(platform=platform)
        result = control.terminate("telegram")
        self.assertEqual(result["status"], "terminated")
        self.assertEqual(platform.terminated, [555])

    def test_terminate_not_running(self):
        control = ComputerControl(platform=FakePlatformB())
        result = control.terminate("ghost")
        self.assertEqual(result["status"], "not_running")

    def test_protected_process_denied(self):
        for name in _PROTECTED_PROCESSES:
            platform = FakePlatformB()
            platform.processes[name] = _proc(name, 1)
            control = ComputerControl(platform=platform)
            result = control.terminate(name)
            self.assertEqual(result["status"], "denied", name)
            self.assertEqual(platform.terminated, [], name)


class FileServiceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)
        # ALLOWED_ROOTS contains the real home; use paths under it for
        # positive cases and /System for negative ones.
        self.platform = FakePlatformB()
        self.control = ComputerControl(platform=self.platform)

    def test_open_file_outside_allowed_roots_denied(self):
        result = self.control.open_file("/System/Library/x.plist")
        self.assertEqual(result["status"], "denied")

    def test_open_file_blocked_path_denied(self):
        home = str(Path.home())
        result = self.control.open_file(f"{home}/.ssh/id_rsa")
        self.assertEqual(result["status"], "denied")

    def test_open_file_not_found(self):
        result = self.control.open_file(
            str(Path.home() / "definitely_missing_12345.txt")
        )
        self.assertEqual(result["status"], "not_found")

    def test_create_directory_happy_path(self):
        target = str(Path.home() / "jarvis_test_dir_phase_b")
        result = self.control.create_directory(target)
        self.assertEqual(result["status"], "created")
        self.assertEqual(self.platform.dirs_created, [target])

    def test_create_file_content_and_overwrite_flag(self):
        target = str(Path.home() / "jarvis_test_file.txt")
        result = self.control.create_file(
            target, "hello", overwrite=False
        )
        self.assertEqual(result["status"], "created")
        path, content, overwrite = self.platform.writes[0]
        self.assertEqual(path, target)
        self.assertEqual(content, "hello")
        self.assertFalse(overwrite)

    def test_search_files_filters_allowed_roots(self):
        self.platform.files["report"] = [
            "/System/Library/report.pdf",
            str(Path.home() / "report.pdf"),
        ]
        result = self.control.search_files("report")
        self.assertEqual(result["status"], "ok")
        paths = [f["path"] for f in result["files"]]
        self.assertIn(str(Path.home() / "report.pdf"), paths)
        self.assertNotIn("/System/Library/report.pdf", paths)


class PhaseBGovernanceTests(unittest.TestCase):
    def _action(self, tool_name):
        return ActionRequest(
            request_id="pb-1",
            user_id="u1",
            session_id="s1",
            tool_name=tool_name,
            operation="x",
            arguments={},
            source="test",
            created_at=datetime.now(timezone.utc),
        )

    def test_new_tools_registered(self):
        names = {t["function"]["name"] for t in tool_defs()}
        for expected in (
            "computer_activate_application",
            "computer_terminate_application",
            "computer_search_files",
            "computer_open_file",
            "computer_create_directory",
            "computer_create_file",
        ):
            self.assertIn(expected, names)

    def test_terminate_requires_approval_high_risk(self):
        policy = get_tool_policy("computer_terminate_application")
        self.assertEqual(policy.operation, "terminate")
        self.assertEqual(policy.risk_level, RiskLevel.HIGH)
        engine = GovernanceEngine()
        result = engine.evaluate_action(
            self._action("computer_terminate_application")
        )
        self.assertEqual(result.decision.value, "approval_required")

    def test_create_requires_approval(self):
        engine = GovernanceEngine()
        for tool in (
            "computer_create_directory",
            "computer_create_file",
        ):
            result = engine.evaluate_action(self._action(tool))
            self.assertEqual(
                result.decision.value, "approval_required", tool
            )

    def test_read_and_open_tools_allowed(self):
        engine = GovernanceEngine()
        for tool in (
            "computer_search_files",
            "computer_open_file",
            "computer_activate_application",
        ):
            result = engine.evaluate_action(self._action(tool))
            self.assertEqual(result.decision.value, "allow", tool)


class PhaseBIntentTests(unittest.TestCase):
    def setUp(self):
        self.ctx = {"chat_id": "1", "state": {}}

    def _payload(self, **kw):
        return json.dumps(kw, ensure_ascii=False)

    def test_quit_intent_calls_terminate_tool(self):
        captured = {}

        def fake_run_tool(name, args, ctx):
            captured["name"] = name
            captured["args"] = args
            return self._payload(status="terminated", name="Telegram", pid=9)

        with mock.patch("tgbot.tools.run_tool", side_effect=fake_run_tool):
            reply = computer_intents.try_computer_intent(
                "закрой telegram", self.ctx
            )
        self.assertEqual(captured["name"], "computer_terminate_application")
        self.assertEqual(captured["args"], {"name": "telegram"})
        self.assertIn("завершён", reply)

    def test_quit_all_windows_is_not_destructive(self):
        reply = computer_intents.try_computer_intent(
            "закрой все окна", self.ctx
        )
        self.assertIn("не поддерживается", reply)

    def test_create_directory_intent(self):
        captured = {}

        def fake_run_tool(name, args, ctx):
            captured.update(name=name, args=args)
            return self._payload(status="created", path="/tmp/x")

        with mock.patch("tgbot.tools.run_tool", side_effect=fake_run_tool):
            reply = computer_intents.try_computer_intent(
                "создай папку testdir", self.ctx
            )
        self.assertEqual(captured["name"], "computer_create_directory")
        self.assertIn("testdir", captured["args"]["path"])
        self.assertIn("testdir", reply)

    def test_create_file_intent_with_content(self):
        captured = {}

        def fake_run_tool(name, args, ctx):
            captured.update(name=name, args=args)
            return self._payload(status="created", path="/tmp/a.txt")

        with mock.patch("tgbot.tools.run_tool", side_effect=fake_run_tool):
            computer_intents.try_computer_intent(
                "создай файл notes.txt с текстом hello world", self.ctx
            )
        self.assertEqual(captured["name"], "computer_create_file")
        self.assertEqual(captured["args"]["content"], "hello world")

    def test_find_file_intent_uses_governed_tool(self):
        captured = {}

        def fake_run_tool(name, args, ctx):
            captured["name"] = name
            return "🔍 results: /tmp/a.pdf"

        with mock.patch("tgbot.tools.run_tool", side_effect=fake_run_tool):
            reply = computer_intents.try_computer_intent(
                "найди файл a.pdf", self.ctx
            )
        self.assertEqual(captured["name"], "find_file")
        self.assertIn("results", reply)

    def test_activate_intent(self):
        captured = {}

        def fake_run_tool(name, args, ctx):
            captured["name"] = name
            return self._payload(status="activated", app="Safari")

        with mock.patch("tgbot.tools.run_tool", side_effect=fake_run_tool):
            reply = computer_intents.try_computer_intent(
                "переключись на Safari", self.ctx
            )
        self.assertEqual(captured["name"], "computer_activate_application")
        self.assertIn("Safari", reply)

    def test_approval_required_creates_approval_request(self):
        blocked = self._payload(
            status="blocked", decision="approval_required",
            reason="External action requires user approval",
        )
        fake_approval = mock.Mock()
        fake_approval.approval_id = "abcdef123456"
        fake_approval.user_id = "1"

        with mock.patch(
            "tgbot.tools.run_tool", return_value=blocked
        ), mock.patch(
            "tgbot.governance.approvals.APPROVAL_MANAGER"
        ) as mgr, mock.patch(
            "tgbot.computer.intents._propose_telegram",
            return_value=False,
        ):
            mgr.create.return_value = fake_approval
            reply = computer_intents.try_computer_intent(
                "закрой telegram", self.ctx
            )
        mgr.create.assert_called_once()
        _, kwargs = mgr.create.call_args
        self.assertEqual(
            kwargs["action"], "computer_terminate_application.terminate"
        )
        self.assertIn("подтверждения", reply)
        self.assertIn("abcdef12", reply)

    def test_approval_request_matches_policy_operation(self):
        """Approval action string must equal what consume() expects."""
        for tool, op in (
            ("computer_terminate_application", "terminate"),
            ("computer_create_directory", "create"),
            ("computer_create_file", "create"),
        ):
            policy = get_tool_policy(tool)
            self.assertEqual(policy.operation, op)


if __name__ == "__main__":
    unittest.main()
