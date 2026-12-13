import unittest
from unittest.mock import AsyncMock
from tgbot.core.bootstrap import CoreRuntime, build_core_runtime
from tgbot.core.intelligence import IntelligenceCore
from tgbot.tools.executor import ToolExecutor
from tgbot.tools.registry import InMemoryToolRegistry

class CoreBootstrapTestCase(unittest.IsolatedAsyncioTestCase):
    async def test_build_core_runtime(self):
        # Mock dependencies
        mock_planner = AsyncMock()
        mock_context_factory = AsyncMock()
        mock_governance = AsyncMock()

        # Build the core runtime
        core_runtime: CoreRuntime = await build_core_runtime(
            planner=mock_planner,
            context_factory=mock_context_factory,
            governance=mock_governance,
        )

        # Assert that the core runtime is correctly built
        self.assertIsInstance(core_runtime, CoreRuntime)
        self.assertIsInstance(core_runtime.registry, InMemoryToolRegistry)
        self.assertIsInstance(core_runtime.executor, ToolExecutor)
        self.assertIsInstance(core_runtime.intelligence, IntelligenceCore)
    async def test_intelligence_core_components(self):
        planner = AsyncMock()
        context_factory = AsyncMock()
        governance = AsyncMock()

        runtime= await build_core_runtime(
            planner=planner,
            context_factory=context_factory,
            governance=governance,
        )
        definitions = await runtime.registry.snapshot()
        self.assertTrue(len(definitions) > 0)
        for definition in definitions:
            self.assertTrue(definition.name)
            self.assertTrue(definition.version)
            self.assertTrue(definition.adapter_key)

    if __name__ == "__main__":
        unittest.main()