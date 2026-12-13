"""Enumerations used by JARVIS domain models."""
from __future__ import annotations

from enum import Enum


class CoreStatus(str, Enum):
    COMPLETED = "completed"
    NEEDS_INPUT = "needs_input"
    REQUIRES_APPROVAL = "requires_approval"
    FAILED = "failed"
    CANCELLED = "cancelled"


class ToolStatus(str, Enum):
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    TIMED_OUT = "timed_out"
    CANCELLED = "cancelled"


class WorkflowState(str, Enum):
    RECEIVED = "received"
    INTERPRETING = "interpreting"
    PLANNING = "planning"
    EXECUTING = "executing"
    AWAITING_INPUT = "awaiting_input"
    AWAITING_APPROVAL = "awaiting_approval"
    RETRYING = "retrying"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class TaskState(str, Enum):
    CREATED = "created"
    SCHEDULED = "scheduled"
    READY = "ready"
    LEASED = "leased"
    RUNNING = "running"
    AWAITING_APPROVAL = "awaiting_approval"
    RETRYING = "retrying"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    EXPIRED = "expired"


class TaskKind(str, Enum):
    INTERVAL = "interval"
    DAILY = "daily"
    WEEKLY = "weekly"
    ONCE = "once"
    REMINDER = "reminder"
    ALERT = "alert"
    MONITOR = "monitor"
    AGENT = "agent"


class RiskLevel(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class ApprovalStatus(str, Enum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    EXPIRED = "expired"
    CANCELLED = "cancelled"


class MemoryScope(str, Enum):
    SESSION = "session"
    WORKING = "working"
    DURABLE = "durable"
    SEMANTIC = "semantic"
    AUDIT = "audit"


class MemoryKind(str, Enum):
    FACT = "fact"
    PREFERENCE = "preference"
    PROJECT = "project"
    GOAL = "goal"
    DECISION = "decision"
    EVENT = "event"
