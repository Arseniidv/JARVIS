"""Запросы подтверждения: бот предлагает действие → юзер жмёт ✅/❌.

spec — что выполнить при подтверждении:
  {"type": "cleanup", "deep": bool}
  {"type": "shell", "cmd": [...], "cwd": str}
  {"type": "report", "which": "mem|disk|..."}
"""
from __future__ import annotations

import time
import uuid
import json
from tgbot.store import load_approvals, save_approvals
from tgbot.util import run

TTL = 3600  # заявка живёт час


def propose(token, chat_id, thread_id, question, spec):
    """Шлёт вопрос с inline-кнопками. Возвращает True если отправлено."""
    from tgbot.telegram import api, send_text
    items = load_approvals()
    # чистим протухшие
    items = {k: v for k, v in items.items() if time.time() - v["ts"] < TTL}
    aid = uuid.uuid4().hex[:8]
    items[aid] = {"ts": time.time(), "chat_id": chat_id,
                  "thread_id": thread_id, "question": question, "spec": spec}
    save_approvals(items)
    from tgbot import llm
    spoken = llm.jarvis_wrap("системный запрос подтверждения", question)
    markup = {"inline_keyboard": [[
        {"text": "✅ Да", "callback_data": f"appr:{aid}:y"},
        {"text": "❌ Нет", "callback_data": f"appr:{aid}:n"},
    ]]}
    send_text(token, chat_id, spoken, thread_id, markup)
    from tgbot import voicepack
    voicepack.play(token, chat_id, thread_id, "input.required", True)
    return True


def _execute(spec, state):
    t = spec.get("type")
    if t == "cleanup":
        from tgbot import system
        return system.cmd_cleanup(["deep"] if spec.get("deep") else [])
    if t == "report":
        from tgbot.jobs import run_action
        return run_action(f"report:{spec['which']}")
    if t == "shell":
        r = run(spec["cmd"], timeout=spec.get("timeout", 120),
                cwd=spec.get("cwd") or state.get("workdir"))
        out = (r.stdout + r.stderr).strip()
        return f"$ {' '.join(spec['cmd'])}\n{out[-3000:] or '(пусто)'} (exit {r.returncode})"
    if t == "governed_tool":
        # Approve first (marks the governance approval as approved),
        # then re-run the stored tool call — governance consumes the
        # approval atomically, so the action executes at most once.
        from tgbot import tools
        from tgbot.governance.approvals import APPROVAL_MANAGER
        state = state or {}
        approval_id = spec.get("approval_id")
        user_id = spec.get("user_id") or "legacy"
        if approval_id:
            approved = APPROVAL_MANAGER.approve(approval_id, user_id)
            if approved is None:
                return (
                    "⚠️ Подтверждение недействительно, просрочено "
                    "или уже использовано"
                )
        if spec.get("state_workdir") and "workdir" not in state:
            state["workdir"] = spec["state_workdir"]
        ctx = {
            "user_id": user_id,
            "chat_id": user_id,
            "state": state,
            "approval_id": approval_id,
        }
        return tools.run_tool(
            spec.get("name", ""), spec.get("args") or {}, ctx
        )
    return f"Неизвестный spec: {spec}"


def respond(token, cb, state):
    """Обрабатывает callback appr:<id>:<y|n>. True если это была наша кнопка."""
    from tgbot.telegram import api, send_text
    data = cb.get("data") or ""
    if not data.startswith("appr:"):
        return False
    try:
        _, aid, verdict = data.split(":", 2)
    except ValueError:
        return True
    msg = cb.get("message") or {}
    chat_id = (msg.get("chat") or {}).get("id")
    thread_id = msg.get("message_thread_id")
    try:
        api(token, "answerCallbackQuery", {"callback_query_id": cb["id"]}, timeout=10)
    except Exception:
        pass
    items = load_approvals()
    item = items.pop(aid, None)
    save_approvals(items)
    if not item:
        send_text(token, chat_id, "Заявка устарела или уже обработана", thread_id)
        return True
    if verdict != "y":
        send_text(token, chat_id, f"❌ Отменено: {item['question'][:200]}", thread_id)
        return True
    try:
        result = _execute(item["spec"], state)
    except Exception as e:
        result = f"⚠️ Ошибка выполнения: {e}"
    from tgbot import llm
    spoken = llm.jarvis_wrap(item["question"], result)
    send_text(token, chat_id,
              f"✅ {spoken}\n\n💡 Дальше: /disk — проверить результат, "
              f"/help — все команды", thread_id)
    return True
