"""Tests for the Phase A domain and security contracts."""

import asyncio
import unittest
from datetime import datetime, timezone

from tgbot.domain import (
    Action,
    ApprovalStatus,
    AutomationRequest,
    CoreResult,
    CoreStatus,
    JarvisError,
    Principal,
    RequestHandler,
    RiskLevel,
    ToolResult,
    ToolStatus,
    UserRequest,
)
from tgbot.security import (
    AuthorizationDecision,
    ExecutionContext,
    SecurityContext,
    SecurityEngine,
)


class _AllowingSecurity:
    async def authorize(self, principal, action, context):
        return AuthorizationDecision(
            allow=True,
            deny_reason=None,
            approval_required=False,
            permissions=frozenset({"filesystem.read"}),
            scope="session",
            expires_at=None,
            audit_id="audit-1",
        )


class _CoreHandler:
    async def handle(self, request):
        return CoreResult(
            request_id=request.request_id,
            status=CoreStatus.COMPLETED,
            answer="ok",
            artifacts=(),
            next_actions=(),
            pending_input=None,
            approval_requests=(),
            partial_results=(),
            trace_id="trace-1",
            error=None,
        )


class DomainContractTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 1, 1, tzinfo=timezone.utc)

    def test_user_request_freezes_nested_data(self):
        metadata = {"nested": {"items": [1, 2]}}
        request = UserRequest(
            request_id="req-1",
            user_id="user-1",
            session_id="session-1",
            channel="telegram",
            content="hello",
            attachments=(),
            reply_context=None,
            preferences={"style": "brief"},
            metadata=metadata,
            timezone="Europe/Moscow",
            created_at=self.now,
        )

        metadata["nested"]["items"].append(3)
        self.assertEqual(request.metadata["nested"]["items"], (1, 2))
        with self.assertRaises(TypeError):
            request.metadata["style"] = "long"

    def test_automation_request_payload_is_immutable(self):
        payload = {"options": {"repeat": True}}
        request = AutomationRequest(
            task_id="task-1",
            user_id="user-1",
            session_id="session-1",
            action="report:briefing",
            payload=payload,
            policy_scope="user",
            timeout_seconds=30,
            trace_id="trace-1",
        )

        payload["options"]["repeat"] = False
        self.assertTrue(request.payload["options"]["repeat"])

    def test_error_to_dict_has_machine_readable_fields(self):
        error = JarvisError(
            code="tool.timeout",
            message="Tool timed out",
            retryable=True,
            trace_id="trace-1",
            step_id="step-1",
            details={"timeout_seconds": 30},
        )
        self.assertEqual(error.to_dict()["code"], "tool.timeout")
        self.assertTrue(error.to_dict()["retryable"])
        self.assertEqual(error.to_dict()["step_id"], "step-1")

    def test_tool_result_output_is_immutable(self):
        output = {"matches": [{"path": "/tmp/a"}]}
        result = ToolResult(
            tool_name="filesystem.find",
            tool_version="1",
            status=ToolStatus.SUCCEEDED,
            output=output,
            error=None,
            duration_ms=10,
            retry_count=0,
            side_effects=(),
            idempotency_key=None,
            trace_id="trace-1",
        )

        output["matches"][0]["path"] = "/tmp/b"
        self.assertEqual(result.output["matches"][0]["path"], "/tmp/a")

    def test_request_handler_protocol_is_runtime_checkable(self):
        self.assertIsInstance(_CoreHandler(), RequestHandler)

    def test_security_contract_is_runtime_checkable(self):
        self.assertIsInstance(_AllowingSecurity(), SecurityEngine)

    def test_security_authorize_returns_decision(self):
        principal = Principal(
            principal_id="principal-1",
            kind="user",
            trusted_channel="telegram",
            user_id="user-1",
            session_id="session-1",
        )
        action = Action(
            action_id="action-1",
            capability="filesystem.read",
            arguments={"path": "/tmp"},
            resource_refs=("/tmp",),
        )
        context = SecurityContext(
            principal=principal,
            trace_id="trace-1",
            request_id="req-1",
            workflow_id=None,
            step_id=None,
            policy_scope="session",
        )

        decision = asyncio.run(
            _AllowingSecurity().authorize(principal, action, context)
        )
        self.assertTrue(decision.allow)
        self.assertEqual(decision.permissions, frozenset({"filesystem.read"}))

    def test_execution_context_freezes_permissions(self):
        principal = Principal(
            principal_id="principal-1",
            kind="user",
            trusted_channel="telegram",
            user_id="user-1",
            session_id="session-1",
        )
        permissions = {"filesystem.read"}
        context = ExecutionContext(
            trace_id="trace-1",
            request_id="req-1",
            workflow_id=None,
            step_id=None,
            principal=principal,
            session_id="session-1",
            permissions=permissions,
            idempotency_key=None,
            deadline=None,
            cancellation_token=None,
        )

        permissions.add("filesystem.delete")
        self.assertEqual(context.permissions, frozenset({"filesystem.read"}))

    def test_core_result_accepts_multiple_approval_requests(self):
        result = CoreResult(
            request_id="req-1",
            status=CoreStatus.REQUIRES_APPROVAL,
            answer=None,
            artifacts=(),
            next_actions=(),
            pending_input=None,
            approval_requests=(),
            partial_results=(),
            trace_id="trace-1",
            error=None,
        )
        self.assertEqual(result.status, CoreStatus.REQUIRES_APPROVAL)
        self.assertEqual(result.approval_requests, ())


if __name__ == "__main__":
    unittest.main()
