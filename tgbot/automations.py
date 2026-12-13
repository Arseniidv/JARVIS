"""Automation engine — trigger → conditions → actions rules.

Rules are stored in SQLite per user. Triggers: ``interval`` (every N
seconds), ``daily`` (HH:MM local), ``manual``. Conditions are a list of
``{field, op, value}`` checks evaluated against a small context
(``now``/``date``/``weekday``). Actions: ``message`` (recorded into the
user's conversation + WS event), ``notify`` (WS event only) and
``tool`` (delegated to an injected runner — governance still applies).

A daemon scheduler ticks inside the API process; manual runs go through
the same execution path. Every run is logged in ``automation_runs``.
"""
from __future__ import annotations

import json
import sqlite3
import threading
import time
import uuid
from datetime import datetime
from pathlib import Path

from tgbot.config import AUTOMATIONS_DB_PATH

_TICK_SECONDS = 15

_EVENT_SINK = None
_ACTION_RUNNER = None  # callable(user_id, tool, args) -> result dict


def set_event_sink(fn) -> None:
    global _EVENT_SINK
    _EVENT_SINK = fn


def set_action_runner(fn) -> None:
    """Inject the governed tool runner for ``tool`` actions."""
    global _ACTION_RUNNER
    _ACTION_RUNNER = fn


def _publish(user_id: str, event_type: str, data: dict) -> None:
    if _EVENT_SINK is None:
        return
    try:
        _EVENT_SINK(str(user_id), event_type, data)
    except Exception:
        pass


# ---------------------------------------------------------------------------
# Store
# ---------------------------------------------------------------------------

class AutomationStore:
    def __init__(self, db_path=None):
        path = str(db_path or AUTOMATIONS_DB_PATH)
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS automation_rules("
            "id TEXT PRIMARY KEY,"
            "user_id TEXT NOT NULL,"
            "name TEXT NOT NULL,"
            "enabled INTEGER NOT NULL DEFAULT 1,"
            "trigger_json TEXT NOT NULL,"
            "conditions_json TEXT NOT NULL DEFAULT '[]',"
            "actions_json TEXT NOT NULL,"
            "last_run REAL,"
            "run_count INTEGER NOT NULL DEFAULT 0,"
            "created_at REAL NOT NULL)"
        )
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS automation_runs("
            "id TEXT PRIMARY KEY,"
            "rule_id TEXT NOT NULL,"
            "user_id TEXT NOT NULL,"
            "triggered_by TEXT NOT NULL,"
            "status TEXT NOT NULL,"
            "detail TEXT,"
            "started_at REAL NOT NULL,"
            "finished_at REAL)"
        )
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS scheduler_leases("
            "name TEXT PRIMARY KEY,"
            "owner_id TEXT NOT NULL,"
            "lease_until REAL NOT NULL)"
        )
        self._migrate()
        self._db.commit()
        self._lease_owner = None

    def _migrate(self) -> None:
        cols = {r[1] for r in self._db.execute(
            "PRAGMA table_info(automation_rules)")}
        if "legacy_job_id" not in cols:
            self._db.execute(
                "ALTER TABLE automation_rules "
                "ADD COLUMN legacy_job_id TEXT")
        self._db.commit()

    def insert_rule(self, record: dict) -> None:
        self._db.execute(
            "INSERT INTO automation_rules(id,user_id,name,enabled,"
            "trigger_json,conditions_json,actions_json,last_run,"
            "run_count,created_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
            (record["id"], record["user_id"], record["name"],
             1 if record.get("enabled", True) else 0,
             json.dumps(record["trigger"], ensure_ascii=False),
             json.dumps(record.get("conditions") or [],
                        ensure_ascii=False),
             json.dumps(record["actions"], ensure_ascii=False),
             record.get("last_run"), record.get("run_count", 0),
             record["created_at"]),
        )
        self._db.commit()

    def _row_to_rule(self, row) -> dict:
        keys = ("id", "user_id", "name", "enabled", "trigger_json",
                "conditions_json", "actions_json", "last_run",
                "run_count", "created_at")
        data = dict(zip(keys, row))
        data["enabled"] = bool(data["enabled"])
        for key in ("trigger_json", "conditions_json", "actions_json"):
            try:
                data[key[:-5]] = json.loads(data.pop(key) or "[]")
            except (TypeError, ValueError):
                data[key[:-5]] = [] if "conditions" in key or \
                    "actions" in key else {}
        return data

    def get(self, rule_id: str):
        row = self._db.execute(
            "SELECT * FROM automation_rules WHERE id=?", (rule_id,)
        ).fetchone()
        return self._row_to_rule(row) if row else None

    def list(self, user_id: str):
        rows = self._db.execute(
            "SELECT * FROM automation_rules WHERE user_id=? "
            "ORDER BY created_at", (str(user_id),),
        ).fetchall()
        return [self._row_to_rule(r) for r in rows]

    def update(self, rule_id: str, fields: dict) -> None:
        mapping = {
            "name": "name", "enabled": "enabled",
            "trigger": "trigger_json", "conditions": "conditions_json",
            "actions": "actions_json", "last_run": "last_run",
            "run_count": "run_count", "legacy_job_id": "legacy_job_id",
        }
        sets, values = [], []
        for key, value in fields.items():
            col = mapping.get(key)
            if col is None:
                continue
            if key in ("trigger", "conditions", "actions"):
                value = json.dumps(value or ([] if key != "trigger"
                                             else {}),
                                   ensure_ascii=False)
            if key == "enabled":
                value = 1 if value else 0
            sets.append(f"{col}=?")
            values.append(value)
        if not sets:
            return
        values.append(rule_id)
        self._db.execute(
            f"UPDATE automation_rules SET {','.join(sets)} WHERE id=?",
            values,
        )
        self._db.commit()

    def delete(self, rule_id: str) -> None:
        self._db.execute(
            "DELETE FROM automation_runs WHERE rule_id=?", (rule_id,)
        )
        self._db.execute(
            "DELETE FROM automation_rules WHERE id=?", (rule_id,)
        )
        self._db.commit()

    def find_by_legacy_id(self, legacy_job_id: str):
        row = self._db.execute(
            "SELECT * FROM automation_rules WHERE legacy_job_id=?",
            (legacy_job_id,),
        ).fetchone()
        return self._row_to_rule(row) if row else None

    def claim_scheduled(self, rule_id: str, not_before: float) -> bool:
        """Atomically claim a scheduled fire by advancing last_run.

        Returns True iff this caller won the claim — prevents two
        scheduler instances (API workers, API+bot) from firing the
        same rule for the same schedule window.
        """
        cursor = self._db.execute(
            "UPDATE automation_rules SET last_run=? "
            "WHERE id=? AND enabled=1 "
            "AND (last_run IS NULL OR last_run < ?)",
            (time.time(), rule_id, not_before),
        )
        self._db.commit()
        return cursor.rowcount == 1

    def acquire_scheduler_lease(self, owner_id: str,
                                ttl_seconds: float) -> bool:
        """DB-backed scheduler leader lease. Only one process holds it;
        expiry makes failover automatic after a crash."""
        now = time.time()
        self._db.execute("BEGIN IMMEDIATE")
        try:
            row = self._db.execute(
                "SELECT lease_until FROM scheduler_leases "
                "WHERE name='primary'").fetchone()
            if (row is not None and row[0] > now
                    and self._lease_owner != owner_id):
                self._db.execute("ROLLBACK")
                return False
            self._db.execute(
                "INSERT OR REPLACE INTO scheduler_leases"
                "(name,owner_id,lease_until) VALUES('primary',?,?)",
                (owner_id, now + ttl_seconds))
            self._db.execute("COMMIT")
            self._lease_owner = owner_id
            return True
        except Exception:
            try:
                self._db.execute("ROLLBACK")
            except Exception:
                pass
            return False

    def add_run(self, record: dict) -> None:
        self._db.execute(
            "INSERT INTO automation_runs(id,rule_id,user_id,triggered_by,"
            "status,detail,started_at,finished_at) "
            "VALUES(?,?,?,?,?,?,?,?)",
            (record["id"], record["rule_id"], record["user_id"],
             record["triggered_by"], record["status"],
             record.get("detail"), record["started_at"],
             record.get("finished_at")),
        )
        self._db.commit()

    def runs(self, rule_id: str, limit: int = 20):
        rows = self._db.execute(
            "SELECT id,rule_id,user_id,triggered_by,status,detail,"
            "started_at,finished_at FROM automation_runs "
            "WHERE rule_id=? ORDER BY started_at DESC LIMIT ?",
            (rule_id, limit),
        ).fetchall()
        keys = ("id", "rule_id", "user_id", "triggered_by", "status",
                "detail", "started_at", "finished_at")
        return [dict(zip(keys, r)) for r in rows]


# ---------------------------------------------------------------------------
# Evaluation
# ---------------------------------------------------------------------------

def _context(now: datetime) -> dict:
    return {
        "now": now.strftime("%H:%M"),
        "date": now.strftime("%Y-%m-%d"),
        "weekday": now.weekday(),
        "timestamp": now.timestamp(),
    }


def _check_condition(cond: dict, ctx: dict) -> bool:
    field = str(cond.get("field", ""))
    op = str(cond.get("op", "eq"))
    expected = cond.get("value")
    actual = ctx.get(field)
    if actual is None:
        return False
    try:
        if op == "eq":
            return str(actual) == str(expected)
        if op == "ne":
            return str(actual) != str(expected)
        if op == "contains":
            return str(expected) in str(actual)
        if op == "gt":
            return float(actual) > float(expected)
        if op == "lt":
            return float(actual) < float(expected)
        if op == "between":
            lo, hi = (expected or [None, None])[:2]
            return lo is not None and hi is not None and \
                str(lo) <= str(actual) <= str(hi)
    except (TypeError, ValueError):
        return False
    return False


def _schedule_boundary(rule: dict, now: datetime) -> float:
    """The timestamp a scheduled rule became due — used as the atomic
    claim boundary so each schedule window fires at most once."""
    trigger = rule.get("trigger") or {}
    kind = trigger.get("type")
    last = rule.get("last_run") or 0
    if kind == "interval":
        seconds = int(trigger.get("seconds") or 0)
        return now.timestamp() - seconds
    if kind == "daily":
        hhmm = str(trigger.get("time", "09:00"))
        try:
            hh, mm = (int(p) for p in hhmm.split(":"))
        except ValueError:
            return last
        today_at = now.replace(hour=hh, minute=mm, second=0,
                               microsecond=0).timestamp()
        return today_at if today_at > last else last
    if kind == "once":
        return float(trigger.get("at") or 0)
    return last


def conditions_met(conditions: list, ctx: dict) -> bool:
    return all(_check_condition(c, ctx) for c in conditions or [])


def trigger_due(rule: dict, now: datetime) -> bool:
    trigger = rule.get("trigger") or {}
    kind = trigger.get("type", "manual")
    last = rule.get("last_run") or 0
    if kind == "interval":
        seconds = int(trigger.get("seconds") or 0)
        return seconds > 0 and now.timestamp() - last >= seconds
    if kind == "daily":
        hhmm = str(trigger.get("time", "09:00"))
        try:
            hh, mm = (int(p) for p in hhmm.split(":"))
        except ValueError:
            return False
        today_at = now.replace(hour=hh, minute=mm, second=0,
                               microsecond=0).timestamp()
        # Due if today's slot passed and we haven't run since it.
        return now.timestamp() >= today_at and last < today_at
    if kind == "once":
        at = float(trigger.get("at") or 0)
        return at > 0 and now.timestamp() >= at and last == 0
    return False


# ---------------------------------------------------------------------------
# Manager
# ---------------------------------------------------------------------------

class AutomationManager:
    def __init__(self, db_path=None, store=None):
        self._store = store or AutomationStore(db_path)
        self._lock = threading.Lock()
        self._scheduler_started = False
        self._lease_owner = None
        self._scheduler_owner_id = f"sched-{uuid.uuid4().hex[:12]}"

    # -- CRUD ---------------------------------------------------------------

    def create(self, *, user_id, name: str, trigger: dict,
               conditions: list | None, actions: list) -> dict:
        if not actions:
            raise ValueError("actions must not be empty")
        record = {
            "id": uuid.uuid4().hex,
            "user_id": str(user_id),
            "name": name or "automation",
            "enabled": True,
            "trigger": trigger or {"type": "manual"},
            "conditions": conditions or [],
            "actions": actions,
            "last_run": None,
            "run_count": 0,
            "created_at": time.time(),
        }
        with self._lock:
            self._store.insert_rule(record)
        return self._store.get(record["id"])

    def get(self, rule_id: str, user_id: str):
        rule = self._store.get(rule_id)
        if rule is None or rule["user_id"] != str(user_id):
            return None
        rule["runs"] = self._store.runs(rule_id, limit=10)
        return rule

    def list(self, user_id: str):
        return self._store.list(user_id)

    def update(self, rule_id: str, user_id: str, fields: dict):
        if self.get(rule_id, user_id) is None:
            return None
        allowed = {k: v for k, v in fields.items()
                   if k in ("name", "enabled", "trigger", "conditions",
                            "actions")}
        if "actions" in allowed and not allowed["actions"]:
            raise ValueError("actions must not be empty")
        with self._lock:
            self._store.update(rule_id, allowed)
        return self._store.get(rule_id)

    def delete(self, rule_id: str, user_id: str) -> bool:
        if self.get(rule_id, user_id) is None:
            return False
        with self._lock:
            self._store.delete(rule_id)
        return True

    # -- execution -----------------------------------------------------------

    def run(self, rule_id: str, user_id: str,
            triggered_by: str = "manual") -> dict | None:
        rule = self._store.get(rule_id)
        if rule is None or rule["user_id"] != str(user_id):
            return None
        now = datetime.now()
        ctx = _context(now)
        run_id = uuid.uuid4().hex
        started = time.time()

        if triggered_by == "schedule":
            # Atomic claim: only one scheduler instance fires this rule
            # for this schedule window. not_before = the schedule
            # boundary the rule was due for.
            boundary = _schedule_boundary(rule, now)
            if not self._store.claim_scheduled(rule_id, boundary):
                return {"run_id": run_id, "status": "skipped",
                        "reason": "already claimed"}
            rule = self._store.get(rule_id)

        if triggered_by != "manual" and rule.get("enabled") and \
                not conditions_met(rule.get("conditions"), ctx):
            return {"run_id": run_id, "status": "skipped",
                    "reason": "conditions not met"}

        _publish(rule["user_id"], "automation.started",
                 {"run_id": run_id, "rule_id": rule_id,
                  "name": rule["name"], "triggered_by": triggered_by})

        results = []
        status = "completed"
        detail = None
        try:
            for action in rule.get("actions") or []:
                results.append(self._execute_action(
                    rule["user_id"], action, ctx))
        except Exception as exc:
            status = "failed"
            detail = str(exc)[:500]

        finished = time.time()
        with self._lock:
            self._store.add_run({
                "id": run_id, "rule_id": rule_id,
                "user_id": rule["user_id"], "triggered_by": triggered_by,
                "status": status,
                "detail": json.dumps(results, ensure_ascii=False,
                                     default=str)[:2000] or detail,
                "started_at": started, "finished_at": finished,
            })
            self._store.update(rule_id, {
                "last_run": finished,
                "run_count": (rule.get("run_count") or 0) + 1,
                # One-shot rules disable themselves after firing.
                "enabled": False
                if (rule.get("trigger") or {}).get("type") == "once"
                else rule.get("enabled", True),
            })

        _publish(rule["user_id"],
                 f"automation.{'completed' if status == 'completed' else 'failed'}",
                 {"run_id": run_id, "rule_id": rule_id,
                  "name": rule["name"], "status": status,
                  "results": results})
        return {"run_id": run_id, "status": status, "results": results,
                "detail": detail}

    def _execute_action(self, user_id: str, action: dict,
                        ctx: dict) -> dict:
        kind = action.get("type", "message")
        if kind == "legacy_job":
            # Compatibility action: execute a legacy jobs.py action
            # string (say:/report:) and record the result.
            from tgbot import jobs as legacy_jobs

            try:
                text = legacy_jobs.run_action(str(action.get("action")))
            except Exception as exc:
                return {"type": kind, "status": "failed",
                        "reason": str(exc)[:200]}
            try:
                from tgbot import conversations

                conversations.record_exchange(
                    str(user_id),
                    channel="automation",
                    user_text="[scheduled job]",
                    assistant_text=str(text),
                    metadata={"automation": True,
                              "legacy_job": True},
                )
            except Exception as exc:
                return {"type": kind, "status": "failed",
                        "reason": str(exc)[:200]}
            _publish(user_id, "automation.message",
                     {"text": str(text)[:500]})
            return {"type": kind, "status": "recorded"}
        if kind == "tool":
            tool = action.get("tool")
            args = action.get("args") or {}
            if not tool or _ACTION_RUNNER is None:
                return {"type": kind, "status": "skipped",
                        "reason": "no tool runner"}
            result = _ACTION_RUNNER(str(user_id), tool, args)
            return {"type": kind, "tool": tool, "result": result}
        text = str(action.get("text") or "")
        for key, value in ctx.items():
            if isinstance(value, str):
                text = text.replace("{" + key + "}", value)
        if kind == "notify":
            _publish(user_id, "automation.notify",
                     {"text": text, "rule": action.get("rule")})
            return {"type": kind, "status": "sent"}
        # message: persist into the canonical conversation store.
        try:
            from tgbot import conversations

            conversations.record_exchange(
                str(user_id),
                channel="automation",
                user_text=f"[automation] {text}",
                assistant_text=None,
                metadata={"automation": True},
            )
        except Exception as exc:
            return {"type": kind, "status": "failed",
                    "reason": str(exc)[:200]}
        _publish(user_id, "automation.message", {"text": text})
        return {"type": kind, "status": "recorded"}

    # -- legacy jobs migration ----------------------------------------------

    @staticmethod
    def _legacy_trigger(job: dict) -> dict | None:
        kind = job.get("kind")
        if kind == "interval":
            every = int(job.get("every") or 0)
            return {"type": "interval", "seconds": every} if every else None
        if kind == "daily":
            return {"type": "daily", "time": str(job.get("time", "09:00"))}
        if kind == "once":
            at = float(job.get("at") or 0)
            return {"type": "once", "at": at} if at else None
        return None

    def migrate_legacy_jobs(self, jobs_path=None) -> dict:
        """Idempotently import tg_jobs.json entries as automation rules.

        Migrated jobs are marked ``migrated_to`` + disabled in the JSON
        (never deleted) so the legacy scheduler cannot double-fire them.
        Safe to run on every startup.
        """
        import json as _json

        from tgbot.config import JOBS_PATH
        from tgbot.store import load_jobs, save_jobs

        path = jobs_path or JOBS_PATH
        if jobs_path is None:
            jobs = load_jobs()
        else:
            jobs = _json.loads(Path(path).read_text())
        created = skipped = 0
        changed = False
        for job in jobs:
            if job.get("migrated_to"):
                skipped += 1
                continue
            existing = self._store.find_by_legacy_id(str(job.get("id")))
            if existing is not None:
                if not job.get("migrated_to"):
                    job["migrated_to"] = existing["id"]
                    job["enabled"] = False
                    changed = True
                skipped += 1
                continue
            trigger = self._legacy_trigger(job)
            if trigger is None:
                continue  # incompatible legacy kind — preserved untouched
            rule = self.create(
                user_id=str(job.get("chat_id") or "legacy"),
                name=f"legacy job {str(job.get('action', ''))[:40]}",
                trigger=trigger,
                conditions=[],
                actions=[{"type": "legacy_job",
                          "action": str(job.get("action", ""))}],
            )
            self._store.update(rule["id"], {
                "legacy_job_id": str(job.get("id")),
                "enabled": bool(job.get("enabled", True)),
                "last_run": job.get("last") or None,
            })
            job["migrated_to"] = rule["id"]
            job["enabled"] = False
            changed = True
            created += 1
        if changed:
            if jobs_path is None:
                save_jobs(jobs)
            else:
                Path(path).write_text(_json.dumps(jobs, indent=1))
        return {"created": created, "skipped": skipped}

    # -- scheduler -----------------------------------------------------------

    def tick(self, now: datetime | None = None) -> int:
        """Run due scheduled rules once. Returns number executed.

        Holds a DB-backed scheduler lease so only one process (API
        worker / bot) fires rules at a time; the lease expires
        automatically if the owner dies.
        """
        if not self._store.acquire_scheduler_lease(
                self._scheduler_owner_id, _TICK_SECONDS * 3):
            return 0
        now = now or datetime.now()
        fired = 0
        for rule in self._store.list_all_enabled():
            if not trigger_due(rule, now):
                continue
            try:
                self.run(rule["id"], rule["user_id"],
                         triggered_by="schedule")
                fired += 1
            except Exception:
                continue
        return fired

    def start_scheduler(self) -> None:
        if self._scheduler_started:
            return
        self._scheduler_started = True

        def loop():
            while True:
                try:
                    self.tick()
                except Exception:
                    pass
                time.sleep(_TICK_SECONDS)

        threading.Thread(target=loop, daemon=True,
                         name="automation-scheduler").start()


# list() is user-scoped; scheduler needs all enabled rules.
def _list_all_enabled(self):
    rows = self._db.execute(
        "SELECT * FROM automation_rules WHERE enabled=1"
    ).fetchall()
    return [self._row_to_rule(r) for r in rows]


AutomationStore.list_all_enabled = _list_all_enabled

AUTOMATIONS = AutomationManager()
