import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from tgbot.tools.legacy_adapter import LegacyToolAdapter
from tgbot.tools.resolver import (
    InMemoryAdapterResolver,
    AdapterNotFoundError,
    AdapterVersionMismatchError,
)


class LegacyToolAdapterTests(unittest.IsolatedAsyncioTestCase):

    async def test_adapter_calls_governed_run_tool(self):
        adapter = LegacyToolAdapter("system_status")
        context = SimpleNamespace(
            chat_id="chat-1",
            thread_id="thread-1",
            request_id="request-1",
            user_id="user-1",
            session_id="session-1",
            approval_id=None,
            state={},
        )

        with patch(
            "tgbot.tools.legacy_adapter.run_tool",
            return_value={"status": "ok"},
        ) as mocked:
            result = await adapter.invoke(
                {"detail": "short"},
                context,
                operation_metadata={},
            )

        self.assertEqual(result, {"status": "ok"})
        mocked.assert_called_once()

        args = mocked.call_args.args
        self.assertEqual(args[0], "system_status")
        self.assertEqual(args[1], {"detail": "short"})
        self.assertEqual(args[2]["user_id"], "user-1")

    async def test_adapter_does_not_forward_unknown_context_fields(self):
        adapter = LegacyToolAdapter("system_status")
        context = SimpleNamespace(
            chat_id="chat-1",
            user_id="user-1",
            session_id="session-1",
            state={},
            secret="must-not-leak",
            api_key="must-not-leak",
        )

        with patch(
            "tgbot.tools.legacy_adapter.run_tool",
            return_value={"status": "ok"},
        ) as mocked:
            await adapter.invoke({}, context, operation_metadata={})

        legacy_context = mocked.call_args.args[2]
        self.assertNotIn("secret", legacy_context)
        self.assertNotIn("api_key", legacy_context)

    async def test_adapter_rejects_non_mapping_arguments(self):
        adapter = LegacyToolAdapter("system_status")

        with self.assertRaises((TypeError, ValueError)):
            await adapter.invoke(
                None,
                SimpleNamespace(),
                operation_metadata={},
            )

    async def test_adapter_rejects_mismatched_tool_metadata(self):
        adapter = LegacyToolAdapter("system_status")

        with self.assertRaises((TypeError, ValueError)):
            await adapter.invoke(
                {},
                SimpleNamespace(),
                operation_metadata={"tool_name": "web_search"},
            )


class AdapterResolverTests(unittest.IsolatedAsyncioTestCase):

    async def test_unknown_adapter_raises(self):
        resolver = InMemoryAdapterResolver()

        with self.assertRaises(AdapterNotFoundError):
            await resolver.resolve("legacy:unknown", "1.0.0")

    async def test_wrong_version_raises(self):
        resolver = InMemoryAdapterResolver()
        adapter = SimpleNamespace(invoke=AsyncMock())

        await resolver.register("legacy:test", "1.0.0", adapter)

        with self.assertRaises(AdapterVersionMismatchError):
            await resolver.resolve("legacy:test", "2.0.0")

    async def test_resolver_returns_registered_adapter(self):
        resolver = InMemoryAdapterResolver()
        adapter = SimpleNamespace(invoke=AsyncMock())

        await resolver.register("legacy:test", "1.0.0", adapter)

        result = await resolver.resolve("legacy:test", "1.0.0")

        self.assertIs(result, adapter)


if __name__ == "__main__":
    unittest.main()
