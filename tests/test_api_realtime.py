"""Tests for device pairing and the realtime WebSocket endpoint."""

import os
import tempfile
import unittest
from unittest import mock

os.environ.setdefault("JARVIS_API_SESSION_SECRET", "test-import-secret")

from fastapi.testclient import TestClient

import tgbot.api.app as api_app_module
from tgbot.api.app import create_app
from tgbot.api.pairing import DevicePairingStore, PairingManager

BOT_TOKEN = "123456:test-token"


class PairingManagerTests(unittest.TestCase):
    def test_code_is_single_use_and_expires(self):
        sent = []
        manager = PairingManager(ttl_seconds=60, notify=sent.append)
        result = manager.start(now=1000.0)
        self.assertEqual(result["status"], "code_sent")
        self.assertEqual(len(sent), 1)
        code = sent[0]

        self.assertTrue(manager.complete(code, now=1010.0))
        # Single use: second attempt fails.
        self.assertFalse(manager.complete(code, now=1011.0))

    def test_expired_code_rejected(self):
        sent = []
        manager = PairingManager(ttl_seconds=60, notify=sent.append)
        manager.start(now=1000.0)
        code = sent[0]
        self.assertFalse(manager.complete(code, now=2000.0))

    def test_unknown_code_rejected(self):
        manager = PairingManager(notify=lambda c: None)
        self.assertFalse(manager.complete("000000", now=1.0))


class DevicePairingStoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = os.path.join(self.temp.name, "pairings.json")
        self.now = [1000.0]
        self.store = DevicePairingStore(
            self.path, ttl_seconds=60, now=lambda: self.now[0]
        )

    def test_pending_confirmed_consume_flow(self):
        entry = self.store.create()
        pid = entry["pairing_id"]
        self.assertEqual(self.store.status(pid), "pending")
        self.assertFalse(self.store.consume(pid))
        self.assertTrue(self.store.confirm(pid))
        self.assertEqual(self.store.status(pid), "confirmed")
        self.assertTrue(self.store.consume(pid))
        # Single use.
        self.assertFalse(self.store.consume(pid))
        self.assertEqual(self.store.status(pid), "unknown")

    def test_deny_blocks_completion(self):
        pid = self.store.create()["pairing_id"]
        self.store.deny(pid)
        self.assertEqual(self.store.status(pid), "denied")
        self.assertFalse(self.store.consume(pid))

    def test_expired_entry_rejected(self):
        pid = self.store.create()["pairing_id"]
        self.now[0] += 120
        self.assertEqual(self.store.status(pid), "expired")
        self.assertFalse(self.store.confirm(pid))
        self.assertFalse(self.store.consume(pid))

    def test_state_survives_reload(self):
        # The bot process reads the same file the API wrote.
        pid = self.store.create()["pairing_id"]
        other = DevicePairingStore(
            self.path, ttl_seconds=60, now=lambda: self.now[0]
        )
        self.assertTrue(other.confirm(pid))
        self.assertEqual(other.status(pid), "confirmed")


class ApiPairingAndWsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.env = {
            "TELEGRAM_BOT_TOKEN": BOT_TOKEN,
            "TELEGRAM_USER_ID": "4242",
            "JARVIS_API_SESSION_SECRET": "test-session-secret",
            "JARVIS_API_DB_PATH": os.path.join(self.temp.name, "api.db"),
            "JARVIS_API_STATE_ROOT": os.path.join(self.temp.name, "users"),
            "JARVIS_API_ALLOWED_ORIGINS": "",
            "JARVIS_DB_PATH": os.path.join(self.temp.name, "jarvis.db"),
            "JARVIS_DEVICE_PAIRINGS_PATH": os.path.join(
                self.temp.name, "pairings.json"
            ),
        }
        self.original = {key: os.environ.get(key) for key in self.env}
        os.environ.update(self.env)
        self.delivered = []
        patcher = mock.patch.object(
            api_app_module,
            "_send_telegram_message",
            side_effect=lambda *args, **kwargs: self.delivered.append(
                args[2] if len(args) > 2 else ""
            ),
        )
        patcher.start()
        self.addCleanup(patcher.stop)
        self.client = TestClient(create_app())

    def tearDown(self):
        self.client.close()
        self.temp.cleanup()
        for key, value in self.original.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value

    def _device_store(self):
        return DevicePairingStore(
            os.environ["JARVIS_DEVICE_PAIRINGS_PATH"]
        )

    def _start_pairing(self):
        response = self.client.post("/api/auth/pair/start")
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["status"], "waiting_telegram")
        self.assertTrue(body["pairing_id"])
        return body["pairing_id"]

    def _confirm_pairing(self, pairing_id):
        # Simulates the owner tapping ✅ in Telegram (bot process writes
        # to the same file-backed store).
        self.assertTrue(self._device_store().confirm(pairing_id))

    def test_pairing_flow_issues_session(self):
        pairing_id = self._start_pairing()
        self.assertEqual(len(self.delivered), 1)
        self.assertIn("подключение", self.delivered[0].lower())

        status = self.client.get(
            "/api/auth/pair/status", params={"pairing_id": pairing_id}
        )
        self.assertEqual(status.json()["status"], "pending")

        # Completing before Telegram confirmation is rejected.
        early = self.client.post(
            "/api/auth/pair/complete", json={"pairing_id": pairing_id}
        )
        self.assertEqual(early.status_code, 401)

        self._confirm_pairing(pairing_id)
        status = self.client.get(
            "/api/auth/pair/status", params={"pairing_id": pairing_id}
        )
        self.assertEqual(status.json()["status"], "confirmed")

        good = self.client.post(
            "/api/auth/pair/complete", json={"pairing_id": pairing_id}
        )
        self.assertEqual(good.status_code, 200)
        body = good.json()
        self.assertEqual(body["user"]["id"], "4242")

        # Pairing is single-use.
        again = self.client.post(
            "/api/auth/pair/complete", json={"pairing_id": pairing_id}
        )
        self.assertEqual(again.status_code, 401)

        # Session works.
        session_response = self.client.get(
            "/api/auth/session",
            headers={"Authorization": f"Bearer {body['session']}"},
        )
        self.assertEqual(session_response.status_code, 200)
        self.assertEqual(session_response.json()["user_id"], "4242")

    def test_pairing_denied_in_telegram_cannot_complete(self):
        pairing_id = self._start_pairing()
        self._device_store().deny(pairing_id)
        response = self.client.post(
            "/api/auth/pair/complete", json={"pairing_id": pairing_id}
        )
        self.assertEqual(response.status_code, 401)

    def test_pair_start_delivery_failure_returns_503(self):
        with mock.patch.object(
            api_app_module,
            "_send_telegram_message",
            side_effect=RuntimeError("network down"),
        ):
            response = self.client.post("/api/auth/pair/start")
        self.assertEqual(response.status_code, 503)

    def test_ws_requires_token(self):
        with self.assertRaises(Exception):
            with self.client.websocket_connect("/api/ws") as ws:
                ws.receive_json()

    def _session_via_pairing(self):
        pairing_id = self._start_pairing()
        self._confirm_pairing(pairing_id)
        return self.client.post(
            "/api/auth/pair/complete", json={"pairing_id": pairing_id}
        ).json()["session"]

    def test_ws_receives_events_for_session_user(self):
        session = self._session_via_pairing()

        app = self.client.app
        events = app.state.events
        with self.client.websocket_connect(
            f"/api/ws?token={session}"
        ) as ws:
            ws.send_json({"type": "ping"})
            pong = ws.receive_json()
            self.assertEqual(pong["type"], "pong")

            events.publish("4242", "assistant.response.completed", {})
            event = ws.receive_json()
            self.assertEqual(
                event["type"], "assistant.response.completed"
            )
            self.assertEqual(event["user_id"], "4242")
            self.assertIn("id", event)
            self.assertIn("ts", event)

    def test_ws_does_not_leak_other_users_events(self):
        session = self._session_via_pairing()

        app = self.client.app
        events = app.state.events
        # Publish for a different user; the connected socket must not get it.
        events.publish("9999", "assistant.response.completed", {})
        with self.client.websocket_connect(
            f"/api/ws?token={session}"
        ) as ws:
            events.publish("4242", "system.status.changed", {"ok": True})
            event = ws.receive_json()
            self.assertEqual(event["type"], "system.status.changed")


if __name__ == "__main__":
    unittest.main()
