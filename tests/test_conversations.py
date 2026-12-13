"""Tests for canonical identity and the shared conversation store."""

import os
import tempfile
import unittest

from tgbot import accounts, conversations


class ConversationStoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self._db_override = os.environ.get("JARVIS_DB_PATH")
        os.environ["JARVIS_DB_PATH"] = os.path.join(
            self.temp.name, "test.db"
        )
        self._owner = os.environ.get("TELEGRAM_USER_ID")
        os.environ["TELEGRAM_USER_ID"] = "777"

    def tearDown(self):
        if self._db_override is None:
            os.environ.pop("JARVIS_DB_PATH", None)
        else:
            os.environ["JARVIS_DB_PATH"] = self._db_override
        if self._owner is None:
            os.environ.pop("TELEGRAM_USER_ID", None)
        else:
            os.environ["TELEGRAM_USER_ID"] = self._owner
        self.temp.cleanup()

    def test_primary_conversation_is_shared_per_user(self):
        conv1 = conversations.ensure_primary_conversation("100")
        conv2 = conversations.ensure_primary_conversation("100")
        self.assertEqual(conv1, conv2)
        other = conversations.ensure_primary_conversation("200")
        self.assertNotEqual(conv1, other)

    def test_record_exchange_and_list_messages(self):
        conv_id = conversations.record_exchange(
            "100",
            channel="telegram",
            user_text="hello",
            assistant_text="hi there",
        )
        messages = conversations.list_messages(conv_id, user_id="100")
        self.assertEqual(len(messages), 2)
        self.assertEqual(messages[0]["role"], "user")
        self.assertEqual(messages[0]["channel"], "telegram")
        self.assertEqual(messages[0]["content"], "hello")
        self.assertEqual(messages[1]["role"], "assistant")
        self.assertEqual(messages[1]["content"], "hi there")

    def test_list_messages_pagination(self):
        conv_id = conversations.ensure_primary_conversation("100")
        for index in range(5):
            conversations.record_message(
                conv_id,
                user_id="100",
                role="user",
                content=f"msg{index}",
                channel="api",
            )
        page = conversations.list_messages(conv_id, user_id="100", limit=2)
        self.assertEqual([m["content"] for m in page], ["msg3", "msg4"])
        older = conversations.list_messages(
            conv_id, user_id="100", before_id=int(page[0]["id"]), limit=2
        )
        self.assertEqual([m["content"] for m in older], ["msg1", "msg2"])

    def test_user_isolation(self):
        conv = conversations.create_conversation("100", title="mine")
        conv_id = conv["id"]
        self.assertIsNone(
            conversations.get_conversation(conv_id, user_id="200")
        )
        self.assertEqual(conversations.list_messages(conv_id, user_id="200"), [])
        conversations.record_message(
            conv_id, user_id="100", role="user", content="secret",
            channel="api",
        )
        self.assertEqual(
            conversations.list_messages(conv_id, user_id="200"), []
        )

    def test_accounts_telegram_is_canonical(self):
        self.assertEqual(
            accounts.canonical_user_id("telegram", "555"), "555"
        )

    def test_accounts_desktop_resolves_to_owner(self):
        self.assertEqual(
            accounts.canonical_user_id("desktop", "device-1"), "777"
        )

    def test_accounts_explicit_link_wins(self):
        accounts.link("desktop", "device-9", "linked-user")
        self.assertEqual(
            accounts.canonical_user_id("desktop", "device-9"),
            "linked-user",
        )


if __name__ == "__main__":
    unittest.main()
