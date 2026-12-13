"""Application contracts shared by Core and Automation."""
from __future__ import annotations

from typing import Protocol, runtime_checkable

from tgbot.domain.requests import AutomationRequest, UserRequest
from tgbot.domain.results import CoreResult


@runtime_checkable
class RequestHandler(Protocol):
    async def handle(self, request: UserRequest | AutomationRequest) -> CoreResult:
        ...
