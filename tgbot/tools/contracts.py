"""Provider-neutral contracts for tool discovery and execution."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping, Protocol, runtime_checkable

from tgbot.domain.immutable import immutable_mapping, to_plain
from tgbot.domain.results import ToolResult
from tgbot.domain.types import RiskLevel
from tgbot.security.contracts import ExecutionContext


@dataclass(frozen=True)
class CapabilityQuery:
    """A capability lookup request; it carries no user or security identity."""

    capability_name: str
    requested_version: str | None = None
    required_permission: str | None = None
    available_only: bool = True


@dataclass(frozen=True)
class RetryPolicy:
    """Bounded retry policy declared by a tool, enforced by the Executor."""

    max_attempts: int = 1
    retryable_errors: tuple[str, ...] = ()
    backoff_seconds: float = 0.0

    def __post_init__(self):
        if self.max_attempts < 1:
            raise ValueError("max_attempts must be at least 1")
        if self.backoff_seconds < 0:
            raise ValueError("backoff_seconds cannot be negative")
        object.__setattr__(self, "retryable_errors", tuple(self.retryable_errors))


@dataclass(frozen=True)
class ToolDefinition:
    """Immutable, serializable description of a capability.

    Runtime adapter instances and credentials must never be stored here.
    """

    name: str
    version: str
    description: str
    input_schema: Mapping[str, object]
    output_schema: Mapping[str, object]
    permission: str
    risk_level: RiskLevel
    timeout_seconds: float
    retry_policy: RetryPolicy
    idempotent: bool
    availability: bool = True
    adapter_key: str | None = None

    def __post_init__(self):
        if not self.name.strip():
            raise ValueError("tool name cannot be empty")
        if not self.version.strip():
            raise ValueError("tool version cannot be empty")
        if self.timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be positive")
        object.__setattr__(self, "input_schema", immutable_mapping(self.input_schema))
        object.__setattr__(self, "output_schema", immutable_mapping(self.output_schema))

    def to_dict(self) -> dict[str, object]:
        """Return a JSON-compatible representation without runtime objects."""
        return {
            "name": self.name,
            "version": self.version,
            "description": self.description,
            "input_schema": to_plain(self.input_schema),
            "output_schema": to_plain(self.output_schema),
            "permission": self.permission,
            "risk_level": self.risk_level.value,
            "timeout_seconds": self.timeout_seconds,
            "retry_policy": {
                "max_attempts": self.retry_policy.max_attempts,
                "retryable_errors": list(self.retry_policy.retryable_errors),
                "backoff_seconds": self.retry_policy.backoff_seconds,
            },
            "idempotent": self.idempotent,
            "availability": self.availability,
            "adapter_key": self.adapter_key,
        }


@runtime_checkable
class ToolRegistry(Protocol):
    async def discover(
        self,
        query: CapabilityQuery,
    ) -> tuple[ToolDefinition, ...]:
        ...

    async def resolve(
        self,
        name: str,
        version: str | None = None,
    ) -> ToolDefinition:
        ...

    async def register(self, definition: ToolDefinition) -> None:
        ...


@runtime_checkable
class ToolAdapter(Protocol):
    async def invoke(
        self,
        arguments: Mapping[str, object],
        context: ExecutionContext,
        *,
        operation_metadata: Mapping[str, object],
    ) -> object:
        ...


@runtime_checkable
class AdapterResolver(Protocol):
    async def resolve(self, name: str, version: str) -> ToolAdapter:
        ...


@runtime_checkable
class ToolExecutor(Protocol):
    async def invoke(
        self,
        name: str,
        arguments: Mapping[str, object],
        context: ExecutionContext,
    ) -> ToolResult:
        ...
