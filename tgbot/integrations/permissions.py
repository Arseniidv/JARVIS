"""Connection and action approval management."""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timedelta, timezone
from typing import Mapping

from tgbot.domain.immutable import to_plain
from tgbot.integrations.errors import IntegrationError
from tgbot.integrations.models import ActionApproval, PermissionGrant


class PermissionManager:
    def __init__(self, now=None):
        self._now = now or (lambda: datetime.now(timezone.utc))
        self._grants: dict[tuple[str, str], PermissionGrant] = {}
        self._approvals: dict[str, ActionApproval] = {}

    def grant_connection(
        self,
        user_id: str,
        provider_id: str,
        scopes: set[str],
        *,
        expires_at: datetime | None = None,
        source: str = "connection_approval",
    ) -> PermissionGrant:
        now = self._now()
        grant = PermissionGrant(
            grant_id=uuid.uuid4().hex,
            user_id=user_id,
            provider_id=provider_id,
            scopes=frozenset(scopes),
            expires_at=expires_at,
            source=source,
            created_at=now,
        )
        self._grants[(user_id, provider_id)] = grant
        return grant

    def has_scope(
        self,
        user_id: str,
        provider_id: str,
        scope: str,
    ) -> bool:
        grant = self._grants.get((user_id, provider_id))
        if grant is None:
            return False
        if grant.expires_at and grant.expires_at <= self._now():
            return False
        return scope in grant.scopes

    def revoke(self, user_id: str, provider_id: str) -> None:
        self._grants.pop((user_id, provider_id), None)

    def request_action_approval(
        self,
        *,
        user_id: str,
        provider_id: str,
        action: str,
        arguments: Mapping[str, object],
        ttl_seconds: int = 300,
        one_time: bool = True,
    ) -> ActionApproval:
        now = self._now()
        approval = ActionApproval(
            approval_id=uuid.uuid4().hex,
            user_id=user_id,
            provider_id=provider_id,
            action=action,
            arguments_hash=self._arguments_hash(arguments),
            status="pending",
            one_time=one_time,
            expires_at=now + timedelta(seconds=ttl_seconds),
            created_at=now,
        )
        self._approvals[approval.approval_id] = approval
        return approval

    def approve_action(self, approval_id: str, user_id: str) -> ActionApproval:
        approval = self._approvals.get(approval_id)
        if approval is None:
            raise IntegrationError(
                "integration.approval_not_found",
                "Action approval not found",
            )
        if approval.user_id != user_id:
            raise IntegrationError(
                "integration.approval_principal_mismatch",
                "Action approval belongs to another user",
            )
        if approval.status != "pending":
            raise IntegrationError(
                "integration.approval_not_pending",
                "Action approval is no longer pending",
            )
        if approval.expires_at <= self._now():
            raise IntegrationError(
                "integration.approval_expired",
                "Action approval expired",
            )
        approved = ActionApproval(
            approval_id=approval.approval_id,
            user_id=approval.user_id,
            provider_id=approval.provider_id,
            action=approval.action,
            arguments_hash=approval.arguments_hash,
            status="approved",
            one_time=approval.one_time,
            expires_at=approval.expires_at,
            created_at=approval.created_at,
        )
        self._approvals[approval_id] = approved
        return approved

    def reject_action(self, approval_id: str, user_id: str) -> ActionApproval:
        approval = self._approvals.get(approval_id)
        if approval is None or approval.user_id != user_id:
            raise IntegrationError(
                "integration.approval_not_found",
                "Action approval not found",
            )
        rejected = ActionApproval(
            approval_id=approval.approval_id,
            user_id=approval.user_id,
            provider_id=approval.provider_id,
            action=approval.action,
            arguments_hash=approval.arguments_hash,
            status="rejected",
            one_time=approval.one_time,
            expires_at=approval.expires_at,
            created_at=approval.created_at,
        )
        self._approvals[approval_id] = rejected
        return rejected

    def check_action(
        self,
        *,
        approval_id: str,
        user_id: str,
        provider_id: str,
        action: str,
        arguments: Mapping[str, object],
    ) -> bool:
        approval = self._approvals.get(approval_id)
        if approval is None:
            return False
        if approval.status != "approved":
            return False
        if approval.expires_at <= self._now():
            return False
        allowed = (
            approval.user_id == user_id
            and approval.provider_id == provider_id
            and approval.action == action
            and approval.arguments_hash == self._arguments_hash(arguments)
        )
        if allowed and approval.one_time:
            consumed = ActionApproval(
                approval_id=approval.approval_id,
                user_id=approval.user_id,
                provider_id=approval.provider_id,
                action=approval.action,
                arguments_hash=approval.arguments_hash,
                status="consumed",
                one_time=approval.one_time,
                expires_at=approval.expires_at,
                created_at=approval.created_at,
            )
            self._approvals[approval_id] = consumed
        return allowed

    @staticmethod
    def _arguments_hash(arguments: Mapping[str, object]) -> str:
        payload = json.dumps(
            to_plain(arguments),
            sort_keys=True,
            separators=(",", ":"),
        )
        return hashlib.sha256(payload.encode()).hexdigest()
