"""Tests for JARVIS Identity Core and Operating Charter."""

import json
import unittest
from unittest.mock import patch

from tgbot.bot import dispatch
from tgbot.charter import get_charter
from tgbot.identity import get_capabilities, get_identity, get_self_profile
from tgbot.inspector import get_system_inspection
from tgbot.self_model import get_self_model
from tgbot.tools import run_tool, tool_defs


class IdentityCoreTests(unittest.TestCase):
    def test_identity_copy_is_not_mutable_source(self):
        identity = get_identity()
        identity["responsibilities"].append("test")
        self.assertNotIn("test", get_identity()["responsibilities"])

    def test_capabilities_are_derived_from_tool_registry(self):
        names = {
            definition["function"]["name"]
            for definition in tool_defs()
        }
        capabilities = {
            capability["name"]
            for capability in get_capabilities()
        }
        self.assertEqual(capabilities, names)
        self.assertIn("get_self_profile", capabilities)

    def test_self_profile_contains_real_environment(self):
        profile = get_self_profile()
        self.assertEqual(profile["identity"]["id"], "jarvis")
        self.assertTrue(profile["environment"]["runtime"])
        self.assertTrue(profile["environment"]["checked_at"])
        self.assertTrue(profile["capabilities"])
        self.assertIn("system", profile)

    def test_charter_is_a_copy(self):
        charter = get_charter()
        charter["authority"]["modify_system"] = True
        self.assertFalse(get_charter()["authority"]["modify_system"])

    def test_get_self_profile_tool_returns_profile_and_charter(self):
        result = run_tool("get_self_profile", {}, {})
        payload = json.loads(result)
        self.assertEqual(payload["self_profile"]["identity"]["id"], "jarvis")
        self.assertEqual(
            payload["operating_charter"]["role"],
            "Personal AI Assistant",
        )

    def test_whoami_command_does_not_call_llm(self):
        with patch("tgbot.bot.llm.llm_chat") as llm_chat:
            reply, file_path = dispatch("/whoami", {})

        llm_chat.assert_not_called()
        self.assertIsNone(file_path)
        payload = json.loads(reply)
        self.assertEqual(payload["self_profile"]["identity"]["name"], "JARVIS")

    def test_system_inspection_reports_modules_without_secrets(self):
        inspection = get_system_inspection()
        self.assertIn(inspection["status"], ("healthy", "degraded"))
        self.assertTrue(inspection["modules"])
        self.assertTrue(inspection["configuration"])
        serialized = json.dumps(inspection)
        self.assertNotIn("gsk_", serialized)
        self.assertNotIn("TELEGRAM_BOT_TOKEN=", serialized)

    def test_self_model_combines_identity_charter_and_diagnostics(self):
        model = get_self_model()
        self.assertEqual(model["identity"]["id"], "jarvis")
        self.assertEqual(
            model["operating_charter"]["role"],
            "Personal AI Assistant",
        )
        self.assertTrue(model["capabilities"])
        self.assertIn(model["diagnostics"]["status"], ("healthy", "degraded"))

    def test_selfmodel_command_does_not_call_llm(self):
        with patch("tgbot.bot.llm.llm_chat") as llm_chat:
            reply, file_path = dispatch("/selfmodel", {})

        llm_chat.assert_not_called()
        self.assertIsNone(file_path)
        self.assertEqual(
            json.loads(reply)["identity"]["name"],
            "JARVIS",
        )


if __name__ == "__main__":
    unittest.main()
