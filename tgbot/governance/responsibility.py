"""Responsibility Monitor for existing jobs/tasks."""
from __future__ import annotations

from datetime import datetime, timezone


class ResponsibilityMonitor:
    def __init__(self, load_jobs=None, now=None):
        from tgbot.store import load_jobs as load_jobs_from_store

        self._load_jobs = load_jobs or load_jobs_from_store
        self._now = now or (lambda: datetime.now(timezone.utc))
        self._violations = []

    def inspect(self):
        now = self._now()
        now_ts = now.timestamp()
        violations = []
        for job in self._load_jobs():
            if job.get("enabled", True) and job.get("kind") == "once":
                at = job.get("at")
                if at and at < now_ts and not job.get("completed", False):
                    violations.append({
                        "code": "task.overdue",
                        "task_id": job.get("id"),
                        "message": "Однократная задача просрочена",
                    })
            if job.get("last_error"):
                violations.append({
                    "code": "task.error",
                    "task_id": job.get("id"),
                    "message": job["last_error"],
                })
        self._violations = violations
        return {
            "checked_at": now.isoformat(),
            "status": "degraded" if violations else "healthy",
            "violations": tuple(violations),
        }
