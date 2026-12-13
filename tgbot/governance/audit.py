"""In-memory governance decision audit."""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import sqlite3
import uuid
from pathlib import Path

from tgbot.domain.immutable import to_plain
from tgbot.governance.contracts import (
    AuthorityState,
    GovernanceAuditEvent,
    GovernanceDecision,
)


class GovernanceAudit:
    def __init__(self, now=None, db_path=None):
        self._now = now or (lambda: datetime.now(timezone.utc))
        if db_path and str(db_path) != ":memory:":
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(
            str(db_path or ":memory:"),
            check_same_thread=False,
        )
        self._db.executescript(
            "CREATE TABLE IF NOT EXISTS governance_decisions("
            "audit_id TEXT PRIMARY KEY,"
            "request_id TEXT NOT NULL,"
            "user_id TEXT NOT NULL,"
            "tool_name TEXT NOT NULL,"
            "operation TEXT NOT NULL,"
            "arguments_hash TEXT NOT NULL,"
            "decision TEXT NOT NULL,"
            "authority_state TEXT NOT NULL,"
            "reason TEXT NOT NULL,"
            "created_at TEXT NOT NULL);"
            "CREATE TABLE IF NOT EXISTS governance_results("
            "audit_id TEXT PRIMARY KEY,"
            "request_id TEXT NOT NULL,"
            "decision TEXT NOT NULL,"
            "result_json TEXT,"
            "error_json TEXT,"
            "created_at TEXT NOT NULL);"
        )
        self._db.commit()

    def record(self, action, result) -> GovernanceAuditEvent:
        arguments = json.dumps(
            to_plain(action.arguments),
            sort_keys=True,
            separators=(",", ":"),
        )
        event = GovernanceAuditEvent(
            audit_id=uuid.uuid4().hex,
            request_id=action.request_id,
            user_id=action.user_id,
            tool_name=action.tool_name,
            operation=action.operation,
            arguments_hash=hashlib.sha256(arguments.encode()).hexdigest(),
            decision=result.decision,
            authority_state=result.authority.state,
            reason=result.reason,
            created_at=self._now(),
        )
        self._db.execute(
            "INSERT INTO governance_decisions("
            "audit_id,request_id,user_id,tool_name,operation,"
            "arguments_hash,decision,authority_state,reason,created_at"
            ") VALUES(?,?,?,?,?,?,?,?,?,?)",
            (
                event.audit_id,
                event.request_id,
                event.user_id,
                event.tool_name,
                event.operation,
                event.arguments_hash,
                event.decision.value,
                event.authority_state.value,
                event.reason,
                event.created_at.isoformat(),
            ),
        )
        self._db.commit()
        return event

    def list(self):
        rows = self._db.execute(
            "SELECT audit_id,request_id,user_id,tool_name,operation,"
            "arguments_hash,decision,authority_state,reason,created_at "
            "FROM governance_decisions ORDER BY created_at"
        ).fetchall()
        return tuple(
            GovernanceAuditEvent(
                audit_id=row[0],
                request_id=row[1],
                user_id=row[2],
                tool_name=row[3],
                operation=row[4],
                arguments_hash=row[5],
                decision=GovernanceDecision(row[6]),
                authority_state=AuthorityState(row[7]),
                reason=row[8],
                created_at=datetime.fromisoformat(row[9]),
            )
            for row in rows
        )

    def close(self):
        self._db.close()

    def record_result(self, action, decision, result, error=None):
        event = {
            "audit_id": uuid.uuid4().hex,
            "request_id": action.request_id,
            "decision": decision,
            "result": result,
            "error": error,
            "created_at": self._now().isoformat(),
        }
        self._db.execute(
            "INSERT INTO governance_results("
            "audit_id,request_id,decision,result_json,error_json,created_at"
            ") VALUES(?,?,?,?,?,?)",
            (
                event["audit_id"],
                event["request_id"],
                event["decision"],
                json.dumps(result, ensure_ascii=False)
                if result is not None else None,
                json.dumps(error, ensure_ascii=False)
                if error is not None else None,
                event["created_at"],
            ),
        )
        self._db.commit()
        return event


from tgbot.config import GOVERNANCE_AUDIT_PATH

GOVERNANCE_AUDIT = GovernanceAudit(db_path=GOVERNANCE_AUDIT_PATH)
