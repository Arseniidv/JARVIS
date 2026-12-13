"""Regression baseline for behavior that must survive V2.0 migration."""

import unittest
from datetime import datetime
from unittest.mock import patch

from tgbot.bot import COMMANDS, dispatch
from tgbot.calendar import parse_event
from tgbot.intents import natural_dispatch
from tgbot.remind import parse_due


class LegacyBaselineTests(unittest.TestCase):
    def test_help_command_returns_command_catalog(self):
        reply, file_path = dispatch("/help", {})
        self.assertIsNone(file_path)
        self.assertIn("/mem", reply)
        self.assertIn("/jarvis", reply)

    def test_command_registry_contains_existing_aliases(self):
        self.assertIs(COMMANDS["/jarvis"], COMMANDS["/ai"])
        self.assertIs(COMMANDS["/ai"], COMMANDS["/ask"])
        self.assertIs(COMMANDS["/help"], COMMANDS["/start"])

    def test_unknown_command_returns_explicit_error(self):
        reply, file_path = dispatch("/not-a-command", {})
        self.assertIsNone(file_path)
        self.assertIn("Неизвестная команда", reply)

    def test_dispatch_routes_registered_command_to_handler(self):
        with patch("tgbot.bot.system.cmd_mem", return_value="memory") as handler:
            reply, file_path = dispatch("/mem", {})

        handler.assert_called_once_with()
        self.assertEqual(reply, "memory")
        self.assertIsNone(file_path)

    def test_dispatch_blocks_forbidden_slash_command(self):
        reply, file_path = dispatch("/forget all", {})
        self.assertIsNone(file_path)
        payload = __import__("json").loads(reply)
        self.assertEqual(payload["status"], "blocked")
        self.assertEqual(payload["decision"], "deny")

    def test_dispatch_preserves_natural_text_fallback_for_leading_space(self):
        with patch(
            "tgbot.bot.natural_dispatch",
            return_value=("natural", None),
        ) as handler:
            reply, file_path = dispatch(" /unknown", {})

        handler.assert_called_once()
        self.assertEqual(reply, "natural")
        self.assertIsNone(file_path)

    def test_send_text_enables_link_preview(self):
        from tgbot.telegram import send_text

        with patch("tgbot.telegram.api") as api:
            send_text("token", 123, "https://example.com")

        params = api.call_args.args[2]
        self.assertEqual(
            params["link_preview_options"],
            '{"is_disabled": false}',
        )
        self.assertNotIn("disable_web_page_preview", params)

    def test_llm_provider_urls_have_safe_defaults(self):
        from tgbot import llm

        self.assertTrue(llm.GROQ_URL.startswith("https://"))
        self.assertTrue(llm.OPENAI_URL.startswith("https://"))
        self.assertTrue(llm.ANTHROPIC_URL.startswith("https://"))

    def test_dispatch_routes_alias_to_complex_handler(self):
        state = {}
        with patch("tgbot.bot.llm.llm_chat", return_value="answer") as handler:
            reply, file_path = dispatch(
                "/ask вопрос",
                state,
                chat_id=11,
                thread_id=22,
            )

        handler.assert_called_once_with(
            "вопрос",
            chat_id=11,
            thread_id=22,
            state=state,
        )
        self.assertEqual(reply, "answer")
        self.assertIsNone(file_path)
        self.assertTrue(state["_llm_done"])

    def test_greeting_intent_remains_deterministic(self):
        reply, file_path = natural_dispatch(
            "привет",
            {"voice_mode": False},
            chat_id=1,
            thread_id=None,
            topics={},
            routes={},
        )
        self.assertIsNone(file_path)
        self.assertIn("Привет", reply)

    def test_relative_due_parser_keeps_existing_format(self):
        now = datetime(2026, 1, 1, 12, 0)
        due = parse_due("30m", now)
        self.assertEqual(due, datetime(2026, 1, 1, 12, 30))

    def test_event_parser_keeps_existing_format(self):
        now = datetime(2026, 1, 1, 12, 0)
        start, end, title = parse_event("завтра 15:00 встреча на 2 часа", now)
        self.assertEqual(start, datetime(2026, 1, 2, 15, 0))
        self.assertEqual(end, datetime(2026, 1, 2, 17, 0))
        self.assertEqual(title, "встреча")

    def test_failed_daily_job_delivery_is_retried(self):
        from tgbot.jobs import jobs_scheduler

        job = {
            "id": "daily-1",
            "kind": "daily",
            "enabled": True,
            "chat_id": 123,
            "thread_id": None,
            "last": 0,
            "time": "09:00",
            "action": "report:briefing",
        }
        now = datetime(2026, 1, 1, 9, 0, 30)

        with (
            patch("tgbot.jobs.load_jobs", return_value=[job]),
            patch("tgbot.jobs.save_jobs") as save_jobs,
            patch("tgbot.jobs.datetime") as jobs_datetime,
            patch("tgbot.jobs.time.sleep", side_effect=StopIteration),
        ):
            jobs_datetime.now.return_value = now
            with self.assertRaises(StopIteration):
                jobs_scheduler(lambda *_args: (_ for _ in ()).throw(
                    RuntimeError("send failed")
                ))

        save_jobs.assert_not_called()
        self.assertEqual(job["last"], 0)


if __name__ == "__main__":
    unittest.main()
