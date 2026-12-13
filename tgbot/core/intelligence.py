"""Provider-neutral Intelligence Core orchestration."""

from __future__ import annotations

import asyncio
from collections.abc import Mapping

from tgbot.core.contracts import (
    CorePlan,
    ExecutionContextFactory,
    Planner,
    Request,
    ToolCatalog,
)
from tgbot.domain.results import CoreResult, PartialResult, PendingInput
from tgbot.domain.types import CoreStatus, ToolStatus
from tgbot.tools.contracts import ToolExecutor, ToolDefinition


class IntelligenceCore:
    """Coordinates request planning and sequential tool execution."""

    def __init__(
        self,
        *,
        registry: ToolCatalog,
        executor: ToolExecutor,
        planner: Planner,
        context_factory: ExecutionContextFactory,
    ) -> None:
        self._registry = registry
        self._executor = executor
        self._planner = planner
        self._context_factory = context_factory

    async def handle(self, request: Request) -> CoreResult:
        request_id = self._request_id(request)
        trace_id = self._trace_id(request)

        try:
            available_tools = await self._registry.snapshot()

            plan = await self._planner.plan(
                request=request,
                available_tools=available_tools,
            )

            if not isinstance(plan, CorePlan):
                raise TypeError("Planner must return a CorePlan.")

            if plan.pending_input is not None:
                return self._result(
                    request_id=request_id,
                    trace_id=trace_id,
                    status=CoreStatus.NEEDS_INPUT,
                    answer=plan.pending_input.prompt,
                    pending_input=plan.pending_input,
                )

            if not plan.steps:
                return self._result(
                    request_id=request_id,
                    trace_id=trace_id,
                    status=CoreStatus.COMPLETED,
                    answer=plan.answer,
                )

            tools_by_name = self._build_tool_index(available_tools)
            partial_results: list[PartialResult] = []

            workflow_id = request_id
            request_timeout = self._request_timeout(request)

            for step in plan.steps:
                definition = tools_by_name.get(step.tool_name)

                if definition is None:
                    return self._result(
                        request_id=request_id,
                        trace_id=trace_id,
                        status=CoreStatus.FAILED,
                        answer=(
                            f"Planner selected unavailable tool "
                            f"'{step.tool_name}'."
                        ),
                        partial_results=tuple(partial_results),
                    )

                timeout = self._effective_timeout(
                    request_timeout=request_timeout,
                    tool_definition=definition,
                )

                context = await self._context_factory.create(
                    request,
                    request_id=request_id,
                    trace_id=trace_id,
                    workflow_id=workflow_id,
                    step_id=step.step_id,
                    timeout_seconds=timeout,
                )

                result = await self._executor.invoke(
                    name=step.tool_name,
                    arguments=step.arguments,
                    context=context,
                )

                if result.status == ToolStatus.SUCCEEDED:
                    partial_results.append(
                        PartialResult(
                            step_id=step.step_id,
                            output=dict(result.output or {}),
                        )
                    )
                    continue

                if result.status == ToolStatus.CANCELLED:
                    return self._result(
                        request_id=request_id,
                        trace_id=trace_id,
                        status=CoreStatus.CANCELLED,
                        answer=f"Execution of '{step.tool_name}' was cancelled.",
                        partial_results=tuple(partial_results),
                    )

                error_code = getattr(result.error, "code", None)

                if error_code == "approval_required":
                    return self._result(
                        request_id=request_id,
                        trace_id=trace_id,
                        status=CoreStatus.REQUIRES_APPROVAL,
                        answer=(
                            f"Tool '{step.tool_name}' requires approval "
                            "before execution."
                        ),
                        partial_results=tuple(partial_results),
                    )

                return self._result(
                    request_id=request_id,
                    trace_id=trace_id,
                    status=CoreStatus.FAILED,
                    answer=(
                        f"Execution of '{step.tool_name}' failed. "
                        "The remaining steps were not executed."
                    ),
                    partial_results=tuple(partial_results),
                )

            return self._result(
                request_id=request_id,
                trace_id=trace_id,
                status=CoreStatus.COMPLETED,
                answer=plan.answer or "All planned steps were executed successfully.",
                partial_results=tuple(partial_results),
            )

        except asyncio.CancelledError:
            raise

        except Exception as exc:
            return self._result(
                request_id=request_id,
                trace_id=trace_id,
                status=CoreStatus.FAILED,
                answer=f"Core processing failed: {type(exc).__name__}.",
            )

    @staticmethod
    def _build_tool_index(
        definitions: tuple[ToolDefinition, ...],
    ) -> dict[str, ToolDefinition]:
        result: dict[str, ToolDefinition] = {}

        for definition in definitions:
            if not definition.availability:
                continue

            if definition.name in result:
                raise ValueError(
                    f"Multiple available versions found for tool "
                    f"'{definition.name}'."
                )

            result[definition.name] = definition

        return result

    @staticmethod
    def _request_id(request: Request) -> str:
        value = getattr(request, "request_id", None)

        if value is None:
            value = getattr(request, "task_id", None)

        if not value:
            raise ValueError("Request must contain request_id or task_id.")

        return str(value)

    @staticmethod
    def _trace_id(request: Request) -> str:
        value = getattr(request, "trace_id", None)

        if value:
            return str(value)

        metadata = getattr(request, "metadata", None)

        if isinstance(metadata, Mapping):
            value = metadata.get("trace_id")
            if value:
                return str(value)

        return IntelligenceCore._request_id(request)

    @staticmethod
    def _request_timeout(request: Request) -> float | None:
        value = getattr(request, "timeout_seconds", None)

        if value is None:
            return None

        timeout = float(value)

        if timeout <= 0:
            raise ValueError("Request timeout_seconds must be positive.")

        return timeout

    @staticmethod
    def _effective_timeout(
        *,
        request_timeout: float | None,
        tool_definition: ToolDefinition,
    ) -> float:
        if request_timeout is None:
            return tool_definition.timeout_seconds

        return min(request_timeout, tool_definition.timeout_seconds)

    @staticmethod
    def _result(
        *,
        request_id: str,
        trace_id: str,
        status: CoreStatus,
        answer: str | None,
        pending_input: PendingInput | None = None,
        partial_results: tuple[PartialResult, ...] = (),
    ) -> CoreResult:
        return CoreResult(
            request_id=request_id,
            status=status,
            answer=answer,
            artifacts=(),
            next_actions=(),
            pending_input=pending_input,
            approval_requests=(),
            partial_results=partial_results,
            trace_id=trace_id,
            error=None,
        )
