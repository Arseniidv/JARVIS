"""Capability discovery and connection lookup."""
from __future__ import annotations

from tgbot.integrations.models import ConnectionStatus
from tgbot.integrations.registry import IntegrationRegistry


class ServiceDiscovery:
    def __init__(self, registry: IntegrationRegistry):
        self.registry = registry

    def discover(self, capability: str, user_id: str) -> dict[str, object]:
        providers = self.registry.find_by_capability(capability)
        candidates = []
        for provider in providers:
            connection = self.registry.get_connection(user_id, provider.provider_id)
            candidates.append({
                "provider_id": provider.provider_id,
                "name": provider.name,
                "mechanism": provider.mechanism.value,
                "connected": (
                    connection is not None
                    and connection.status == ConnectionStatus.CONNECTED
                ),
                "connection_status": (
                    connection.status.value if connection else "not_connected"
                ),
            })
        return {
            "capability": capability,
            "providers": candidates,
            "requires_connection": not any(
                item["connected"] for item in candidates
            ),
        }
