
"""Factory for registering legacy tool adapters."""

from __future__ import annotations

from tgbot.tools.legacy_adapter import LegacyToolAdapter
from tgbot.tools.legacy_catalog import build_legacy_tool_definitions
from tgbot.tools.resolver import InMemoryAdapterResolver


async def build_legacy_adapter_resolver() -> InMemoryAdapterResolver:
    """Build a resolver containing all published legacy adapters."""

    resolver = InMemoryAdapterResolver()
    definitions = build_legacy_tool_definitions()

    for definition in definitions:
        adapter_key = definition.adapter_key

        if not adapter_key:
            raise ValueError(
                f"Tool '{definition.name}' has no adapter_key"
            )

        if not adapter_key.startswith("legacy:"):
            continue

        adapter = LegacyToolAdapter(
            tool_name=definition.name,
        )

        await resolver.register(
            name=adapter_key,
            version=definition.version,
            adapter=adapter,
        )

    return resolver
