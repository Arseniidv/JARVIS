"""Tests for desktop auth and shared conversation endpoints."""

import os
import tempfile
import unittest

os.environ.setdefault("JARVIS_API_SESSION_SECRET", "test-import-secret")

from fastapi.testclient import TestClient

from tgbot import conversations
from tgbot.api.app import create_app

BOT_TOKEN = "123456:test-token"


class ApiConversationTests(unittest.TestCase):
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

    def _desktop_session(self) -> tuple[str, dict]:
        response = self.client.post(
            "/api/auth/bot-token", json={"token": BOT_TOKEN}
        )
        self.assertEqual(response.status_code, 200)
        body = response.json()
        return body["session"], body["user"]

    def _headers(self, session: str) -> dict:
        return {"Authorization": f"Bearer {session}"}

    def test_bot_token_auth_issues_owner_session(self):
        session, user = self._desktop_session()
        self.assertEqual(user["id"], "4242")
        response = self.client.get(
            "/api/auth/session", headers=self._headers(session)
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["user_id"], "4242")

    def test_bot_token_auth_rejects_wrong_token(self):
        response = self.client.post(
            "/api/auth/bot-token", json={"token": "wrong:token"}
        )
        self.assertEqual(response.status_code, 401)

    def test_chat_uses_primary_conversation(self):
        session, _ = self._desktop_session()
        headers = self._headers(session)
        response = self.client.post(
            "/api/chat/messages", headers=headers, json={"text": "/help"}
        )
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertIn("/mem", body["reply"])
        self.assertTrue(body["conversation_id"])

        conv_id = body["conversation_id"]
        listed = self.client.get("/api/conversations", headers=headers)
        self.assertEqual(listed.status_code, 200)
        ids = [c["id"] for c in listed.json()["items"]]
        self.assertIn(conv_id, ids)

        messages = self.client.get(
            f"/api/conversations/{conv_id}/messages", headers=headers
        )
        self.assertEqual(messages.status_code, 200)
        items = messages.json()["items"]
        self.assertEqual(len(items), 2)
        self.assertEqual(items[0]["role"], "user")
        self.assertEqual(items[0]["channel"], "api")
        self.assertEqual(items[1]["role"], "assistant")

    def test_explicit_conversation_send_and_isolation(self):
        session_a, _ = self._desktop_session()
        headers_a = self._headers(session_a)
        created = self.client.post(
            "/api/conversations",
            headers=headers_a,
            json={"title": "project x"},
        )
        self.assertEqual(created.status_code, 200)
        conv_id = created.json()["id"]

        response = self.client.post(
            f"/api/conversations/{conv_id}/messages",
            headers=headers_a,
            json={"text": "/help"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["conversation_id"], conv_id)

        # A different user cannot read or post into this conversation.
        other_token_session = self.client.post(
            "/api/auth/telegram",
            json={
                "init_data": self._init_data("9999"),
            },
        )
        self.assertEqual(other_token_session.status_code, 200)
        headers_b = self._headers(other_token_session.json()["session"])
        messages = self.client.get(
            f"/api/conversations/{conv_id}/messages", headers=headers_b
        )
        self.assertEqual(messages.status_code, 404)
        send = self.client.post(
            f"/api/conversations/{conv_id}/messages",
            headers=headers_b,
            json={"text": "/help"},
        )
        self.assertEqual(send.status_code, 404)

    def test_cross_channel_continuity(self):
        """A Telegram-originated message is visible via the API."""
        session, _ = self._desktop_session()
        headers = self._headers(session)
        conv_id = conversations.record_exchange(
            "4242",
            channel="telegram",
            user_text="from telegram",
            assistant_text="telegram reply",
        )
        messages = self.client.get(
            f"/api/conversations/{conv_id}/messages", headers=headers
        )
        self.assertEqual(messages.status_code, 200)
        items = messages.json()["items"]
        self.assertEqual(items[0]["channel"], "telegram")
        self.assertEqual(items[0]["content"], "from telegram")
        self.assertEqual(items[1]["channel"], "telegram")

        # Continuing the same conversation from the API appends to it.
        response = self.client.post(
            f"/api/conversations/{conv_id}/messages",
            headers=headers,
            json={"text": "/help"},
        )
        self.assertEqual(response.status_code, 200)
        items = self.client.get(
            f"/api/conversations/{conv_id}/messages", headers=headers
        ).json()["items"]
        self.assertEqual(len(items), 4)
        self.assertEqual(items[2]["channel"], "api")
        self.assertEqual(items[2]["content"], "/help")

    def _init_data(self, user_id: str) -> str:
        import hashlib
        import hmac
        import json
        import time
        from urllib.parse import urlencode

        values = {
            "auth_date": str(int(time.time())),
            "query_id": "test-query",
            "user": json.dumps(
                {"id": int(user_id), "first_name": "Other"},
                separators=(",", ":"),
            ),
        }
        data_check = "\n".join(
            f"{key}={value}" for key, value in sorted(values.items())
        )
        secret = hmac.new(
            b"WebAppData", BOT_TOKEN.encode(), hashlib.sha256
        ).digest()
        values["hash"] = hmac.new(
            secret, data_check.encode(), hashlib.sha256
        ).hexdigest()
        return urlencode(values)


if __name__ == "__main__":
    unittest.main()
