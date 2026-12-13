"""Approval continuation — execute an approved action exactly once.

When a governed action requires approval, the requester stores a pending
context (tool, exact arguments, human description, reporting channel)
inside the ApprovalManager record. After the user approves — from
Telegram buttons or the Desktop/REST API — the stored action is executed
through the normal ``tools.run_tool`` → Governance pipeline, which
re-validates user, action and the exact-arguments hash and consumes the
approval atomically (single execution, expiry enforced).

The original command text is never re-interpreted: the stored arguments
are what gets executed.
"""
from __future__ import annotations

import json

from tgbot.governance.approvals import APPROVAL_MANAGER


def _summarize(result) -> str:
    """Compact human-readable outcome for chat/WS reporting."""
    if isinstance(result, str):
        try:
            result = json.loads(result)
        except (TypeError, json.JSONDecodeError):
            return result[:500]
    if isinstance(result, dict):
        status = result.get("status", "done")
        for key in ("app", "name", "path", "message", "detail"):
            if result.get(key):
                return f"{status}: {result[key]}"
        return f"{status}: {json.dumps(result, ensure_ascii=False)[:400]}"
    return str(result)[:500]


def try_execute_approved(approval_id, user_id, events=None):
    """Execute the stored action for an approved approval.

    Returns a result dict, or None when the approval has no executable
    context (e.g. approvals created manually via the API). Raises nothing
    for expected failure modes — they are reported in the result.
    """
    manager = APPROVAL_MANAGER
    approval = manager.get(approval_id)
    if approval is None or approval.user_id != str(user_id):
        return {"status": "invalid", "reason": "approval not found"}
    if approval.status == "denied":
        return {"status": "denied", "reason": "approval was denied"}
    if approval.status != "approved":
        return {"status": "not_approved", "reason": "approval is not approved"}
    from datetime import datetime, timezone

    if approval.expires_at <= datetime.now(timezone.utc):
        return {"status": "expired", "reason": "approval expired"}

    context = manager.get_context(approval_id) or {}
    tool = context.get("tool")
    if not tool:
        return None
    args = context.get("args") or {}

    from tgbot import tools

    describe = context.get("describe") or approval.action
    record_ctx = context.get("record") or {}
    ctx = {
        "chat_id": str(user_id),
        "user_id": str(user_id),
        "session_id": str(user_id),
        "approval_id": approval_id,
        "describe": describe,
        "channel": record_ctx.get("channel") or "",
        "conversation_id": record_ctx.get("conversation_id"),
    }
    if context.get("state_workdir"):
        ctx["state"] = {"workdir": context["state_workdir"]}
    raw = tools.run_tool(tool, args, ctx)
    try:
        parsed = json.loads(raw) if isinstance(raw, str) else raw
    except (TypeError, json.JSONDecodeError):
        parsed = raw

    blocked = (
        isinstance(parsed, dict)
        and parsed.get("status") == "blocked"
    )
    summary = (
        f"⛔ {describe}: отклонено governance "
        f"({parsed.get('reason', '')})"
        if blocked
        else f"✅ {describe}: {_summarize(parsed)}"
    )

    # Report back into the shared conversation store so the result is
    # visible on every channel (Telegram thread and Desktop share it).
    record = context.get("record") or {}
    try:
        from tgbot import conversations

        conversations.record_exchange(
            str(user_id),
            channel=record.get("channel") or "api",
            user_text=f"[approval {approval_id[:8]}] {describe}",
            assistant_text=summary,
            conversation_id=record.get("conversation_id"),
            metadata={"approval_id": approval_id, "governed": True},
        )
    except Exception:
        pass

    if events is not None:
        try:
            events.publish(
                str(user_id),
                "governance.approval.executed",
                {
                    "approval_id": approval_id,
                    "action": approval.action,
                    "status": "blocked" if blocked else "executed",
                    "summary": summary,
                },
            )
        except Exception:
            pass

    return {
        "status": "blocked" if blocked else "executed",
        "approval_id": approval_id,
        "action": approval.action,
        "summary": summary,
        "result": parsed,
    }
