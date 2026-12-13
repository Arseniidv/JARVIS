import unittest
from tgbot.tools.legacy_adapter import LegacyToolAdapter
from tgbot.tools.legacy_catalog import build_legacy_tool_definitions
from tgbot.tools.legacy_adapter_factory import (
    build_legacy_adapter_resolver,
)
from tgbot.tools.resolver import (
    AdapterNotFoundError,
    InMemoryAdapterResolver,
)

class TestLegacyAdapterFactory(unittest.IsolatedAsyncioTestCase):

    async def test_build_legacy_adapter_resolver(self):
        resolver = await build_legacy_adapter_resolver()
        self.assertIsInstance(resolver, InMemoryAdapterResolver)

        definitions = build_legacy_tool_definitions()

        for definition in definitions:
            adapter_key = definition.adapter_key

            if not adapter_key or not adapter_key.startswith("legacy:"):
                continue

            adapter = await resolver.resolve(
                name=adapter_key,
                version=definition.version,
            )

            self.assertIsInstance(adapter, LegacyToolAdapter)
            self.assertEqual(adapter.tool_name, definition.name)

    async def test_resolve_unknown_adapter_raises(self):
        resolver = await build_legacy_adapter_resolver()

        with self.assertRaises(AdapterNotFoundError):
            await resolver.resolve("legacy:unknown", "1.0.0")