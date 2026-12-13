from __future__ import annotations
from dataclasses import dataclass
from typing import Protocol, Mapping, runtime_checkable

from tgbot.domain.immutable import immutable_mapping
from tgbot.domain.requests import AutomationRequest, UserRequest
from tgbot.domain.results import CoreResult, PendingInput
from tgbot.security.contracts import ExecutionContext
from tgbot.tools.contracts import ToolDefinition


Request = UserRequest | AutomationRequest


@dataclass(frozen=True)
class PlannedToolCall:
    """One tool invocation proposed by the planner."""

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
    """Channel-independent execution plan."""

    steps: tuple[PlannedToolCall, ...] = ()
    answer: str | None = None
    pending_input: PendingInput | None = None

    def __post_init__(self):
        object.__setattr__(self, "steps", tuple(self.steps))

        if self.pending_input is not None and self.steps:
            raise ValueError(
                "a plan requiring input cannot contain executable steps"
            )


@runtime_checkable
class Planner(Protocol):
    async def plan(
        self,
        request: Request,
        available_tools: tuple[ToolDefinition, ...],
    ) -> CorePlan:
        ...


@runtime_checkable
class ToolCatalog(Protocol):
    async def snapshot(self) -> tuple[ToolDefinition, ...]:
        ...


@runtime_checkable
class ExecutionContextFactory(Protocol):
    """Creates execution context using a trusted identity source."""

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


@runtime_checkable
class RequestHandler(Protocol):
    async def handle(self, request: Request) -> CoreResult:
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
