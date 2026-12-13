"""Tests for the server API and Telegram initData authentication."""

import hashlib
import hmac
import json
import os
import tempfile
import time
import unittest
from urllib.parse import urlencode

os.environ.setdefault("JARVIS_API_SESSION_SECRET", "test-import-secret")

from fastapi.testclient import TestClient

from tgbot.api.app import create_app
from tgbot.api.auth import AuthenticationError, validate_telegram_init_data
from tgbot import knowledge


BOT_TOKEN = "123456:test-token"


def _init_data(user_id: str, now: int) -> str:
    values = {
        "auth_date": str(now),
        "query_id": "test-query",
        "user": json.dumps(
            {
                "id": int(user_id),
                "first_name": "Test",
                "username": "test",
            },
            separators=(",", ":"),
        ),
    }
    data_check = "\n".join(
        f"{key}={value}" for key, value in sorted(values.items())
    )
    secret = hmac.new(
        b"WebAppData",
        BOT_TOKEN.encode(),
        hashlib.sha256,
    ).digest()
    values["hash"] = hmac.new(
        secret,
        data_check.encode(),
        hashlib.sha256,
    ).hexdigest()
    return urlencode(values)


class ApiServerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.env = {
            "TELEGRAM_BOT_TOKEN": BOT_TOKEN,
            "JARVIS_API_SESSION_SECRET": "test-session-secret",
            "JARVIS_API_DB_PATH": os.path.join(
                self.temp.name,
                "api.db",
            ),
            "JARVIS_API_STATE_ROOT": os.path.join(
                self.temp.name,
                "users",
            ),
            "JARVIS_API_ALLOWED_ORIGINS": "",
        }
        self.original = {key: os.environ.get(key) for key in self.env}
        os.environ.update(self.env)
        self.client = TestClient(create_app())

    def tearDown(self):
        self.client.close()
        self.temp.cleanup()
        for key, value in self.original.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value

    def _authenticate(self, user_id: str) -> str:
        response = self.client.post(
            "/api/auth/telegram",
            json={"init_data": _init_data(user_id, int(time.time()))},
        )
        self.assertEqual(response.status_code, 200)
        return response.json()["session"]

    def test_init_data_signature_and_expiry(self):
        user = validate_telegram_init_data(
            _init_data("42", 2_000_000_000),
            BOT_TOKEN,
            max_age_seconds=300,
            now=2_000_000_100,
        )
        self.assertEqual(user.user_id, "42")
        with self.assertRaises(AuthenticationError):
            validate_telegram_init_data(
                _init_data("42", 2_000_000_000),
                BOT_TOKEN,
                max_age_seconds=300,
                now=2_000_001_000,
            )

    def test_auth_session_dashboard_and_logout(self):
        session = self._authenticate("1001")
        headers = {"Authorization": f"Bearer {session}"}

        response = self.client.get("/api/auth/session", headers=headers)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["user_id"], "1001")

        response = self.client.get("/api/dashboard", headers=headers)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "online")

        response = self.client.post("/api/auth/logout", headers=headers)
        self.assertEqual(response.status_code, 200)
        response = self.client.get("/api/auth/session", headers=headers)
        self.assertEqual(response.status_code, 401)

    def test_chat_and_memory_are_isolated_by_user(self):
        session1 = self._authenticate("2001")
        session2 = self._authenticate("2002")
        headers1 = {"Authorization": f"Bearer {session1}"}
        headers2 = {"Authorization": f"Bearer {session2}"}

        response = self.client.post(
            "/api/memory",
            headers=headers1,
            json={"text": "User one fact"},
        )
        self.assertEqual(response.status_code, 200)

        memory1 = self.client.get("/api/memory", headers=headers1)
        memory2 = self.client.get("/api/memory", headers=headers2)
        self.assertEqual(memory1.status_code, 200)
        self.assertEqual(memory2.status_code, 200)
        self.assertIn("User one fact", str(memory1.json()))
        self.assertNotIn("User one fact", str(memory2.json()))

        response = self.client.post(
            "/api/chat/messages",
            headers=headers1,
            json={"text": "/help"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("/mem", response.json()["reply"])

        knowledge.fact_forget("all", "2001")
        knowledge.fact_forget("all", "2002")

    def test_governance_evaluate_uses_server_user(self):
        session = self._authenticate("3001")
        headers = {"Authorization": f"Bearer {session}"}
        response = self.client.post(
            "/api/governance/evaluate",
            headers=headers,
            json={
                "tool_name": "get_self_model",
                "operation": "read",
                "arguments": {},
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["decision"], "allow")

        response = self.client.post(
            "/api/governance/evaluate",
            headers=headers,
            json={
                "tool_name": "create_event",
                "operation": "create",
                "arguments": {"title": "test"},
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json()["decision"],
            "approval_required",
        )

    def test_governance_approval_is_created_and_approved(self):
        session = self._authenticate("3002")
        headers = {"Authorization": f"Bearer {session}"}
        response = self.client.post(
            "/api/governance/approvals",
            headers=headers,
            json={
                "tool_name": "create_event",
                "operation": "create",
                "arguments": {"title": "test"},
            },
        )
        self.assertEqual(response.status_code, 200)
        approval_id = response.json()["approval_id"]
        response = self.client.post(
            "/api/governance/approvals/approve",
            headers=headers,
            json={"approval_id": approval_id},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "approved")

    def test_governance_approvals_list_and_deny(self):
        session = self._authenticate("3003")
        headers = {"Authorization": f"Bearer {session}"}
        response = self.client.post(
            "/api/governance/approvals",
            headers=headers,
            json={
                "tool_name": "computer_terminate_application",
                "operation": "terminate",
                "arguments": {"name": "sleep"},
            },
        )
        self.assertEqual(response.status_code, 200)
        approval_id = response.json()["approval_id"]

        response = self.client.get(
            "/api/governance/approvals", headers=headers
        )
        self.assertEqual(response.status_code, 200)
        items = response.json()["items"]
        ids = [item["approval_id"] for item in items]
        self.assertIn(approval_id, ids)
        entry = next(i for i in items if i["approval_id"] == approval_id)
        self.assertEqual(entry["action"], "computer_terminate_application.terminate")
        self.assertEqual(entry["status"], "pending")

        response = self.client.post(
            "/api/governance/approvals/deny",
            headers=headers,
            json={"approval_id": approval_id},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "denied")

        # Denied approvals no longer appear in the pending list.
        response = self.client.get(
            "/api/governance/approvals", headers=headers
        )
        ids = [i["approval_id"] for i in response.json()["items"]]
        self.assertNotIn(approval_id, ids)

    def test_governance_approvals_are_user_scoped(self):
        session_a = self._authenticate("3004")
        session_b = self._authenticate("3005")
        headers_a = {"Authorization": f"Bearer {session_a}"}
        headers_b = {"Authorization": f"Bearer {session_b}"}
        self.client.post(
            "/api/governance/approvals",
            headers=headers_a,
            json={
                "tool_name": "t",
                "operation": "op",
                "arguments": {},
            },
        )
        response = self.client.get(
            "/api/governance/approvals", headers=headers_b
        )
        for item in response.json()["items"]:
            self.assertNotEqual(item["action"], "t.op")


    def test_executions_list_detail_and_cancel(self):
        from tgbot import executions

        session = self._authenticate("3006")
        headers = {"Authorization": f"Bearer {session}"}
        eid = executions.EXECUTIONS.begin(
            user_id="3006",
            tool_name="computer_is_running",
            operation="read",
            arguments={"name": "Safari"},
            describe="проверить процесс",
            channel="api",
        )
        try:
            response = self.client.get("/api/executions", headers=headers)
            self.assertEqual(response.status_code, 200)
            items = response.json()["items"]
            match = [i for i in items if i["execution_id"] == eid]
            self.assertEqual(len(match), 1)
            self.assertEqual(match[0]["status"], "running")

            response = self.client.get(
                f"/api/executions/{eid}", headers=headers
            )
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()["tool_name"],
                             "computer_is_running")

            # Running op without cancel hook → honest "unsupported".
            response = self.client.post(
                f"/api/executions/{eid}/cancel", headers=headers
            )
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()["status"], "unsupported")
        finally:
            executions.EXECUTIONS.finish(
                eid, {"status": "executed", "result": "ok"}
            )

    def test_projects_devices_automations_endpoints(self):
        import tempfile as _tf
        from pathlib import Path as _P

        from tgbot import automations as auto_mod
        from tgbot import devices as dev_mod
        from tgbot import projects as proj_mod

        # Isolate runtimes from the developer's real ~/.cache DBs.
        proj_mod.PROJECTS = proj_mod.ProjectManager(
            db_path=str(_P(self.temp.name) / "projects.db"))
        dev_mod.DEVICES = dev_mod.DeviceManager(
            db_path=str(_P(self.temp.name) / "devices.db"))
        auto_mod.AUTOMATIONS = auto_mod.AutomationManager(
            db_path=str(_P(self.temp.name) / "automations.db"))
        try:
            session = self._authenticate("4001")
            headers = {"Authorization": f"Bearer {session}"}
            src = _tf.mkdtemp(dir="/tmp")
            _P(src, "main.py").write_text("print('hi')\n")

            # Projects
            r = self.client.post("/api/projects", headers=headers,
                                 json={"name": "demo", "path": src})
            self.assertEqual(r.status_code, 200)
            pid = r.json()["id"]
            self.assertEqual(r.json()["status"], "ready")
            r = self.client.get(f"/api/projects/{pid}/analysis",
                                headers=headers)
            self.assertEqual(r.status_code, 200)
            self.assertIn("languages", r.json())
            r = self.client.get(
                f"/api/projects/{pid}/search?q=main.py",
                headers=headers)
            self.assertEqual(r.status_code, 200)
            self.assertTrue(r.json()["results"])
            r = self.client.delete(f"/api/projects/{pid}",
                                   headers=headers)
            self.assertEqual(r.status_code, 200)

            # Devices — local device appears implicitly
            r = self.client.get("/api/devices", headers=headers)
            self.assertEqual(r.status_code, 200)
            kinds = [d["kind"] for d in r.json()["items"]]
            self.assertIn("local", kinds)
            r = self.client.post("/api/devices/register",
                                 headers=headers,
                                 json={"name": "agent-1",
                                       "platform": "macos"})
            self.assertEqual(r.status_code, 200)
            self.assertIn("token", r.json())
            r = self.client.post(
                f"/api/devices/{r.json()['device_id']}/heartbeat",
                json={"token": r.json()["token"]})
            self.assertEqual(r.status_code, 200)

            # Automations
            r = self.client.post("/api/automations", headers=headers,
                                 json={
                                     "name": "test-rule",
                                     "trigger": {"type": "manual"},
                                     "actions": [{"type": "notify",
                                                  "text": "hi"}],
                                 })
            self.assertEqual(r.status_code, 200)
            rid = r.json()["id"]
            r = self.client.post(f"/api/automations/{rid}/run",
                                 headers=headers)
            self.assertEqual(r.status_code, 200)
            self.assertEqual(r.json()["status"], "completed")
            r = self.client.get("/api/automations", headers=headers)
            self.assertEqual(len(r.json()["items"]), 1)
            r = self.client.delete(f"/api/automations/{rid}",
                                   headers=headers)
            self.assertEqual(r.status_code, 200)
        finally:
            proj_mod.PROJECTS = proj_mod.ProjectManager()
            dev_mod.DEVICES = dev_mod.DeviceManager()
            auto_mod.AUTOMATIONS = auto_mod.AutomationManager()

    def test_executions_are_user_scoped(self):
        from tgbot import executions

        session_a = self._authenticate("3007")
        session_b = self._authenticate("3008")
        eid = executions.EXECUTIONS.begin(
            user_id="3007", tool_name="t", operation="op",
            arguments={}, describe="x",
        )
        try:
            response = self.client.get(
                f"/api/executions/{eid}",
                headers={"Authorization": f"Bearer {session_b}"},
            )
            self.assertEqual(response.status_code, 404)
            response = self.client.get(
                "/api/executions?status=running",
                headers={"Authorization": f"Bearer {session_b}"},
            )
            ids = [i["execution_id"] for i in response.json()["items"]]
            self.assertNotIn(eid, ids)
        finally:
            executions.EXECUTIONS.finish(
                eid, {"status": "executed", "result": "ok"}
            )


if __name__ == "__main__":
    unittest.main()
