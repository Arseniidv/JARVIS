
"""In-memory resolver for versioned tool adapters."""

from __future__ import annotations

from tgbot.tools.contracts import ToolAdapter


class AdapterResolutionError(Exception):
    """Base adapter resolution error."""
class AdapterNotFoundError(AdapterResolutionError):
    """Requested adapter is not registered."""
class AdapterVersionMismatchError(AdapterResolutionError):
    """Requested adapter version is not registered."""
class InMemoryAdapterResolver:
    """Resolves adapters by adapter key and version."""
    def __init__(self) -> None:
        self._adapters: dict[tuple[str, str], ToolAdapter] = {}
        self._adapter_name_counts: dict[str, int] = {}

    @staticmethod
    def _normalize_identifier(value: str, label: str) -> str:
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"Adapter {label} cannot be empty")
        return value.strip()

    async def register(
        self,
        name: str,
        version: str,
        adapter: ToolAdapter,
    ) -> None:
        name = self._normalize_identifier(name, "name")
        version = self._normalize_identifier(version, "version")

        key = (name, version)
        if key in self._adapters:
            raise ValueError(f"Adapter already registered: {name}@{version}")
        if not callable(getattr(adapter, "invoke", None)):
            raise TypeError("Adapter must implement invoke()")

        self._adapters[key] = adapter
        self._adapter_name_counts[name] = self._adapter_name_counts.get(name, 0) + 1

    async def resolve(
        self,
        name: str,
        version: str,
    ) -> ToolAdapter:
        name = self._normalize_identifier(name, "name")
        version = self._normalize_identifier(version, "version")
        key = (name, version)

        adapter = self._adapters.get(key)
        if adapter is not None:
            return adapter

        if self._adapter_name_counts.get(name, 0):
            raise AdapterVersionMismatchError(
                f"Adapter version unavailable: {name}@{version}"
            )

        raise AdapterNotFoundError(
            f"Adapter not found: {name}"
        )

    async def unregister(
        self,
        name: str,
        version: str,
    ) -> None:
        name = self._normalize_identifier(name, "name")
        version = self._normalize_identifier(version, "version")
        key = (name, version)

        if key not in self._adapters:
            raise AdapterNotFoundError(
                f"Adapter not found: {name}@{version}"
            )

        del self._adapters[key]
        remaining = self._adapter_name_counts[name] - 1
        if remaining:
            self._adapter_name_counts[name] = remaining
        else:
            del self._adapter_name_counts[name]

    def snapshot(self) -> tuple[tuple[str, str], ...]:
        return tuple(sorted(self._adapters))
