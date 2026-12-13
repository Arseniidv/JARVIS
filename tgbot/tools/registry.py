"""In-memory implementation of the provider-neutral tool registry."""
from __future__ import annotations

import asyncio
from collections.abc import Iterable

from tgbot.tools.contracts import CapabilityQuery, ToolDefinition


class ToolNotFoundError(LookupError):
    """Raised when no matching tool definition exists."""


class AmbiguousToolVersionError(LookupError):
    """Raised when a tool name has multiple versions and none was requested."""


class InMemoryToolRegistry:
    """Thread-safe registry with a stable, immutable snapshot."""

    def __init__(self, definitions: Iterable[ToolDefinition] = ()) -> None:
        self._definitions: dict[tuple[str, str], ToolDefinition] = {}
        self._lock = asyncio.Lock()
        for definition in definitions:
            self._add(definition)

    @staticmethod
    def _add_to(
        definitions: dict[tuple[str, str], ToolDefinition],
        definition: ToolDefinition,
    ) -> None:
        if not isinstance(definition, ToolDefinition):
            raise TypeError("definition must be a ToolDefinition")

        key = (definition.name, definition.version)
        if key in definitions:
            raise ValueError(
                f"tool definition already registered: "
                f"{definition.name} {definition.version}"
            )
        definitions[key] = definition

    def _add(self, definition: ToolDefinition) -> None:
        self._add_to(self._definitions, definition)

    async def register(self, definition: ToolDefinition) -> None:
        async with self._lock:
            self._add(definition)

    async def resolve(
        self,
        name: str,
        version: str | None = None,
    ) -> ToolDefinition:
        async with self._lock:
            if version is not None:
                definition = self._definitions.get((name, version))
                if definition is None:
                    raise ToolNotFoundError(
                        f"tool not found: {name} {version}"
                    )
                return definition

            matches = [
                definition
                for (definition_name, _), definition
                in self._definitions.items()
                if definition_name == name
            ]
            if not matches:
                raise ToolNotFoundError(f"tool not found: {name}")
            if len(matches) > 1:
                raise AmbiguousToolVersionError(
                    f"tool has multiple versions: {name}"
                )
            return matches[0]

    async def discover(
        self,
        query: CapabilityQuery,
    ) -> tuple[ToolDefinition, ...]:
        async with self._lock:
            matches = [
                definition
                for definition in self._definitions.values()
                if definition.name == query.capability_name
                and (
                    query.requested_version is None
                    or definition.version == query.requested_version
                )
                and (
                    query.required_permission is None
                    or definition.permission == query.required_permission
                )
                and (
                    not query.available_only
                    or definition.availability
                )
            ]
        return tuple(sorted(matches, key=lambda item: item.version))

    async def snapshot(self) -> tuple[ToolDefinition, ...]:
        async with self._lock:
            definitions = tuple(self._definitions.values())
        return tuple(sorted(definitions, key=lambda item: (item.name, item.version)))
