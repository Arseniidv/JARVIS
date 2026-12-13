from __future__ import annotations

from dataclasses import dataclass
from tgbot.core.contracts import ExecutionContextFactory, Planner
from tgbot.core.intelligence import IntelligenceCore
from tgbot.tools.executor import ToolExecutor
from tgbot.tools.legacy_adapter_factory import build_legacy_adapter_resolver
from tgbot.tools.legacy_catalog import build_legacy_tool_definitions
from tgbot.tools.registry import InMemoryToolRegistry


@dataclass(frozen=True)
class CoreRuntime:
    registry: InMemoryToolRegistry
    executor: ToolExecutor
    intelligence: IntelligenceCore


async def build_core_runtime(
    *,
    planner: Planner,
    context_factory: ExecutionContextFactory,
    governance,
) -> CoreRuntime:
    """Build and connect the Intelligence Core runtime."""

    # 1. Register available tool definitions.
    registry = InMemoryToolRegistry()

    for definition in build_legacy_tool_definitions():
        await registry.register(definition)

    # 2. Build adapters for legacy tools.
    adapter_resolver = await build_legacy_adapter_resolver()

    # 3. Create the centralized execution layer.
    executor = ToolExecutor(
        registry=registry,
        adapter_resolver=adapter_resolver,
        governance=governance,
    )

    # 4. Assemble the Intelligence Core.
    intelligence = IntelligenceCore(
        registry=registry,
        executor=executor,
        planner=planner,
        context_factory=context_factory,
    )

    return CoreRuntime(
        registry=registry,
        executor=executor,
        intelligence=intelligence,
    )
