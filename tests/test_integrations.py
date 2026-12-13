"""Tests for the provider-neutral integration runtime."""

import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from tgbot.integrations import (
    AdapterFactory,
    Connection,
    ConnectionManager,
    ConnectionStatus,
    InMemoryCredentialStore,
    IntegrationMechanism,
    IntegrationRegistry,
    IntegrationRuntime,
    PermissionManager,
    ProviderDefinition,
    RESTAdapter,
    ServiceDiscovery,
)
from tgbot.integrations.errors import IntegrationError
from tgbot.integrations.registry import JsonIntegrationRegistry
from tgbot.integrations.oauth import OAuthManager


def _provider():
    return ProviderDefinition(
        provider_id="sample",
        name="Sample API",
        mechanism=IntegrationMechanism.REST,
        capabilities=("sample.read",),
        permissions={"read": ("sample.read",)},
        operations={
            "read": {
                "method": "GET",
                "url": "https://example.test/items/{item_id}",
                "auth": {"type": "bearer", "credential": "access_token"},
                "permission": "sample.read",
            }
        },
        config={},
        adapter_key="rest",
    )


class IntegrationRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 1, 1, tzinfo=timezone.utc)
        self.registry = IntegrationRegistry()
        self.registry.register(_provider())
        self.credentials = InMemoryCredentialStore()
        self.permissions = PermissionManager(now=lambda: self.now)
        self.manager = ConnectionManager(
            self.registry,
            self.credentials,
            self.permissions,
            now=lambda: self.now,
        )

    def test_discovery_finds_provider_and_missing_connection(self):
        result = ServiceDiscovery(self.registry).discover("sample.read", "user-1")
        self.assertTrue(result["requires_connection"])
        self.assertEqual(result["providers"][0]["provider_id"], "sample")

    def test_connection_requires_approval_and_exact_user(self):
        proposal = self.manager.propose(
            user_id="user-1",
            provider_id="sample",
            scopes={"sample.read"},
        )
        with self.assertRaises(IntegrationError):
            self.manager.approve_connection(
                proposal_id=proposal.proposal_id,
                user_id="user-2",
            )
        connection = self.manager.approve_connection(
            proposal_id=proposal.proposal_id,
            user_id="user-1",
        )
        self.assertEqual(connection.status, ConnectionStatus.AUTHORIZING)
        self.assertTrue(
            self.permissions.has_scope("user-1", "sample", "sample.read")
        )

    def test_complete_authorization_stores_credentials_and_connects(self):
        proposal = self.manager.propose(
            user_id="user-1",
            provider_id="sample",
            scopes={"sample.read"},
        )
        self.manager.approve_connection(
            proposal_id=proposal.proposal_id,
            user_id="user-1",
        )
        connection = self.manager.complete_authorization(
            user_id="user-1",
            provider_id="sample",
            credentials={"access_token": "secret"},
            verified=True,
        )
        self.assertEqual(connection.status, ConnectionStatus.CONNECTED)
        self.assertEqual(
            self.credentials.get("user-1", "sample"),
            {"access_token": "secret"},
        )

    def test_disconnect_removes_credentials_and_permission(self):
        proposal = self.manager.propose(
            user_id="user-1",
            provider_id="sample",
            scopes={"sample.read"},
        )
        self.manager.approve_connection(
            proposal_id=proposal.proposal_id,
            user_id="user-1",
        )
        self.manager.complete_authorization(
            user_id="user-1",
            provider_id="sample",
            credentials={"access_token": "secret"},
            verified=True,
        )
        self.manager.disconnect(user_id="user-1", provider_id="sample")
        self.assertIsNone(self.credentials.get("user-1", "sample"))
        self.assertFalse(
            self.permissions.has_scope("user-1", "sample", "sample.read")
        )

    def test_action_approval_is_bound_to_exact_arguments(self):
        approval = self.permissions.request_action_approval(
            user_id="user-1",
            provider_id="sample",
            action="sample.delete",
            arguments={"item_id": "1"},
            one_time=False,
        )
        self.permissions.approve_action(approval.approval_id, "user-1")
        self.assertTrue(
            self.permissions.check_action(
                approval_id=approval.approval_id,
                user_id="user-1",
                provider_id="sample",
                action="sample.delete",
                arguments={"item_id": "1"},
            )
        )
        self.assertFalse(
            self.permissions.check_action(
                approval_id=approval.approval_id,
                user_id="user-1",
                provider_id="sample",
                action="sample.delete",
                arguments={"item_id": "2"},
            )
        )
        self.assertTrue(
            self.permissions.check_action(
                approval_id=approval.approval_id,
                user_id="user-1",
                provider_id="sample",
                action="sample.delete",
                arguments={"item_id": "1"},
            )
        )

    def test_unsupported_mechanism_is_explicit(self):
        provider = ProviderDefinition(
            provider_id="cli",
            name="CLI",
            mechanism=IntegrationMechanism.CLI,
            capabilities=("cli.run",),
            permissions={"run": ("cli.run",)},
            operations={},
            config={},
            adapter_key="cli",
        )
        with self.assertRaises(IntegrationError):
            AdapterFactory().create(provider)

    def test_rest_adapter_uses_bearer_credentials(self):
        response = unittest.mock.Mock()
        response.headers = {"Content-Type": "application/json"}
        response.read.return_value = b'{"ok": true}'
        response.__enter__ = lambda self: self
        response.__exit__ = lambda self, *args: None
        with patch("urllib.request.urlopen", return_value=response) as urlopen:
            result = RESTAdapter(_provider()).invoke(
                "read",
                {"item_id": "a b"},
                {"access_token": "token"},
            )
        self.assertEqual(result, {"ok": True})
        request = urlopen.call_args.args[0]
        self.assertIn("a%20b", request.full_url)
        self.assertEqual(request.headers["Authorization"], "Bearer token")

    def test_json_registry_persists_metadata_not_credentials(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "integrations.json"
            registry = JsonIntegrationRegistry(path)
            registry.register(_provider())
            registry.set_connection(
                Connection(
                    connection_id="connection-1",
                    user_id="user-1",
                    provider_id="sample",
                    status=ConnectionStatus.CONNECTED,
                    scopes=frozenset({"sample.read"}),
                    metadata={"account": "test"},
                    created_at=self.now,
                    updated_at=self.now,
                )
            )
            loaded = JsonIntegrationRegistry(path)
            self.assertEqual(loaded.get("sample").name, "Sample API")
            self.assertEqual(
                loaded.get_connection("user-1", "sample").status,
                ConnectionStatus.CONNECTED,
            )
            data = json.loads(path.read_text())
            self.assertNotIn("secret", json.dumps(data))

    def test_runtime_executes_only_connected_scoped_provider(self):
        proposal = self.manager.propose(
            user_id="user-1",
            provider_id="sample",
            scopes={"sample.read"},
        )
        self.manager.approve_connection(
            proposal_id=proposal.proposal_id,
            user_id="user-1",
        )
        self.manager.complete_authorization(
            user_id="user-1",
            provider_id="sample",
            credentials={"access_token": "token"},
            verified=True,
        )
        runtime = IntegrationRuntime(
            self.registry,
            self.credentials,
            self.permissions,
            self.manager,
        )
        response = unittest.mock.Mock()
        response.headers = {"Content-Type": "application/json"}
        response.read.return_value = b'{"ok": true}'
        response.__enter__ = lambda self: self
        response.__exit__ = lambda self, *args: None
        with patch("urllib.request.urlopen", return_value=response):
            result = runtime.execute(
                user_id="user-1",
                provider_id="sample",
                operation="read",
                arguments={"item_id": "1"},
            )
        self.assertEqual(result, {"ok": True})

    def test_oauth_authorization_uses_pkce_and_state(self):
        provider = ProviderDefinition(
            provider_id="oauth",
            name="OAuth API",
            mechanism=IntegrationMechanism.OAUTH,
            capabilities=("oauth.read",),
            permissions={"read": ("oauth.read",)},
            operations={
                "read": {
                    "method": "GET",
                    "url": "https://example.test/read",
                    "permission": "oauth.read",
                    "auth": {"type": "bearer", "credential": "access_token"},
                }
            },
            config={
                "authorization_url": "https://example.test/oauth/authorize",
                "token_url": "https://example.test/oauth/token",
                "client_id": "client",
            },
            adapter_key="rest",
        )
        request = OAuthManager().create_authorization(
            provider,
            {"oauth.read"},
            "http://127.0.0.1/callback",
        )
        self.assertIn("code_challenge=", request.authorization_url)
        self.assertIn("code_challenge_method=S256", request.authorization_url)
        self.assertIn("state=", request.authorization_url)
        self.assertIsNotNone(request.code_verifier)
        OAuthManager().validate_state(request, request.state)
        with self.assertRaises(IntegrationError):
            OAuthManager().validate_state(request, "wrong-state")


if __name__ == "__main__":
    unittest.main()
