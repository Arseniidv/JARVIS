"""Provider-neutral adapter factory and REST/GraphQL adapters."""
from __future__ import annotations

import json
import ipaddress
import urllib.parse
import urllib.request
from typing import Mapping, Protocol

from tgbot.integrations.errors import IntegrationError
from tgbot.domain.immutable import to_plain
from tgbot.integrations.models import IntegrationMechanism, ProviderDefinition


class IntegrationAdapter(Protocol):
    def invoke(
        self,
        operation: str,
        arguments: Mapping[str, object],
        credentials: Mapping[str, object],
    ) -> object:
        ...


class RESTAdapter:
    def __init__(self, provider: ProviderDefinition, timeout: int = 30):
        self.provider = provider
        self.timeout = timeout

    def invoke(
        self,
        operation: str,
        arguments: Mapping[str, object],
        credentials: Mapping[str, object],
    ) -> object:
        spec = self.provider.operations.get(operation)
        if spec is None:
            raise IntegrationError(
                "integration.operation_not_found",
                f"Operation not found: {operation}",
                self.provider.provider_id,
            )
        method = str(spec.get("method", "GET")).upper()
        url = self._render(str(spec["url"]), arguments)
        self._validate_url(url)
        headers = {
            str(key): str(value)
            for key, value in spec.get("headers", {}).items()
        }
        auth = spec.get("auth", {})
        auth_type = auth.get("type")
        if auth_type == "bearer":
            token = credentials.get(auth.get("credential", "access_token"))
            if not token:
                raise IntegrationError(
                    "integration.credentials_missing",
                    "Access token is missing",
                    self.provider.provider_id,
                )
            headers["Authorization"] = f"Bearer {token}"
        elif auth_type == "header":
            name = auth.get("header")
            credential = auth.get("credential", "api_key")
            value = credentials.get(credential)
            if not name or not value:
                raise IntegrationError(
                    "integration.credentials_missing",
                    "API credential is missing",
                    self.provider.provider_id,
                )
            headers[str(name)] = str(value)

        body = None
        if method in ("POST", "PUT", "PATCH"):
            body = json.dumps(
                to_plain(spec.get("body", arguments)),
                ensure_ascii=False,
            ).encode()
            headers.setdefault("Content-Type", "application/json")

        request = urllib.request.Request(
            url,
            data=body,
            headers=headers,
            method=method,
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                content_type = response.headers.get("Content-Type", "")
                data = response.read()
        except Exception as exc:
            raise IntegrationError(
                "integration.provider_unavailable",
                f"Provider request failed: {exc}",
                self.provider.provider_id,
                retryable=True,
            ) from exc

        if "application/json" in content_type:
            return json.loads(data.decode())
        return data.decode(errors="replace")

    @staticmethod
    def _render(url: str, arguments: Mapping[str, object]) -> str:
        return url.format(**{
            key: urllib.parse.quote(str(value), safe="")
            for key, value in arguments.items()
        })

    def _validate_url(self, url: str) -> None:
        parsed = urllib.parse.urlparse(url)
        allowed_schemes = self.provider.config.get("allowed_schemes", ("https",))
        allowed_hosts = self.provider.config.get("allowed_hosts")
        if parsed.scheme not in allowed_schemes:
            raise IntegrationError(
                "integration.endpoint_scheme_denied",
                "Integration endpoint scheme is denied",
                self.provider.provider_id,
            )
        if not parsed.hostname:
            raise IntegrationError(
                "integration.endpoint_invalid",
                "Integration endpoint is invalid",
                self.provider.provider_id,
            )
        if allowed_hosts and parsed.hostname not in allowed_hosts:
            raise IntegrationError(
                "integration.endpoint_host_denied",
                "Integration endpoint host is denied",
                self.provider.provider_id,
            )
        try:
            address = ipaddress.ip_address(parsed.hostname)
        except ValueError:
            return
        if address.is_private or address.is_loopback or address.is_link_local:
            raise IntegrationError(
                "integration.endpoint_private_address",
                "Private integration endpoints are denied",
                self.provider.provider_id,
            )


class AdapterFactory:
    def create(self, provider: ProviderDefinition) -> IntegrationAdapter:
        if provider.adapter_key in ("rest", "graphql", "custom_api"):
            return RESTAdapter(provider)
        raise IntegrationError(
            "integration.mechanism_unsupported",
            f"Mechanism is not implemented: {provider.mechanism.value}",
            provider.provider_id,
        )
