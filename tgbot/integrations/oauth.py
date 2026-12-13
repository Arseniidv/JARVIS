"""Provider-neutral OAuth 2.0 authorization and token exchange."""
from __future__ import annotations

import base64
import hashlib
import json
import secrets
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

from tgbot.integrations.errors import IntegrationError
from tgbot.integrations.models import (
    AuthorizationRequest,
    IntegrationMechanism,
    ProviderDefinition,
)


class OAuthManager:
    def __init__(self, timeout: int = 30):
        self.timeout = timeout

    def create_authorization(
        self,
        provider: ProviderDefinition,
        scopes: set[str],
        redirect_uri: str,
        *,
        ttl_seconds: int = 900,
    ) -> AuthorizationRequest:
        config = provider.config
        authorization_url = config.get("authorization_url")
        client_id = config.get("client_id")
        if not authorization_url or not client_id:
            raise IntegrationError(
                "integration.oauth_config_missing",
                "OAuth authorization_url and client_id are required",
                provider.provider_id,
            )
        state = secrets.token_urlsafe(32)
        code_verifier = secrets.token_urlsafe(64)
        challenge = base64.urlsafe_b64encode(
            hashlib.sha256(code_verifier.encode()).digest()
        ).decode().rstrip("=")
        params = {
            "response_type": "code",
            "client_id": str(client_id),
            "redirect_uri": redirect_uri,
            "scope": " ".join(sorted(scopes)),
            "state": state,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
        }
        separator = "&" if "?" in str(authorization_url) else "?"
        url = str(authorization_url) + separator + urllib.parse.urlencode(params)
        now = datetime.now(timezone.utc)
        return AuthorizationRequest(
            authorization_id=secrets.token_hex(16),
            provider_id=provider.provider_id,
            mechanism=IntegrationMechanism.OAUTH,
            authorization_url=url,
            state=state,
            code_verifier=code_verifier,
            redirect_uri=redirect_uri,
            expires_at=now + timedelta(seconds=ttl_seconds),
        )

    def validate_state(
        self,
        request: AuthorizationRequest,
        state: str,
    ) -> None:
        if request.expires_at <= datetime.now(timezone.utc):
            raise IntegrationError(
                "integration.oauth_request_expired",
                "OAuth authorization request expired",
                request.provider_id,
            )
        if request.state != state:
            raise IntegrationError(
                "integration.oauth_state_mismatch",
                "OAuth state mismatch",
                request.provider_id,
            )

    def exchange_code(
        self,
        provider: ProviderDefinition,
        code: str,
        redirect_uri: str,
        code_verifier: str,
    ) -> dict[str, object]:
        return self._token_request(
            provider,
            {
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": redirect_uri,
                "client_id": provider.config.get("client_id"),
                "code_verifier": code_verifier,
            },
        )

    def refresh(
        self,
        provider: ProviderDefinition,
        refresh_token: str,
    ) -> dict[str, object]:
        return self._token_request(
            provider,
            {
                "grant_type": "refresh_token",
                "refresh_token": refresh_token,
                "client_id": provider.config.get("client_id"),
            },
        )

    def _token_request(
        self,
        provider: ProviderDefinition,
        payload: dict[str, object],
    ) -> dict[str, object]:
        token_url = provider.config.get("token_url")
        if not token_url:
            raise IntegrationError(
                "integration.oauth_config_missing",
                "OAuth token_url is required",
                provider.provider_id,
            )
        data = urllib.parse.urlencode(payload).encode()
        request = urllib.request.Request(
            str(token_url),
            data=data,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                result = json.loads(response.read().decode())
        except Exception as exc:
            raise IntegrationError(
                "integration.oauth_exchange_failed",
                f"OAuth token request failed: {exc}",
                provider.provider_id,
                retryable=True,
            ) from exc
        if not isinstance(result, dict):
            raise IntegrationError(
                "integration.oauth_invalid_response",
                "OAuth token response is invalid",
                provider.provider_id,
            )
        return result
