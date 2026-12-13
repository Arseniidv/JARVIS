"""Provider-neutral integration runtime."""
from __future__ import annotations

from tgbot.integrations.adapters import AdapterFactory, RESTAdapter
from tgbot.integrations.connection import ConnectionManager
from tgbot.integrations.credentials import (
    InMemoryCredentialStore,
    KeychainCredentialStore,
)
from tgbot.integrations.discovery import ServiceDiscovery
from tgbot.integrations.models import (
    AuthorizationRequest,
    Connection,
    ConnectionProposal,
    ConnectionStatus,
    IntegrationMechanism,
    PermissionGrant,
    ProviderDefinition,
)
from tgbot.integrations.oauth import OAuthManager
from tgbot.integrations.permissions import PermissionManager
from tgbot.integrations.registry import (
    IntegrationRegistry,
    JsonIntegrationRegistry,
)
from tgbot.integrations.runtime import IntegrationRuntime

__all__ = [
    "AdapterFactory",
    "AuthorizationRequest",
    "Connection",
    "ConnectionManager",
    "ConnectionProposal",
    "ConnectionStatus",
    "InMemoryCredentialStore",
    "IntegrationMechanism",
    "IntegrationRegistry",
    "JsonIntegrationRegistry",
    "KeychainCredentialStore",
    "OAuthManager",
    "PermissionGrant",
    "PermissionManager",
    "ProviderDefinition",
    "RESTAdapter",
    "IntegrationRuntime",
    "ServiceDiscovery",
]
