"""Provider-neutral integration and connection lifecycle contracts."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, runtime_checkable

from tgbot.domain.security import Principal
from tgbot.domain.types import RiskLevel
from tgbot.integrations.models import (
    Connection,
    ConnectionProposal,
    ProviderDefinition,
)


@dataclass(frozen=True)
class IntegrationCapabilityPublication:
    """Safe metadata published from an integration into the Tool Registry."""

    provider_id: str
    capability_name: str
    operation: str
    permission: str
    risk_level: RiskLevel
    adapter_key: str
    availability: bool
    input_schema_ref: str
    output_schema_ref: str


@dataclass(frozen=True)
class AuthorizationResult:
    """Opaque result produced by a trusted provider authorization adapter.

    ``credential_handle`` is a reference/handle, never a raw credential value.
    """

    authorization_id: str
    provider_id: str
    principal_id: str
    scopes: frozenset[str]
    credential_handle: str

    def __post_init__(self):
        object.__setattr__(self, "scopes", frozenset(self.scopes))


@runtime_checkable
class IntegrationRegistry(Protocol):
    async def get_provider(self, provider_id: str) -> ProviderDefinition:
        ...

    async def find_by_capability(
        self,
        capability: str,
    ) -> tuple[ProviderDefinition, ...]:
        ...

    async def publish(
        self,
        provider: ProviderDefinition,
    ) -> tuple[IntegrationCapabilityPublication, ...]:
        ...


@runtime_checkable
class ConnectionManager(Protocol):
    async def propose(
        self,
        *,
        principal: Principal,
        provider_id: str,
        scopes: frozenset[str],
    ) -> ConnectionProposal:
        ...

    async def approve(
        self,
        *,
        proposal_id: str,
        principal: Principal,
    ) -> Connection:
        ...

    async def complete(
        self,
        *,
        principal: Principal,
        provider_id: str,
        authorization_result: AuthorizationResult,
    ) -> Connection:
        ...

    async def disconnect(
        self,
        *,
        principal: Principal,
        provider_id: str,
    ) -> None:
        ...
