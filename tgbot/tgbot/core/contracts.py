
"""Provider-neutral contracts for the Intelligence Core."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping, Protocol, runtime_checkable

from tgbot.domain.contracts import RequestHandler
from tgbot.domain.immutable import immutable_mapping
from tgbot.domain.requests import AutomationRequest, UserRequest
from tgbot.domain.results import CoreResult, PendingInput
from tgbot.security.contracts import ExecutionContext
from tgbot.tools.contracts import ToolDefinition


Request = UserRequest | AutomationRequest


@dataclass(frozen=True)
class PlannedToolCall:
    """One tool invocation in a Core execution plan."""

    step_id: str
    tool_name: str
    arguments: Mapping[str, object]

    def __post_init__(self):
        if not self.step_id.strip():
            raise ValueError("step_id cannot be empty")

        if not self.tool_name.strip():
            raise ValueError("tool_name cannot be empty")

        object.__setattr__(
            self,
            "arguments",
            immutable_mapping(self.arguments),
        )


@dataclass(frozen=True)
class CorePlan:
    """Plan produced by the Intelligence Core planner."""

    steps: tuple[PlannedToolCall, ...] = ()
    answer: str | None = None
    pending_input: PendingInput | None = None

    def __post_init__(self):
        object.__setattr__(self, "steps", tuple(self.steps))

        if self.pending_input is not None and self.steps:
            raise ValueError(
                "a plan requiring input cannot contain executable steps"
            )

        if any(
            not isinstance(step, PlannedToolCall)
            for step in self.steps
        ):
            raise TypeError(
                "all steps must be PlannedToolCall instances"
            )


@runtime_checkable
class Planner(Protocol):
    """Creates an execution plan from a request and available tools."""

    async def plan(
        self,
        request: Request,
        available_tools: tuple[ToolDefinition, ...],
    ) -> CorePlan:
        ...


@runtime_checkable
class ToolCatalog(Protocol):
    """Provides access to registered tool definitions."""

    async def snapshot(self) -> tuple[ToolDefinition, ...]:
        ...


@runtime_checkable
class ExecutionContextFactory(Protocol):
    """Creates a trusted execution context for a planned tool call."""

    async def create(
        self,
        request: Request,
        *,
        request_id: str,
        trace_id: str,
        workflow_id: str,
        step_id: str,
        timeout_seconds: float | None,
    ) -> ExecutionContext:
        ...


__all__ = [
    "AutomationRequest",
    "CorePlan",
    "CoreResult",
    "ExecutionContextFactory",
    "PlannedToolCall",
    "Planner",
    "Request",
    "RequestHandler",
    "ToolCatalog",
    "UserRequest",
]
