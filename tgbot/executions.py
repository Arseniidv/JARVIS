"""Execution Lifecycle — unified record of every tool execution.

Tracks queued → running → terminal states for all ``run_tool`` calls,
with persistent SQLite storage, controlled transitions, cooperative
cancellation, restart recovery and realtime event publication.

This manager observes and records; it does not replace Governance
(decisions) or the executor (side effects).
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
import time
import uuid
from pathlib import Path

from tgbot.config import EXECUTIONS_DB_PATH

QUEUED = "queued"
RUNNING = "running"
COMPLETED = "completed"
FAILED = "failed"
BLOCKED = "blocked"
CANCEL_REQUESTED = "cancel_requested"
CANCELLED = "cancelled"
INTERRUPTED = "interrupted"

TERMINAL = {COMPLETED, FAILED, BLOCKED, CANCELLED, INTERRUPTED}

_TRANSITIONS = {
    QUEUED: {RUNNING, CANCELLED, INTERRUPTED},
    RUNNING: {COMPLETED, FAILED, BLOCKED, CANCEL_REQUESTED, CANCELLED,
              INTERRUPTED},
    CANCEL_REQUESTED: {CANCELLED, COMPLETED, FAILED, BLOCKED, INTERRUPTED},
    COMPLETED: set(),
    FAILED: set(),
    BLOCKED: set(),
    CANCELLED: set(),
    INTERRUPTED: set(),
}

_RESULT_PREVIEW = 2000
_ARGS_PREVIEW = 1000

# Process-instance heartbeats: a stale owner lease means the process is
# presumed dead and its in-flight executions may be recovered.
HEARTBEAT_INTERVAL = 10.0
OWNER_LEASE_SECONDS = 45.0
_CANCEL_WATCH_INTERVAL = 1.0


class CancelToken:
    """Cooperative cancellation signal shared with the executor."""

    def __init__(self):
        self._event = threading.Event()
        self.fired = False

    def set(self):
        self.fired = True
        self._event.set()

    def is_set(self):
        return self._event.is_set()


class ExecutionStore:
    """SQLite-backed execution records."""

    def __init__(self, db_path=None):
        path = str(db_path or EXECUTIONS_DB_PATH)
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS executions("
            "execution_id TEXT PRIMARY KEY,"
            "user_id TEXT NOT NULL,"
            "tool_name TEXT NOT NULL,"
            "operation TEXT NOT NULL,"
            "arguments_hash TEXT NOT NULL,"
            "arguments_preview TEXT NOT NULL,"
            "describe TEXT NOT NULL,"
            "channel TEXT NOT NULL,"
            "conversation_id TEXT,"
            "approval_id TEXT,"
            "status TEXT NOT NULL,"
            "result_summary TEXT,"
            "result_json TEXT,"
            "error TEXT,"
            "created_at REAL NOT NULL,"
            "started_at REAL,"
            "finished_at REAL)"
        )
        self._migrate()
        self._db.execute(
            "CREATE INDEX IF NOT EXISTS idx_executions_user "
            "ON executions(user_id,status)"
        )
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS process_instances("
            "instance_id TEXT PRIMARY KEY,"
            "process_type TEXT NOT NULL,"
            "pid INTEGER NOT NULL,"
            "started_at REAL NOT NULL,"
            "heartbeat_at REAL NOT NULL,"
            "status TEXT NOT NULL)"
        )
        self._db.commit()

    def _migrate(self) -> None:
        """Idempotent column additions for existing databases."""
        cols = {r[1] for r in self._db.execute(
            "PRAGMA table_info(executions)")}
        for col in ("owner_instance_id", "cancel_requested_at",
                    "cancel_requested_by", "cancel_reason"):
            if col not in cols:
                self._db.execute(
                    f"ALTER TABLE executions ADD COLUMN {col} "
                    + ("REAL" if col == "cancel_requested_at"
                       else "TEXT"))
        self._db.commit()

    def insert(self, record: dict) -> None:
        self._db.execute(
            "INSERT INTO executions("
            "execution_id,user_id,tool_name,operation,arguments_hash,"
            "arguments_preview,describe,channel,conversation_id,"
            "approval_id,status,result_summary,result_json,error,"
            "created_at,started_at,finished_at,owner_instance_id,"
            "cancel_requested_at,cancel_requested_by,cancel_reason"
            ") VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                record["execution_id"], record["user_id"],
                record["tool_name"], record["operation"],
                record["arguments_hash"], record["arguments_preview"],
                record["describe"], record["channel"],
                record["conversation_id"], record["approval_id"],
                record["status"], record.get("result_summary"),
                record.get("result_json"), record.get("error"),
                record["created_at"], record.get("started_at"),
                record.get("finished_at"), record.get("owner_instance_id"),
                record.get("cancel_requested_at"),
                record.get("cancel_requested_by"),
                record.get("cancel_reason"),
            ),
        )
        self._db.commit()

    def get(self, execution_id: str):
        row = self._db.execute(
            "SELECT * FROM executions WHERE execution_id=?",
            (execution_id,),
        ).fetchone()
        return _row_to_dict(row) if row else None

    def update(self, execution_id: str, fields: dict) -> None:
        allowed = {
            "status", "result_summary", "result_json", "error",
            "started_at", "finished_at", "cancel_requested_at",
            "cancel_requested_by", "cancel_reason",
        }
        sets = {k: v for k, v in fields.items() if k in allowed}
        if not sets:
            return
        sql = ",".join(f"{k}=?" for k in sets)
        self._db.execute(
            f"UPDATE executions SET {sql} WHERE execution_id=?",
            (*sets.values(), execution_id),
        )
        self._db.commit()

    def list(
        self,
        user_id: str,
        *,
        status: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ):
        query = "SELECT * FROM executions WHERE user_id=?"
        params = [str(user_id)]
        if status:
            query += " AND status=?"
            params.append(status)
        query += " ORDER BY created_at DESC LIMIT ? OFFSET ?"
        params += [int(limit), int(offset)]
        cols = _COLUMNS
        return [_row_to_dict(r, cols) for r in self._db.execute(query, params)]

    def nonterminal(self) -> list[dict]:
        rows = self._db.execute(
            "SELECT * FROM executions WHERE status IN (?,?,?)",
            (QUEUED, RUNNING, CANCEL_REQUESTED),
        ).fetchall()
        return [_row_to_dict(r, _COLUMNS) for r in rows]

    def interrupt_if_active(self, execution_id: str, finished_at: float,
                            error: str) -> bool:
        """Atomic guarded transition to interrupted. Returns True iff
        this call performed the transition (safe under races)."""
        cursor = self._db.execute(
            "UPDATE executions SET status=?, finished_at=?, error=? "
            "WHERE execution_id=? AND status IN (?,?,?)",
            (INTERRUPTED, finished_at, error,
             execution_id, QUEUED, RUNNING, CANCEL_REQUESTED),
        )
        self._db.commit()
        return cursor.rowcount == 1

    def request_cancel_persist(self, execution_id: str, *,
                               requested_by: str, reason: str) -> bool:
        """Atomically move running → cancel_requested. Returns True iff
        this call won the transition."""
        cursor = self._db.execute(
            "UPDATE executions SET status=?, cancel_requested_at=?, "
            "cancel_requested_by=?, cancel_reason=? "
            "WHERE execution_id=? AND status=?",
            (CANCEL_REQUESTED, time.time(), str(requested_by),
             reason, execution_id, RUNNING),
        )
        self._db.commit()
        return cursor.rowcount == 1

    def cancel_requested_for_owner(self, owner_instance_id: str
                                   ) -> list[dict]:
        rows = self._db.execute(
            "SELECT * FROM executions WHERE owner_instance_id=? "
            "AND status=?",
            (owner_instance_id, CANCEL_REQUESTED),
        ).fetchall()
        return [_row_to_dict(r, _COLUMNS) for r in rows]

    # -- process instances ----------------------------------------------------

    def upsert_instance(self, record: dict) -> None:
        self._db.execute(
            "INSERT OR REPLACE INTO process_instances("
            "instance_id,process_type,pid,started_at,heartbeat_at,"
            "status) VALUES(?,?,?,?,?,?)",
            (record["instance_id"], record["process_type"],
             record["pid"], record["started_at"],
             record["heartbeat_at"], record["status"]),
        )
        self._db.commit()

    def heartbeat_instance(self, instance_id: str) -> None:
        self._db.execute(
            "UPDATE process_instances SET heartbeat_at=? "
            "WHERE instance_id=? AND status='alive'",
            (time.time(), instance_id),
        )
        self._db.commit()

    def get_instance(self, instance_id: str):
        row = self._db.execute(
            "SELECT * FROM process_instances WHERE instance_id=?",
            (instance_id,),
        ).fetchone()
        if row is None:
            return None
        keys = ("instance_id", "process_type", "pid", "started_at",
                "heartbeat_at", "status")
        return dict(zip(keys, row))

    def stop_instance(self, instance_id: str) -> None:
        self._db.execute(
            "UPDATE process_instances SET status='stopped', "
            "heartbeat_at=? WHERE instance_id=?",
            (time.time(), instance_id),
        )
        self._db.commit()

    def instance_alive(self, instance_id: str, now: float,
                       lease_seconds: float) -> bool:
        row = self.get_instance(instance_id)
        return bool(
            row
            and row["status"] == "alive"
            and now - row["heartbeat_at"] < lease_seconds
        )

    def close(self):
        self._db.close()


_COLUMNS = (
    "execution_id", "user_id", "tool_name", "operation",
    "arguments_hash", "arguments_preview", "describe", "channel",
    "conversation_id", "approval_id", "status", "result_summary",
    "result_json", "error", "created_at", "started_at", "finished_at",
    "owner_instance_id", "cancel_requested_at",
    "cancel_requested_by", "cancel_reason",
)


def _row_to_dict(row, cols=_COLUMNS) -> dict:
    data = dict(zip(cols, row))
    return data


# ---------------------------------------------------------------------------
# Event publishing — wired to the API EventBus via set_event_sink().
# ---------------------------------------------------------------------------

_event_sink = None


def set_event_sink(fn) -> None:
    """Register fn(user_id, event_type, data) for realtime events."""
    global _event_sink
    _event_sink = fn


def _publish(user_id, event_type, data) -> None:
    if _event_sink is None:
        return
    try:
        _event_sink(str(user_id), event_type, data)
    except Exception:
        pass


def _event(execution, event_type, extra=None):
    data = {
        "execution_id": execution["execution_id"],
        "tool_name": execution["tool_name"],
        "status": execution["status"],
        "describe": execution["describe"],
        "approval_id": execution["approval_id"],
        "conversation_id": execution["conversation_id"],
    }
    if extra:
        data.update(extra)
    _publish(execution["user_id"], event_type, data)


# ---------------------------------------------------------------------------
# Manager
# ---------------------------------------------------------------------------

class ExecutionManager:
    def __init__(self, db_path=None, store=None):
        self._store = store or ExecutionStore(db_path)
        self._lock = threading.Lock()
        # Cooperative cancellation: hooks and tokens are process-local;
        # the persisted cancel_requested status is the cross-process
        # channel picked up by the owner's watcher thread.
        self._cancel_hooks: dict[str, object] = {}
        self._cancel_tokens: dict[str, CancelToken] = {}
        self._instance_id: str | None = None
        self._process_registered = False
        self._heartbeat_stop = threading.Event()
        self._watch_stop = threading.Event()

    # -- process identity ----------------------------------------------------

    def register_process(self, process_type: str,
                         *, pid: int | None = None) -> str:
        """Register this process instance and start heartbeat + the
        cross-process cancellation watcher. Idempotent."""
        if self._process_registered and self._instance_id:
            return self._instance_id
        import os

        instance_id = uuid.uuid4().hex
        now = time.time()
        self._store.upsert_instance({
            "instance_id": instance_id,
            "process_type": process_type,
            "pid": pid if pid is not None else os.getpid(),
            "started_at": now,
            "heartbeat_at": now,
            "status": "alive",
        })
        self._instance_id = instance_id
        self._process_registered = True
        self._heartbeat_stop.clear()
        self._watch_stop.clear()
        threading.Thread(
            target=self._heartbeat_loop, daemon=True,
            name="exec-heartbeat",
        ).start()
        threading.Thread(
            target=self._cancel_watch_loop, daemon=True,
            name="exec-cancel-watch",
        ).start()
        return instance_id

    @property
    def instance_id(self) -> str | None:
        return self._instance_id

    def _heartbeat_loop(self) -> None:
        while not self._heartbeat_stop.wait(HEARTBEAT_INTERVAL):
            try:
                self._store.heartbeat_instance(self._instance_id)
            except Exception:
                pass

    def _cancel_watch_loop(self) -> None:
        """Pick up cancel requests persisted by OTHER processes and
        signal this process's local tokens/hooks."""
        while not self._watch_stop.wait(_CANCEL_WATCH_INTERVAL):
            try:
                if not self._instance_id:
                    continue
                for record in self._store.cancel_requested_for_owner(
                        self._instance_id):
                    self._signal_cancel(record["execution_id"])
            except Exception:
                pass

    def _signal_cancel(self, execution_id: str) -> None:
        token = self._cancel_tokens.get(execution_id)
        if token is not None:
            token.set()
        hook = self._cancel_hooks.get(execution_id)
        if hook is not None:
            try:
                hook()
            except Exception:
                pass

    def cancel_token(self, execution_id: str) -> CancelToken:
        """Token the executor polls at safe points."""
        token = CancelToken()
        with self._lock:
            self._cancel_tokens[execution_id] = token
        return token

    def recover(self, *, lease_seconds: float = OWNER_LEASE_SECONDS
                ) -> int:
        """Cross-process restart recovery.

        Only executions whose owner instance is confirmed dead (missing
        row, stopped status, or stale heartbeat beyond the lease) are
        moved to ``interrupted``. Active owners are never touched, and
        the guarded UPDATE makes concurrent recovery idempotent.
        """
        now = time.time()
        interrupted = 0
        for record in self._store.nonterminal():
            owner = record.get("owner_instance_id")
            alive = bool(owner) and self._store.instance_alive(
                owner, now, lease_seconds)
            if alive:
                continue
            reason = (
                f"owner process {owner or 'unregistered'} is not alive"
            )
            if self._store.interrupt_if_active(
                    record["execution_id"], now, reason):
                interrupted += 1
                _event({**record, "status": INTERRUPTED,
                        "error": reason},
                       "execution.interrupted",
                       {"reason": reason})
        return interrupted

    # -- lifecycle ---------------------------------------------------------

    def begin(
        self,
        *,
        user_id,
        tool_name,
        operation="",
        arguments=None,
        describe="",
        channel="",
        conversation_id=None,
        approval_id=None,
    ) -> str:
        if not self._process_registered:
            # Lazy registration keeps library/test usage working while
            # still giving every execution a recoverable owner.
            self.register_process("unknown")
        now = time.time()
        execution_id = uuid.uuid4().hex
        args_json = json.dumps(arguments or {}, ensure_ascii=False,
                               default=str)
        record = {
            "execution_id": execution_id,
            "user_id": str(user_id),
            "tool_name": tool_name,
            "operation": operation,
            "arguments_hash": hashlib.sha256(
                args_json.encode()
            ).hexdigest(),
            "arguments_preview": args_json[:_ARGS_PREVIEW],
            "describe": describe or f"{tool_name}.{operation}".rstrip("."),
            "channel": channel or "",
            "conversation_id": conversation_id,
            "approval_id": approval_id,
            "status": RUNNING,
            "created_at": now,
            "started_at": now,
            "owner_instance_id": self._instance_id,
        }
        with self._lock:
            self._store.insert(record)
        _event(record, "execution.started")
        return execution_id

    def finish(self, execution_id: str, outcome: dict) -> None:
        """Record the outcome of a finished run_tool call."""
        with self._lock:
            record = self._store.get(execution_id)
            if record is None or record["status"] in TERMINAL:
                return
            status = outcome.get("status", "failed")
            mapping = {
                "executed": COMPLETED,
                "blocked": BLOCKED,
                "failed": FAILED,
                "cancelled": CANCELLED,
            }
            new_status = mapping.get(status, FAILED)
            # Cooperative cancellation outcomes:
            # - token fired → the executor aborted at a safe point;
            #   cancelled is honest.
            # - cancel requested but the operation still completed →
            #   completed wins; the request is recorded, not faked.
            token_fired = bool(outcome.get("cancelled"))
            if token_fired and new_status == COMPLETED:
                new_status = CANCELLED
            elif (record["status"] == CANCEL_REQUESTED
                    and new_status == COMPLETED
                    and not token_fired):
                error_note = (
                    f"cancel requested by "
                    f"{record.get('cancel_requested_by') or 'user'} "
                    "but operation completed"
                )
                self._transition(record, COMPLETED, {
                    "result_summary": _summarize(
                        outcome.get("result")),
                    "result_json": _json_preview(outcome.get("result")),
                    "error": error_note,
                    "finished_at": time.time(),
                })
                _event(record, "execution.completed",
                       {"result_summary": record.get("result_summary"),
                        "error": error_note})
                return
            result = outcome.get("result")
            summary = _summarize(result) if result is not None else None
            error = outcome.get("reason") or outcome.get("error")
            if new_status == FAILED and error is None:
                error = outcome.get("detail")
            if new_status == CANCELLED and error is None:
                error = (
                    f"cancelled by "
                    f"{record.get('cancel_requested_by') or 'user'}"
                    + (f": {record['cancel_reason']}"
                       if record.get("cancel_reason") else "")
                )
            self._transition(record, new_status, {
                "result_summary": summary,
                "result_json": _json_preview(result),
                "error": str(error)[:_RESULT_PREVIEW] if error else None,
                "finished_at": time.time(),
            })
            _event(record, _event_name(new_status), {
                "result_summary": summary,
                "error": record.get("error"),
            })

    def progress(self, execution_id: str, data: dict | None = None) -> None:
        """Emit a progress update for a non-terminal execution."""
        record = self._store.get(execution_id)
        if record is None or record["status"] in TERMINAL:
            return
        _event(record, "execution.progress", data or {})

    def _transition(self, record, new_status, fields):
        current = record["status"]
        if new_status not in _TRANSITIONS.get(current, set()):
            # Honest fallback: unexpected transition is recorded as-is
            # only for terminal states; otherwise keep current status.
            if new_status not in TERMINAL:
                return
        self._store.update(record["execution_id"],
                           {**fields, "status": new_status})
        record["status"] = new_status
        record.update(fields)

    # -- queries ------------------------------------------------------------

    def get(self, execution_id: str):
        return self._store.get(execution_id)

    def list(self, user_id, *, status=None, limit=50, offset=0):
        return self._store.list(
            user_id, status=status, limit=limit, offset=offset
        )

    # -- cancellation ---------------------------------------------------------

    def register_cancel_hook(self, execution_id: str, hook) -> None:
        """Register a cooperative cancel callback for a running execution."""
        with self._lock:
            self._cancel_hooks[execution_id] = hook

    def _tool_cancellable(self, tool_name: str) -> bool:
        try:
            from tgbot.governance.tool_policy import get_tool_policy

            policy = get_tool_policy(tool_name)
            return bool(policy and getattr(policy, "cancellable", False))
        except Exception:
            return False

    def request_cancel(self, execution_id: str, user_id: str, *,
                       reason: str = "user request") -> dict:
        """Request cancellation — persisted first, signalled second.

        The request is written to the shared store so the OWNING
        process (which may differ from the one serving this API call)
        observes it via its watcher and stops the executor at a safe
        point. ``cancelled`` is only reported by ``finish`` after the
        executor actually stopped; unsupported operations keep running
        and honestly report ``unsupported``.
        """
        with self._lock:
            record = self._store.get(execution_id)
            if record is None or record["user_id"] != str(user_id):
                return {"status": "invalid", "reason": "not found"}
            status = record["status"]
            if status in TERMINAL:
                return {"status": "already_finished",
                        "execution_status": status}
            if status == QUEUED:
                _event(record, "execution.cancel_requested")
                self._transition(record, CANCELLED, {
                    "finished_at": time.time(),
                    "cancel_requested_by": str(user_id),
                    "cancel_reason": reason,
                })
                _event(record, "execution.cancelled")
                return {"status": "cancelled"}
            if status == CANCEL_REQUESTED:
                return {"status": "cancel_requested"}
            # RUNNING: cancellation must be explicitly supported by the
            # tool policy, a registered hook, or a live cancel token.
            supported = (
                self._tool_cancellable(record["tool_name"])
                or execution_id in self._cancel_hooks
                or execution_id in self._cancel_tokens
            )
            if not supported:
                return {
                    "status": "unsupported",
                    "reason": "operation does not support cancellation",
                    "execution_status": status,
                }
            won = self._store.request_cancel_persist(
                execution_id, requested_by=user_id, reason=reason,
            )
            if not won:
                fresh = self._store.get(execution_id)
                return {"status": fresh["status"],
                        "execution_status": fresh["status"]}
            record = self._store.get(execution_id)
            _event(record, "execution.cancel_requested")
            # Fast path: signal locally-registered token/hook now; the
            # owner watcher covers the cross-process case.
            self._signal_cancel(execution_id)
            return {"status": "cancel_requested"}

    def close(self):
        self._heartbeat_stop.set()
        self._watch_stop.set()
        if self._instance_id:
            try:
                self._store.stop_instance(self._instance_id)
            except Exception:
                pass
        self._store.close()


def _summarize(result) -> str:
    if isinstance(result, str):
        return result[:500]
    if isinstance(result, dict):
        for key in ("message", "detail", "app", "name", "path", "status"):
            if result.get(key) is not None:
                return str(result[key])[:500]
    return str(result)[:500]


def _json_preview(result) -> str | None:
    if result is None:
        return None
    try:
        return json.dumps(result, ensure_ascii=False, default=str)[
            :_RESULT_PREVIEW
        ]
    except (TypeError, ValueError):
        return str(result)[:_RESULT_PREVIEW]


def _event_name(status: str) -> str:
    return {
        COMPLETED: "execution.completed",
        FAILED: "execution.failed",
        BLOCKED: "execution.blocked",
        CANCELLED: "execution.cancelled",
        INTERRUPTED: "execution.interrupted",
    }.get(status, "execution.failed")


EXECUTIONS = ExecutionManager()
