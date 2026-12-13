
import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import patch
from tgbot.core.planner import LLMPlanner
from tgbot.domain.requests import UserRequest


def make_request(content="Привет"):
    return UserRequest(
        request_id="request-1",
        user_id="user-1",
        session_id="session-1",
        channel="test",
        content=content,
        attachments=(),
        reply_context=None,
        preferences={},
        metadata={},
        timezone="Europe/Moscow",
        created_at=datetime.now(timezone.utc),
    )
def make_tool(name="get_weather"):
    return SimpleNamespace(
        name=name,
        version="1.0",
        description="Получить погоду",
        input_schema={
            "type": "object",
            "properties": {
                "city": {"type": "string"}
            },
            "required": ["city"],
        },
        output_schema={"type": "object"},
        permission="weather.read",
        risk_level="low",
        timeout_seconds=10,
        retry_policy=None,
        idempotent=True,
        availability=True,
        adapter_key="test:weather",
    )
class TestLLMPlanner(unittest.IsolatedAsyncioTestCase):
    async def test_returns_answer_without_tool_calls(self):
        planner = LLMPlanner()
        request = make_request()
        response = {
            "choices": [{
                "message": {
                    "content": "Здравствуйте!",
                    "tool_calls": None,
                }
            }]
        }
        with patch(
            "tgbot.core.planner.llm.get_llm_keys",
            return_value={"groq": "test-key", "model": "test-model"},
        ), patch.object(
            planner,
            "_send_groq_request",
            return_value=response,
        ):
            plan = await planner.plan(request, ())

        self.assertEqual(plan.answer, "Здравствуйте!")
        self.assertEqual(plan.steps, ())

    async def test_parses_registered_tool_call(self):
        planner = LLMPlanner()
        request = make_request("Какая погода в Риме?")
        tool = make_tool()

        response = {
            "choices": [{
                "message": {
                    "content": None,
                    "tool_calls": [{
                        "id": "call-1",
                        "type": "function",
                        "function": {
                            "name": "get_weather",
                            "arguments": '{"city": "Rome"}',
                        },
                    }],
                }
            }]
        }

        with patch(
            "tgbot.core.planner.llm.get_llm_keys",
            return_value={"groq": "test-key", "model": "test-model"},
        ), patch.object(
            planner,
            "_send_groq_request",
            return_value=response,
        ):
            plan = await planner.plan(request, (tool,))
        self.assertEqual(len(plan.steps), 1)
        self.assertEqual(plan.steps[0].tool_name, "get_weather")
        self.assertEqual(
            dict(plan.steps[0].arguments),
            {"city": "Rome"},
        )
    async def test_rejects_unknown_tool(self):
        planner = LLMPlanner()
        tool_calls = [{
            "id": "call-1",
            "type": "function",
            "function": {
                "name": "unknown_tool",
                "arguments": "{}",
            },
        }]
        with self.assertRaises((ValueError, KeyError)):
            planner._parse_tool_calls(tool_calls, (make_tool(),))
    async def test_rejects_invalid_json_arguments(self):
        planner = LLMPlanner()
        tool_calls = [{
            "id": "call-1",
            "type": "function",
            "function": {
                "name": "get_weather",
                "arguments": '{"city": ',
            },
        }]
        with self.assertRaises((ValueError, TypeError)):
            planner._parse_tool_calls(tool_calls, (make_tool(),))


if __name__ == "__main__":
    unittest.main()
