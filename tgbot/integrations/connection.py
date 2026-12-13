"""Provider-neutral connection lifecycle."""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from tgbot.integrations.credentials import CredentialStore
from tgbot.integrations.errors import IntegrationError
from tgbot.integrations.models import (
    Connection,
    ConnectionProposal,
    ConnectionStatus,
)
from tgbot.integrations.permissions import PermissionManager
from tgbot.integrations.registry import IntegrationRegistry


class ConnectionManager:
    def __init__(
        self,
        registry: IntegrationRegistry,
        credentials: CredentialStore,
        permissions: PermissionManager,
        *,
        now=None,
        proposal_ttl_seconds: int = 900,
    ):
        self.registry = registry
        self.credentials = credentials
        self.permissions = permissions
        self._now = now or (lambda: datetime.now(timezone.utc))
        self._proposal_ttl_seconds = proposal_ttl_seconds
        self._proposals: dict[str, ConnectionProposal] = {}

    def propose(
        self,
        *,
        user_id: str,
        provider_id: str,
        scopes: set[str],
    ) -> ConnectionProposal:
        provider = self.registry.get(provider_id)
        requested = frozenset(scopes)
        available = frozenset(
            scope
            for values in provider.permissions.values()
            for scope in values
        )
        unknown = requested - available
        if unknown:
            raise IntegrationError(
                "integration.scope_not_supported",
                f"Unsupported scopes: {', '.join(sorted(unknown))}",
                provider_id,
            )
        now = self._now()
        proposal = ConnectionProposal(
            proposal_id=uuid.uuid4().hex,
            user_id=user_id,
            provider_id=provider_id,
            mechanism=provider.mechanism,
            scopes=requested,
            status=ConnectionStatus.AWAITING_APPROVAL,
            expires_at=now + timedelta(seconds=self._proposal_ttl_seconds),
            created_at=now,
        )
        self._proposals[proposal.proposal_id] = proposal
        return proposal

    def approve_connection(
        self,
        *,
        proposal_id: str,
        user_id: str,
    ) -> Connection:
        proposal = self._proposals.get(proposal_id)
        if proposal is None:
            raise IntegrationError(
                "integration.proposal_not_found",
                "Connection proposal not found",
            )
        if proposal.user_id != user_id:
            raise IntegrationError(
                "integration.proposal_principal_mismatch",
                "Connection proposal belongs to another user",
            )
        if proposal.status != ConnectionStatus.AWAITING_APPROVAL:
            raise IntegrationError(
                "integration.proposal_not_pending",
                "Connection proposal is no longer pending",
            )
        if proposal.expires_at <= self._now():
            raise IntegrationError(
                "integration.proposal_expired",
                "Connection proposal expired",
            )

        self.permissions.grant_connection(
            user_id=user_id,
            provider_id=proposal.provider_id,
            scopes=set(proposal.scopes),
            source="connection_approval",
        )
        now = self._now()
        approved_proposal = ConnectionProposal(
            proposal_id=proposal.proposal_id,
            user_id=proposal.user_id,
            provider_id=proposal.provider_id,
            mechanism=proposal.mechanism,
            scopes=proposal.scopes,
            status=ConnectionStatus.AUTHORIZING,
            expires_at=proposal.expires_at,
            created_at=proposal.created_at,
        )
        self._proposals[proposal_id] = approved_proposal
        connection = Connection(
            connection_id=uuid.uuid4().hex,
            user_id=user_id,
            provider_id=proposal.provider_id,
            status=ConnectionStatus.AUTHORIZING,
            scopes=proposal.scopes,
            metadata={"proposal_id": proposal_id},
            created_at=now,
            updated_at=now,
        )
        self.registry.set_connection(connection)
        return connection

    def complete_authorization(
        self,
        *,
        user_id: str,
        provider_id: str,
        credentials: dict[str, object],
        verified: bool,
    ) -> Connection:
        connection = self.registry.get_connection(user_id, provider_id)
        if connection is None:
            raise IntegrationError(
                "integration.connection_not_found",
                "Connection not found",
                provider_id,
            )
        if connection.status not in (
            ConnectionStatus.AUTHORIZING,
            ConnectionStatus.EXCHANGING,
            ConnectionStatus.VERIFYING,
        ):
            raise IntegrationError(
                "integration.connection_not_authorizing",
                "Connection is not awaiting authorization",
                provider_id,
            )
        if not verified:
            failed = Connection(
                connection_id=connection.connection_id,
                user_id=user_id,
                provider_id=provider_id,
                status=ConnectionStatus.FAILED,
                scopes=connection.scopes,
                metadata=connection.metadata,
                created_at=connection.created_at,
                updated_at=self._now(),
            )
            self.registry.set_connection(failed)
            return failed

        self.credentials.set(user_id, provider_id, credentials)
        connected = Connection(
            connection_id=connection.connection_id,
            user_id=user_id,
            provider_id=provider_id,
            status=ConnectionStatus.CONNECTED,
            scopes=connection.scopes,
            metadata=connection.metadata,
            created_at=connection.created_at,
            updated_at=self._now(),
        )
        self.registry.set_connection(connected)
        return connected

    def disconnect(self, *, user_id: str, provider_id: str) -> None:
        connection = self.registry.get_connection(user_id, provider_id)
        if connection is None:
            raise IntegrationError(
                "integration.connection_not_found",
                "Connection not found",
                provider_id,
            )
        self.credentials.delete(user_id, provider_id)
        self.permissions.revoke(user_id, provider_id)
        disconnected = Connection(
            connection_id=connection.connection_id,
            user_id=user_id,
            provider_id=provider_id,
            status=ConnectionStatus.DISCONNECTED,
            scopes=connection.scopes,
            metadata=connection.metadata,
            created_at=connection.created_at,
            updated_at=self._now(),
        )
        self.registry.set_connection(disconnected)
