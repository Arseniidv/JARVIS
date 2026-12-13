import asyncio
import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock

from tgbot.domain.security import Action, Principal
from tgbot.domain.types import RiskLevel
from tgbot.security.contracts import (
    AuthorizationDecision,
    CancellationToken,
    ExecutionContext,
)
from tgbot.tools.contracts import RetryPolicy, ToolDefinition
from tgbot.tools.executor import ToolExecutor
from tgbot.tools.registry import ToolNotFoundError
from tgbot.tools.resolver import AdapterNotFoundError


class TemporaryError(Exception):
    pass


def _definition(
    *,
    input_schema=None,
    output_schema=None,
    retry_policy=None,
    idempotent=True,
    timeout_seconds=1,
):
    return ToolDefinition(
        name="sample.read",
        version="1.0.0",
        description="Sample",
        input_schema=input_schema or {
            "type": "object",
            "properties": {},
        },
        output_schema=output_schema or {
            "type": "object",
            "properties": {},
        },
        permission="sample.read",
        risk_level=RiskLevel.LOW,
        timeout_seconds=timeout_seconds,
        retry_policy=retry_policy or RetryPolicy(),
        idempotent=idempotent,
        adapter_key="test:sample",
    )


def _context(**changes):
    values = {
        "trace_id": "trace-1",
        "request_id": "request-1",
        "workflow_id": None,
        "step_id": None,
        "principal": Principal(
            principal_id="principal-1",
            kind="user",
            trusted_channel="test",
            user_id="user-1",
            session_id="session-1",
        ),
        "session_id": "session-1",
        "permissions": frozenset({"sample.read"}),
        "idempotency_key": "idem-1",
        "deadline": None,
        "cancellation_token": None,
    }
    values.update(changes)
    return ExecutionContext(**values)


def _decision(
    *,
    allow=True,
    approval_required=False,
    approval_id=None,
):
    return AuthorizationDecision(
        allow=allow,
        deny_reason=None,
        approval_required=approval_required,
        permissions=frozenset({"sample.read"}),
        scope="test",
        expires_at=None,
        audit_id="audit-1",
        approval_id=approval_id,
    )


def _governance(decision=None, approved=True):
    return SimpleNamespace(
        authorize=AsyncMock(return_value=decision or _decision()),
        consume_approval=AsyncMock(return_value=approved),
    )


def _registry(definition=None, error=None):
    resolve = AsyncMock()
    if error is not None:
        resolve.side_effect = error
    else:
        resolve.return_value = definition or _definition()
    return SimpleNamespace(resolve=resolve)


def _resolver(adapter=None, error=None):
    resolve = AsyncMock()
    if error is not None:
        resolve.side_effect = error
    else:
        resolve.return_value = adapter or SimpleNamespace(
            invoke=AsyncMock(return_value={"status": "ok"})
        )
    return SimpleNamespace(resolve=resolve)


class ToolExecutorTests(unittest.IsolatedAsyncioTestCase):

    async def test_successful_invocation(self):
        adapter = SimpleNamespace(
            invoke=AsyncMock(return_value={"status": "ok"})
        )
        executor = ToolExecutor(
            _registry(),
            _resolver(adapter),
            _governance(),
        )

        result = await executor.invoke("sample.read", {}, _context())

        self.assertEqual(result.status.value, "succeeded")
        self.assertEqual(result.output["status"], "ok")
        adapter.invoke.assert_awaited_once()

    async def test_tool_not_found(self):
        executor = ToolExecutor(
            _registry(error=ToolNotFoundError()),
            _resolver(),
            _governance(),
        )

        result = await executor.invoke("missing", {}, _context())

        self.assertEqual(result.error.code, "tool.not_found")

    async def test_invalid_arguments_do_not_call_adapter(self):
        definition = _definition(
            input_schema={
                "type": "object",
                "required": ["query"],
                "properties": {"query": {"type": "string"}},
            }
        )
        adapter = SimpleNamespace(invoke=AsyncMock())
        executor = ToolExecutor(
            _registry(definition),
            _resolver(adapter),
            _governance(),
        )

        result = await executor.invoke("sample.read", {}, _context())

        self.assertEqual(result.error.code, "tool.invalid_arguments")
        adapter.invoke.assert_not_awaited()

    async def test_governance_denial_does_not_call_adapter(self):
        adapter = SimpleNamespace(invoke=AsyncMock())
        governance = _governance(_decision(allow=False))
        executor = ToolExecutor(
            _registry(),
            _resolver(adapter),
            governance,
        )

        result = await executor.invoke("sample.read", {}, _context())

        self.assertEqual(result.error.code, "governance.denied")
        adapter.invoke.assert_not_awaited()

    async def test_approval_required(self):
        governance = _governance(
            _decision(allow=False, approval_required=True)
        )
        executor = ToolExecutor(
            _registry(),
            _resolver(),
            governance,
        )

        result = await executor.invoke("sample.read", {}, _context())

        self.assertEqual(result.error.code, "approval_required")
        governance.consume_approval.assert_not_awaited()

    async def test_valid_approval_allows_execution(self):
        governance = _governance(
            _decision(
                allow=True,
                approval_required=True,
                approval_id="approval-1",
            )
        )
        adapter = SimpleNamespace(
            invoke=AsyncMock(return_value={"status": "ok"})
        )
        executor = ToolExecutor(
            _registry(),
            _resolver(adapter),
            governance,
        )

        result = await executor.invoke("sample.read", {}, _context())

        self.assertEqual(result.status.value, "succeeded")
        governance.consume_approval.assert_awaited_once()
        adapter.invoke.assert_awaited_once()

    async def test_adapter_not_found(self):
        executor = ToolExecutor(
            _registry(),
            _resolver(error=AdapterNotFoundError()),
            _governance(),
        )

        result = await executor.invoke("sample.read", {}, _context())

        self.assertEqual(result.error.code, "adapter.not_found")

    async def test_timeout(self):
        async def slow(*args, **kwargs):
            await asyncio.sleep(1)

        adapter = SimpleNamespace(invoke=slow)
        definition = _definition(timeout_seconds=0.01)
        executor = ToolExecutor(
            _registry(definition),
            _resolver(adapter),
            _governance(),
        )

        result = await executor.invoke("sample.read", {}, _context())

        self.assertEqual(result.status.value, "timed_out")
        self.assertEqual(result.error.code, "tool.timeout")

    async def test_adapter_exception_is_controlled(self):
        adapter = SimpleNamespace(
            invoke=AsyncMock(side_effect=RuntimeError("boom"))
        )
        executor = ToolExecutor(
            _registry(),
            _resolver(adapter),
            _governance(),
        )

        result = await executor.invoke("sample.read", {}, _context())

        self.assertEqual(result.error.code, "tool.execution_error")

    async def test_invalid_result(self):
        definition = _definition(
            output_schema={
                "type": "object",
                "required": ["status"],
                "properties": {"status": {"type": "string"}},
            }
        )
        adapter = SimpleNamespace(invoke=AsyncMock(return_value={"bad": "x"}))
        executor = ToolExecutor(
            _registry(definition),
            _resolver(adapter),
            _governance(),
        )

        result = await executor.invoke("sample.read", {}, _context())

        self.assertEqual(result.error.code, "tool.invalid_result")

    async def test_cancellation_is_preserved(self):
        started = asyncio.Event()

        async def blocked(*args, **kwargs):
            started.set()
            await asyncio.Event().wait()

        adapter = SimpleNamespace(invoke=blocked)
        executor = ToolExecutor(
            _registry(),
            _resolver(adapter),
            _governance(),
        )
        task = asyncio.create_task(
            executor.invoke("sample.read", {}, _context())
        )
        await started.wait()
        task.cancel()

        with self.assertRaises(asyncio.CancelledError):
            await task

    async def test_temporary_error_is_retried(self):
        adapter = SimpleNamespace(
            invoke=AsyncMock(
                side_effect=[
                    TemporaryError(),
                    {"status": "ok"},
                ]
            )
        )
        definition = _definition(
            retry_policy=RetryPolicy(
                max_attempts=2,
                retryable_errors=("TemporaryError",),
            )
        )
        executor = ToolExecutor(
            _registry(definition),
            _resolver(adapter),
            _governance(),
        )

        result = await executor.invoke("sample.read", {}, _context())

        self.assertEqual(result.status.value, "succeeded")
        self.assertEqual(result.retry_count, 1)
        self.assertEqual(adapter.invoke.await_count, 2)

    async def test_non_idempotent_operation_is_not_retried(self):
        adapter = SimpleNamespace(
            invoke=AsyncMock(
                side_effect=[
                    TemporaryError(),
                    {"status": "ok"},
                ]
            )
        )
        definition = _definition(
            retry_policy=RetryPolicy(
                max_attempts=2,
                retryable_errors=("TemporaryError",),
            ),
            idempotent=False,
        )
        executor = ToolExecutor(
            _registry(definition),
            _resolver(adapter),
            _governance(),
        )

        result = await executor.invoke("sample.read", {}, _context())

        self.assertEqual(result.error.code, "tool.execution_error")
        self.assertEqual(result.retry_count, 0)
        self.assertEqual(adapter.invoke.await_count, 1)

    async def test_secrets_are_removed_from_public_output(self):
        adapter = SimpleNamespace(
            invoke=AsyncMock(
                return_value={
                    "status": "ok",
                    "access_token": "secret",
                    "nested": {"api_key": "secret"},
                }
            )
        )
        executor = ToolExecutor(
            _registry(),
            _resolver(adapter),
            _governance(),
        )

        result = await executor.invoke("sample.read", {}, _context())

        self.assertNotIn("access_token", result.output)
        self.assertNotIn("api_key", result.output["nested"])


if __name__ == "__main__":
    unittest.main()
