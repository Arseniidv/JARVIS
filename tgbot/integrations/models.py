"""Provider-neutral integration domain models."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Mapping

from tgbot.domain.immutable import immutable_mapping


class IntegrationMechanism(str, Enum):
    REST = "rest"
    GRAPHQL = "graphql"
    OAUTH = "oauth"
    MCP = "mcp"
    CLI = "cli"
    SDK = "sdk"
    BROWSER_AUTOMATION = "browser_automation"
    NATIVE = "native"
    DATABASE = "database"
    CUSTOM_API = "custom_api"


class ConnectionStatus(str, Enum):
    DISCOVERED = "discovered"
    PROPOSED = "proposed"
    AWAITING_APPROVAL = "awaiting_approval"
    AUTHORIZING = "authorizing"
    EXCHANGING = "exchanging"
    VERIFYING = "verifying"
    CONNECTED = "connected"
    REFRESHING = "refreshing"
    DISCONNECTED = "disconnected"
    REVOKED = "revoked"
    FAILED = "failed"


@dataclass(frozen=True)
class ProviderDefinition:
    provider_id: str
    name: str
    mechanism: IntegrationMechanism
    capabilities: tuple[str, ...]
    permissions: Mapping[str, tuple[str, ...]]
    operations: Mapping[str, Mapping[str, object]]
    config: Mapping[str, object]
    adapter_key: str
    enabled: bool = True

    def __post_init__(self):
        object.__setattr__(self, "capabilities", tuple(self.capabilities))
        object.__setattr__(
            self,
            "permissions",
            immutable_mapping({
                key: tuple(value) for key, value in self.permissions.items()
            }),
        )
        object.__setattr__(
            self,
            "operations",
            immutable_mapping(self.operations),
        )
        object.__setattr__(self, "config", immutable_mapping(self.config))


@dataclass(frozen=True)
class PermissionGrant:
    grant_id: str
    user_id: str
    provider_id: str
    scopes: frozenset[str]
    expires_at: datetime | None
    source: str
    created_at: datetime

    def __post_init__(self):
        object.__setattr__(self, "scopes", frozenset(self.scopes))


@dataclass(frozen=True)
class Connection:
    connection_id: str
    user_id: str
    provider_id: str
    status: ConnectionStatus
    scopes: frozenset[str]
    metadata: Mapping[str, object]
    created_at: datetime
    updated_at: datetime

    def __post_init__(self):
        object.__setattr__(self, "scopes", frozenset(self.scopes))
        object.__setattr__(self, "metadata", immutable_mapping(self.metadata))


@dataclass(frozen=True)
class ConnectionProposal:
    proposal_id: str
    user_id: str
    provider_id: str
    mechanism: IntegrationMechanism
    scopes: frozenset[str]
    status: ConnectionStatus
    expires_at: datetime
    created_at: datetime

    def __post_init__(self):
        object.__setattr__(self, "scopes", frozenset(self.scopes))


@dataclass(frozen=True)
class AuthorizationRequest:
    authorization_id: str
    provider_id: str
    mechanism: IntegrationMechanism
    authorization_url: str
    state: str
    code_verifier: str | None
    redirect_uri: str
    expires_at: datetime


@dataclass(frozen=True)
class ActionApproval:
    approval_id: str
    user_id: str
    provider_id: str
    action: str
    arguments_hash: str
    status: str
    one_time: bool
    expires_at: datetime
    created_at: datetime
