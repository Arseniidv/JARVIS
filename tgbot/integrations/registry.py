"""Integration provider and connection registry."""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Mapping

from tgbot.domain.immutable import to_plain
from tgbot.integrations.errors import IntegrationError
from tgbot.integrations.models import (
    Connection,
    ConnectionStatus,
    IntegrationMechanism,
    ProviderDefinition,
)


class IntegrationRegistry:
    def __init__(self):
        self._providers: dict[str, ProviderDefinition] = {}
        self._connections: dict[str, Connection] = {}

    def register(self, provider: ProviderDefinition) -> None:
        if provider.provider_id in self._providers:
            raise IntegrationError(
                "integration.provider_exists",
                f"Provider already registered: {provider.provider_id}",
                provider.provider_id,
            )
        self._providers[provider.provider_id] = provider

    def get(self, provider_id: str) -> ProviderDefinition:
        provider = self._providers.get(provider_id)
        if provider is None:
            raise IntegrationError(
                "integration.provider_not_found",
                f"Provider not found: {provider_id}",
                provider_id,
            )
        return provider

    def find_by_capability(self, capability: str) -> tuple[ProviderDefinition, ...]:
        return tuple(
            provider
            for provider in self._providers.values()
            if provider.enabled and capability in provider.capabilities
        )

    def list_providers(self) -> tuple[ProviderDefinition, ...]:
        return tuple(self._providers.values())

    def set_connection(self, connection: Connection) -> None:
        key = (connection.user_id, connection.provider_id)
        self._connections[key] = connection

    def get_connection(
        self,
        user_id: str,
        provider_id: str,
    ) -> Connection | None:
        return self._connections.get((user_id, provider_id))

    def list_connections(self, user_id: str) -> tuple[Connection, ...]:
        return tuple(
            connection
            for (stored_user, _), connection in self._connections.items()
            if stored_user == user_id
        )

    def remove_connection(self, user_id: str, provider_id: str) -> None:
        self._connections.pop((user_id, provider_id), None)


class JsonIntegrationRegistry(IntegrationRegistry):
    """Persist provider metadata and connection state, never credentials."""

    def __init__(self, path: Path):
        super().__init__()
        self.path = Path(path)
        self._load()

    def register(self, provider: ProviderDefinition) -> None:
        super().register(provider)
        self._save()

    def set_connection(self, connection: Connection) -> None:
        super().set_connection(connection)
        self._save()

    def remove_connection(self, user_id: str, provider_id: str) -> None:
        super().remove_connection(user_id, provider_id)
        self._save()

    def _load(self) -> None:
        if not self.path.exists():
            return
        try:
            data = json.loads(self.path.read_text())
        except (OSError, json.JSONDecodeError) as exc:
            raise IntegrationError(
                "integration.registry_corrupt",
                f"Integration registry is unreadable: {exc}",
                retryable=False,
            ) from exc

        for item in data.get("providers", []):
            provider = ProviderDefinition(
                provider_id=item["provider_id"],
                name=item["name"],
                mechanism=IntegrationMechanism(item["mechanism"]),
                capabilities=tuple(item.get("capabilities", [])),
                permissions={
                    key: tuple(value)
                    for key, value in item.get("permissions", {}).items()
                },
                operations={
                    key: dict(value)
                    for key, value in item.get("operations", {}).items()
                },
                config=dict(item.get("config", {})),
                adapter_key=item["adapter_key"],
                enabled=item.get("enabled", True),
            )
            super().register(provider)

        for item in data.get("connections", []):
            connection = Connection(
                connection_id=item["connection_id"],
                user_id=item["user_id"],
                provider_id=item["provider_id"],
                status=ConnectionStatus(item["status"]),
                scopes=frozenset(item.get("scopes", [])),
                metadata=dict(item.get("metadata", {})),
                created_at=datetime.fromisoformat(item["created_at"]),
                updated_at=datetime.fromisoformat(item["updated_at"]),
            )
            super().set_connection(connection)

    def _save(self) -> None:
        data = {
            "providers": [
                {
                    "provider_id": provider.provider_id,
                    "name": provider.name,
                    "mechanism": provider.mechanism.value,
                    "capabilities": list(provider.capabilities),
                    "permissions": {
                        key: list(value)
                        for key, value in provider.permissions.items()
                    },
                    "operations": to_plain(provider.operations),
                    "config": to_plain(provider.config),
                    "adapter_key": provider.adapter_key,
                    "enabled": provider.enabled,
                }
                for provider in self._providers.values()
            ],
            "connections": [
                {
                    "connection_id": connection.connection_id,
                    "user_id": connection.user_id,
                    "provider_id": connection.provider_id,
                    "status": connection.status.value,
                    "scopes": sorted(connection.scopes),
                    "metadata": dict(connection.metadata),
                    "created_at": connection.created_at.isoformat(),
                    "updated_at": connection.updated_at.isoformat(),
                }
                for connection in self._connections.values()
            ],
        }
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(self.path.suffix + ".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2))
        tmp.replace(self.path)
