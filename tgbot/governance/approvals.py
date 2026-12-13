"""Trusted, atomic Approval Manager."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import json
import sqlite3
import threading
import uuid
from pathlib import Path

from tgbot.domain.immutable import to_plain
from tgbot.governance.contracts import AuthorityState
from tgbot.integrations.models import ActionApproval


class ApprovalManager:
    def __init__(self, now=None, db_path=None):
        self._now = now or (lambda: datetime.now(timezone.utc))
        self._lock = threading.Lock()
        if db_path and str(db_path) != ":memory:":
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(
            str(db_path or ":memory:"),
            check_same_thread=False,
        )
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS approvals("
            "approval_id TEXT PRIMARY KEY,"
            "user_id TEXT NOT NULL,"
            "provider_id TEXT NOT NULL,"
            "action TEXT NOT NULL,"
            "arguments_hash TEXT NOT NULL,"
            "status TEXT NOT NULL,"
            "one_time INTEGER NOT NULL,"
            "expires_at TEXT NOT NULL,"
            "created_at TEXT NOT NULL,"
            "pending_context TEXT NOT NULL DEFAULT '{}')"
        )
        columns = {
            row[1]
            for row in self._db.execute("PRAGMA table_info(approvals)")
        }
        if "pending_context" not in columns:
            self._db.execute(
                "ALTER TABLE approvals ADD COLUMN pending_context "
                "TEXT NOT NULL DEFAULT '{}'"
            )
        self._db.commit()

    def create(
        self,
        *,
        user_id,
        action,
        arguments,
        ttl_seconds=300,
        one_time=True,
        context=None,
    ):
        now = self._now()
        payload = json.dumps(
            to_plain(arguments),
            sort_keys=True,
            separators=(",", ":"),
        )
        approval = ActionApproval(
            approval_id=uuid.uuid4().hex,
            user_id=user_id,
            provider_id="jarvis",
            action=action,
            arguments_hash=hashlib.sha256(payload.encode()).hexdigest(),
            status="pending",
            one_time=one_time,
            expires_at=now + timedelta(seconds=ttl_seconds),
            created_at=now,
        )
        with self._lock:
            self._db.execute(
                "INSERT INTO approvals("
                "approval_id,user_id,provider_id,action,arguments_hash,"
                "status,one_time,expires_at,created_at,pending_context"
                ") VALUES(?,?,?,?,?,?,?,?,?,?)",
                (
                    approval.approval_id,
                    approval.user_id,
                    approval.provider_id,
                    approval.action,
                    approval.arguments_hash,
                    approval.status,
                    int(approval.one_time),
                    approval.expires_at.isoformat(),
                    approval.created_at.isoformat(),
                    json.dumps(
                        to_plain(context or {}),
                        sort_keys=True,
                        separators=(",", ":"),
                    ),
                ),
            )
            self._db.commit()
        return approval

    def approve(self, approval_id, user_id):
        with self._lock:
            approval = self._get(approval_id)
            if approval is None or approval.user_id != user_id:
                return None
            if approval.status != "pending":
                return None
            if approval.expires_at <= self._now():
                return None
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
            self._db.execute(
                "UPDATE approvals SET status='approved' "
                "WHERE approval_id=?",
                (approval_id,),
            )
            self._db.commit()
            return approved

    def consume(
        self,
        approval_id,
        *,
        user_id,
        action,
        arguments,
    ):
        if not isinstance(approval_id, str) or not approval_id:
            return None
        payload = json.dumps(
            to_plain(arguments),
            sort_keys=True,
            separators=(",", ":"),
        )
        arguments_hash = hashlib.sha256(payload.encode()).hexdigest()
        with self._lock:
            approval = self._get(approval_id)
            if approval is None:
                return None
            if approval.status != "approved":
                return None
            if approval.expires_at <= self._now():
                return None
            if (
                approval.user_id != user_id
                or approval.action != action
                or approval.arguments_hash != arguments_hash
            ):
                return None
            if approval.one_time:
                cursor = self._db.execute(
                    "UPDATE approvals SET status='consumed' "
                    "WHERE approval_id=? AND status='approved'",
                    (approval_id,),
                )
                self._db.commit()
                if cursor.rowcount != 1:
                    return None
            return approval

    def list_pending(self, user_id=None):
        """Return pending, non-expired approvals (optionally per user)."""
        now = self._now()
        with self._lock:
            rows = self._db.execute(
                "SELECT approval_id,user_id,provider_id,action,"
                "arguments_hash,status,one_time,expires_at,created_at "
                "FROM approvals WHERE status='pending'"
            ).fetchall()
        result = []
        for row in rows:
            approval = ActionApproval(
                approval_id=row[0],
                user_id=row[1],
                provider_id=row[2],
                action=row[3],
                arguments_hash=row[4],
                status=row[5],
                one_time=bool(row[6]),
                expires_at=datetime.fromisoformat(row[7]),
                created_at=datetime.fromisoformat(row[8]),
            )
            if user_id is not None and approval.user_id != user_id:
                continue
            if approval.expires_at <= now:
                continue
            result.append(approval)
        return result

    def get(self, approval_id):
        return self._get(approval_id)

    def get_context(self, approval_id):
        """Return the stored pending execution context (dict) or {}."""
        row = self._db.execute(
            "SELECT pending_context FROM approvals WHERE approval_id=?",
            (approval_id,),
        ).fetchone()
        if row is None or not row[0]:
            return {}
        try:
            data = json.loads(row[0])
        except (TypeError, json.JSONDecodeError):
            return {}
        return data if isinstance(data, dict) else {}

    def list_pending_details(self, user_id=None):
        """Pending approvals as dicts including their pending context."""
        return [
            {
                "approval_id": a.approval_id,
                "action": a.action,
                "status": a.status,
                "expires_at": a.expires_at.isoformat(),
                "created_at": a.created_at.isoformat(),
                "context": self.get_context(a.approval_id),
            }
            for a in self.list_pending(user_id)
        ]

    def deny(self, approval_id, user_id):
        with self._lock:
            approval = self._get(approval_id)
            if approval is None or approval.user_id != user_id:
                return None
            if approval.status != "pending":
                return None
            self._db.execute(
                "UPDATE approvals SET status='denied' "
                "WHERE approval_id=?",
                (approval_id,),
            )
            self._db.commit()
            return ActionApproval(
                approval_id=approval.approval_id,
                user_id=approval.user_id,
                provider_id=approval.provider_id,
                action=approval.action,
                arguments_hash=approval.arguments_hash,
                status="denied",
                one_time=approval.one_time,
                expires_at=approval.expires_at,
                created_at=approval.created_at,
            )

    def _get(self, approval_id):
        row = self._db.execute(
            "SELECT approval_id,user_id,provider_id,action,"
            "arguments_hash,status,one_time,expires_at,created_at "
            "FROM approvals WHERE approval_id=?",
            (approval_id,),
        ).fetchone()
        if row is None:
            return None
        return ActionApproval(
            approval_id=row[0],
            user_id=row[1],
            provider_id=row[2],
            action=row[3],
            arguments_hash=row[4],
            status=row[5],
            one_time=bool(row[6]),
            expires_at=datetime.fromisoformat(row[7]),
            created_at=datetime.fromisoformat(row[8]),
        )

    def close(self):
        with self._lock:
            self._db.close()

    def __del__(self):
        try:
            self.close()
        except Exception:
            pass


from tgbot.config import GOVERNANCE_APPROVALS_PATH

APPROVAL_MANAGER = ApprovalManager(db_path=GOVERNANCE_APPROVALS_PATH)
