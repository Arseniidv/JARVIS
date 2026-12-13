"""Integration-specific errors."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class IntegrationError(Exception):
    code: str
    message: str
    provider_id: str | None = None
    retryable: bool = False

    def __str__(self):
        return self.message
