"""Credential storage implementations."""
from __future__ import annotations

import json
import subprocess
from typing import Mapping, Protocol

from tgbot.integrations.errors import IntegrationError


class CredentialStore(Protocol):
    def get(self, user_id: str, provider_id: str) -> Mapping[str, object] | None:
        ...

    def set(
        self,
        user_id: str,
        provider_id: str,
        credentials: Mapping[str, object],
    ) -> None:
        ...

    def delete(self, user_id: str, provider_id: str) -> None:
        ...


class InMemoryCredentialStore:
    def __init__(self):
        self._values: dict[tuple[str, str], dict[str, object]] = {}

    def get(self, user_id: str, provider_id: str) -> dict[str, object] | None:
        value = self._values.get((user_id, provider_id))
        return dict(value) if value is not None else None

    def set(
        self,
        user_id: str,
        provider_id: str,
        credentials: Mapping[str, object],
    ) -> None:
        self._values[(user_id, provider_id)] = dict(credentials)

    def delete(self, user_id: str, provider_id: str) -> None:
        self._values.pop((user_id, provider_id), None)


class KeychainCredentialStore:
    """macOS Keychain storage for integration credentials."""

    SERVICE = "com.jarvis.integrations"

    def __init__(self, executable: str = "security"):
        self.executable = executable

    def _account(self, user_id: str, provider_id: str) -> str:
        return f"{user_id}:{provider_id}"

    def get(self, user_id: str, provider_id: str) -> dict[str, object] | None:
        account = self._account(user_id, provider_id)
        result = subprocess.run(
            [
                self.executable,
                "find-generic-password",
                "-s",
                self.SERVICE,
                "-a",
                account,
                "-w",
            ],
            capture_output=True,
            text=True,
            timeout=15,
        )
        if result.returncode != 0:
            if "could not be found" in result.stderr.lower():
                return None
            raise IntegrationError(
                "integration.credentials_read_failed",
                "Failed to read credentials",
                provider_id,
            )
        try:
            return json.loads(result.stdout.strip())
        except json.JSONDecodeError as exc:
            raise IntegrationError(
                "integration.credentials_corrupt",
                "Stored credentials are unreadable",
                provider_id,
            ) from exc

    def set(
        self,
        user_id: str,
        provider_id: str,
        credentials: Mapping[str, object],
    ) -> None:
        account = self._account(user_id, provider_id)
        value = json.dumps(credentials, ensure_ascii=False)
        result = subprocess.run(
            [
                self.executable,
                "add-generic-password",
                "-U",
                "-s",
                self.SERVICE,
                "-a",
                account,
                "-w",
                value,
            ],
            capture_output=True,
            text=True,
            timeout=15,
        )
        if result.returncode != 0:
            raise IntegrationError(
                "integration.credentials_write_failed",
                "Failed to store credentials",
                provider_id,
            )

    def delete(self, user_id: str, provider_id: str) -> None:
        account = self._account(user_id, provider_id)
        result = subprocess.run(
            [
                self.executable,
                "delete-generic-password",
                "-s",
                self.SERVICE,
                "-a",
                account,
            ],
            capture_output=True,
            text=True,
            timeout=15,
        )
        if result.returncode != 0 and "could not be found" not in result.stderr.lower():
            raise IntegrationError(
                "integration.credentials_delete_failed",
                "Failed to delete credentials",
                provider_id,
            )
