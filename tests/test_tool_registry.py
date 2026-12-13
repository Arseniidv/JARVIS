import asyncio
import unittest

from tgbot.domain.types import RiskLevel
from tgbot.tools.contracts import CapabilityQuery, RetryPolicy, ToolDefinition
from tgbot.tools.legacy_catalog import build_legacy_tool_definitions
from tgbot.tools.registry import (
    AmbiguousToolVersionError,
    InMemoryToolRegistry,
    ToolNotFoundError,
)


def _definition(
    name="sample.read",
    version="1.0.0",
    *,
    permission="sample.read",
    availability=True,
):
    return ToolDefinition(
        name=name,
        version=version,
        description="Sample capability",
        input_schema={"type": "object", "properties": {}},
        output_schema={"type": "object"},
        permission=permission,
        risk_level=RiskLevel.LOW,
        timeout_seconds=3,
        retry_policy=RetryPolicy(),
        idempotent=True,
        availability=availability,
        adapter_key=f"test:{name}",
    )


class ToolRegistryTests(unittest.IsolatedAsyncioTestCase):

    async def test_register_and_resolve_definition(self):
        definition = _definition()
        registry = InMemoryToolRegistry()
        await registry.register(definition)

        self.assertIs(
            await registry.resolve("sample.read"),
            definition
        )

    async def test_resolve_unknown_tool_raises(self):
        registry = InMemoryToolRegistry()

        with self.assertRaises(ToolNotFoundError):
            await registry.resolve("missing")

    async def test_resolve_unknown_version_raises(self):
        registry = InMemoryToolRegistry([_definition()])

        with self.assertRaises(ToolNotFoundError):
            await registry.resolve("sample.read", "2.0.0")

    async def test_resolve_requires_version_when_ambiguous(self):
        registry = InMemoryToolRegistry([
            _definition(version="1.0.0"),
            _definition(version="2.0.0"),
        ])

        with self.assertRaises(AmbiguousToolVersionError):
            await registry.resolve("sample.read")

        self.assertEqual(
            (await registry.resolve("sample.read", "2.0.0")).version,
            "2.0.0",
        )

    async def test_duplicate_name_and_version_is_rejected(self):
        registry = InMemoryToolRegistry([_definition()])

        with self.assertRaises(ValueError):
            await registry.register(_definition())

    async def test_discover_filters_by_name_version_and_permission(self):
        registry = InMemoryToolRegistry([
            _definition(version="1.0.0", permission="sample.read"),
            _definition(version="2.0.0", permission="sample.admin"),
            _definition(name="sample.write", permission="sample.write"),
        ])

        found = await registry.discover(
            CapabilityQuery(
                "sample.read",
                requested_version="1.0.0",
                required_permission="sample.read",
            )
        )

        self.assertEqual(len(found), 1)
        self.assertEqual(found[0].version, "1.0.0")

    async def test_discover_hides_unavailable_by_default(self):
        registry = InMemoryToolRegistry([
            _definition(availability=False),
        ])

        self.assertEqual(
            await registry.discover(CapabilityQuery("sample.read")),
            (),
        )

        self.assertEqual(
            len(await registry.discover(
                CapabilityQuery("sample.read", available_only=False)
            )),
            1,
        )

    async def test_snapshot_is_stably_sorted(self):
        registry = InMemoryToolRegistry([
            _definition(name="z.tool"),
            _definition(name="a.tool"),
        ])

        self.assertEqual(
            [item.name for item in await registry.snapshot()],
            ["a.tool", "z.tool"],
        )

    async def test_registry_rejects_non_definition(self):
        registry = InMemoryToolRegistry()

        with self.assertRaises(TypeError):
            await registry.register({"name": "not-a-definition"})

    async def test_concurrent_registration_is_consistent(self):
        registry = InMemoryToolRegistry()

        definitions = [
            _definition(name=f"tool.{i}")
            for i in range(20)
        ]

        await asyncio.gather(
            *(registry.register(item) for item in definitions)
        )

        self.assertEqual(len(await registry.snapshot()), 20)

    async def test_legacy_catalog_publishes_all_known_legacy_tools(self):
        definitions = build_legacy_tool_definitions()

        self.assertGreaterEqual(len(definitions), 10)

        names = {item.name for item in definitions}

        self.assertIn("get_time", names)
        self.assertIn("run_git", names)
        self.assertIn("forget", names)

        self.assertTrue(
            all(item.version == "1.0.0" for item in definitions)
        )

        self.assertTrue(
            all(
                item.adapter_key.startswith("legacy:")
                for item in definitions
            )
        )

    async def test_legacy_catalog_does_not_publish_credentials(self):
        definitions = build_legacy_tool_definitions()

        for definition in definitions:
            self.assertFalse(hasattr(definition, "access_token"))
            self.assertFalse(hasattr(definition, "credentials"))


if __name__ == "__main__":
    unittest.main()
