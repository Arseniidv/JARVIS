"""Provider-neutral integration runtime composition."""
from __future__ import annotations

from typing import Mapping

from tgbot.integrations.adapters import AdapterFactory
from tgbot.integrations.connection import ConnectionManager
from tgbot.integrations.credentials import CredentialStore
from tgbot.integrations.discovery import ServiceDiscovery
from tgbot.integrations.errors import IntegrationError
from tgbot.integrations.models import ConnectionStatus
from tgbot.integrations.permissions import PermissionManager
from tgbot.integrations.registry import IntegrationRegistry


class IntegrationRuntime:
    def __init__(
        self,
        registry: IntegrationRegistry,
        credentials: CredentialStore,
        permissions: PermissionManager,
        connection_manager: ConnectionManager,
        adapter_factory: AdapterFactory | None = None,
    ):
        self.registry = registry
        self.credentials = credentials
        self.permissions = permissions
        self.connection_manager = connection_manager
        self.adapter_factory = adapter_factory or AdapterFactory()
        self.discovery = ServiceDiscovery(registry)

    def execute(
        self,
        *,
        user_id: str,
        provider_id: str,
        operation: str,
        arguments: Mapping[str, object],
        approval_id: str | None = None,
    ) -> object:
        provider = self.registry.get(provider_id)
        connection = self.registry.get_connection(user_id, provider_id)
        if connection is None or connection.status != ConnectionStatus.CONNECTED:
            raise IntegrationError(
                "integration.connection_not_connected",
                "Integration is not connected",
                provider_id,
            )

        operation_spec = provider.operations.get(operation)
        if operation_spec is None:
            raise IntegrationError(
                "integration.operation_not_found",
                f"Operation not found: {operation}",
                provider_id,
            )

        required_scope = operation_spec.get("permission")
        if required_scope and not self.permissions.has_scope(
            user_id,
            provider_id,
            str(required_scope),
        ):
            raise IntegrationError(
                "integration.permission_denied",
                "Required integration permission is missing",
                provider_id,
            )

        if operation_spec.get("requires_approval"):
            if approval_id is None or not self.permissions.check_action(
                approval_id=approval_id,
                user_id=user_id,
                provider_id=provider_id,
                action=f"{provider_id}.{operation}",
                arguments=arguments,
            ):
                raise IntegrationError(
                    "integration.approval_required",
                    "Action approval is required",
                    provider_id,
                )

        credentials = self.credentials.get(user_id, provider_id)
        if credentials is None:
            raise IntegrationError(
                "integration.credentials_missing",
                "Integration credentials are missing",
                provider_id,
            )
        adapter = self.adapter_factory.create(provider)
        return adapter.invoke(operation, arguments, credentials)
