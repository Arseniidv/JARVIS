"""Contract tests for the first Tool System migration slice."""

import unittest
from typing import Mapping

from tgbot.domain.types import RiskLevel
from tgbot.core.contracts import RequestHandler as CoreRequestHandler
from tgbot.domain.contracts import RequestHandler as DomainRequestHandler
from tgbot.domain.security import Principal
from tgbot.integrations.contracts import (
    AuthorizationResult,
    ConnectionManager,
    IntegrationCapabilityPublication,
    IntegrationRegistry,
)
from tgbot.security.contracts import ExecutionContext
from tgbot.tools import run_tool, tool_defs
from tgbot.governance.contracts import GovernanceEngineContract
from tgbot.tools.contracts import (
    AdapterResolver,
    CapabilityQuery,
    RetryPolicy,
    ToolAdapter,
    ToolDefinition,
    ToolExecutor,
    ToolRegistry,
)


class _Registry:
    async def discover(self, query):
        return ()

    async def resolve(self, name, version=None):
        raise LookupError(name)

    async def register(self, definition):
        return None


class _Adapter:
    async def invoke(self, arguments, context, *, operation_metadata):
        return {"ok": True}


class _Resolver:
    async def resolve(self, name, version):
        return _Adapter()


class _Executor:
    async def invoke(self, name, arguments, context):
        raise NotImplementedError


class _Governance:
    async def authorize(self, context, action):
        raise NotImplementedError

    async def consume_approval(self, *, approval_id, principal, action):
        return False


class _IntegrationRegistry:
    async def get_provider(self, provider_id):
        raise LookupError(provider_id)

    async def find_by_capability(self, capability):
        return ()

    async def publish(self, provider):
        return ()


class _ConnectionManager:
    async def propose(self, *, principal, provider_id, scopes):
        raise NotImplementedError

    async def approve(self, *, proposal_id, principal):
        raise NotImplementedError

    async def complete(
        self, *, principal, provider_id, authorization_result
    ):
        raise NotImplementedError

    async def disconnect(self, *, principal, provider_id):
        return None


class ToolContractTests(unittest.TestCase):
    def test_tool_definition_freezes_nested_schemas(self):
        schema = {"properties": {"path": {"type": "string"}}}
        definition = ToolDefinition(
            name="filesystem.find",
            version="1.0",
            description="Find a file",
            input_schema=schema,
            output_schema={"type": "object"},
            permission="filesystem.read",
            risk_level=RiskLevel.LOW,
            timeout_seconds=5,
            retry_policy=RetryPolicy(),
            idempotent=True,
        )
        schema["properties"]["path"]["type"] = "integer"
        self.assertEqual(
            definition.input_schema["properties"]["path"]["type"],
            "string",
        )
        plain = definition.to_dict()
        self.assertEqual(
            plain["input_schema"]["properties"]["path"]["type"],
            "string",
        )
        with self.assertRaises(TypeError):
            definition.input_schema["properties"]["new"] = {}

    def test_retry_policy_rejects_invalid_values(self):
        with self.assertRaises(ValueError):
            RetryPolicy(max_attempts=0)
        with self.assertRaises(ValueError):
            RetryPolicy(backoff_seconds=-1)

    def test_registry_protocol_is_runtime_checkable(self):
        self.assertIsInstance(_Registry(), ToolRegistry)

    def test_adapter_protocol_is_runtime_checkable(self):
        self.assertIsInstance(_Adapter(), ToolAdapter)

    def test_resolver_protocol_is_runtime_checkable(self):
        self.assertIsInstance(_Resolver(), AdapterResolver)

    def test_executor_protocol_is_runtime_checkable(self):
        self.assertIsInstance(_Executor(), ToolExecutor)

    def test_core_request_handler_is_compatibility_alias(self):
        self.assertIs(CoreRequestHandler, DomainRequestHandler)

    def test_capability_query_has_no_principal_or_user_id(self):
        query = CapabilityQuery("system.status")
        self.assertEqual(query.capability_name, "system.status")
        self.assertFalse(hasattr(query, "user_id"))
        self.assertFalse(hasattr(query, "principal"))

    def test_integration_publication_contains_no_credentials(self):
        publication = IntegrationCapabilityPublication(
            provider_id="calendar",
            capability_name="calendar.event.create",
            operation="create_event",
            permission="calendar.write",
            risk_level=RiskLevel.HIGH,
            adapter_key="calendar.rest",
            availability=True,
            input_schema_ref="schema://calendar/create",
            output_schema_ref="schema://calendar/event",
        )
        self.assertFalse(hasattr(publication, "credentials"))
        self.assertFalse(hasattr(publication, "access_token"))

    def test_authorization_result_contains_only_opaque_handle(self):
        result = AuthorizationResult(
            authorization_id="auth-1",
            provider_id="calendar",
            principal_id="user-1",
            scopes=frozenset({"calendar.read"}),
            credential_handle="credential-ref-1",
        )
        self.assertEqual(result.credential_handle, "credential-ref-1")
        self.assertFalse(hasattr(result, "access_token"))

    def test_governance_contract_is_runtime_checkable(self):
        self.assertIsInstance(_Governance(), GovernanceEngineContract)

    def test_integration_registry_contract_is_runtime_checkable(self):
        self.assertIsInstance(_IntegrationRegistry(), IntegrationRegistry)

    def test_connection_manager_contract_is_runtime_checkable(self):
        self.assertIsInstance(_ConnectionManager(), ConnectionManager)

    def test_legacy_tools_import_surface_is_preserved(self):
        self.assertTrue(callable(run_tool))
        self.assertTrue(callable(tool_defs))
        self.assertTrue(any(
            item["function"]["name"] == "get_time"
            for item in tool_defs()
        ))


if __name__ == "__main__":
    unittest.main()
