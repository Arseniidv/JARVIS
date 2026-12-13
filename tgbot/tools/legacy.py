from __future__ import annotations
import json
from datetime import datetime, timezone
from tgbot.domain.types import RiskLevel
from tgbot.governance import ActionRequest, ExecutionGovernance, GovernanceEngine

def tool_defs():
    return [
        {"type": "function", "function": {
            "name": "system_status",
            "description": "Состояние Mac: память, диск, топ CPU",
            "parameters": {"type": "object", "properties": {}}}},

        {"type": "function", "function": {
            "name": "set_reminder",
            "description": "Поставить напоминание или будильник в Telegram",
            "parameters": {"type": "object", "properties": {
                "text": {"type": "string", "description": "Текст напоминания"},
                "when": {"type": "string",
                         "description": "Когда: 30m, 2h, 18:30, завтра 9:00, в пятницу"}},
                "required": ["text", "when"]}}},

        {"type": "function", "function": {
            "name": "create_event",
            "description": "Создать событие в Apple Calendar",
            "parameters": {"type": "object", "properties": {
                "title": {"type": "string"},
                "when": {"type": "string",
                         "description": "завтра 15:00, через 2 часа, в пятницу"},
                "duration_minutes": {"type": "integer"}},
                "required": ["title", "when"]}}},

        {"type": "function", "function": {
            "name": "web_search",
            "description": "Поиск в интернете",
            "parameters": {"type": "object", "properties": {
                "query": {"type": "string"}}, "required": ["query"]}}},

        {"type": "function", "function": {
            "name": "remember",
            "description": "Запомнить факт о пользователе надолго",
            "parameters": {"type": "object", "properties": {
                "fact": {"type": "string"}}, "required": ["fact"]}}},

        {"type": "function", "function": {
            "name": "get_memory",
            "description": (
                "Прочитать долговременную память пользователя. "
                "Используй для ответов на вопросы о сохранённых фактах, "
                "предпочтениях, проектах и предыдущих договорённостях. "
                "Не используй remember для чтения памяти."
            ),
            "parameters": {
                "type": "object",
                "properties": {}
            }}},

        {"type": "function", "function": {
            "name": "forget",
            "description": "Забыть сохранённый факт по подстроке (all — всё)",
            "parameters": {"type": "object", "properties": {
                "match": {"type": "string"}}, "required": ["match"]}}},

        {"type": "function", "function": {
            "name": "get_weather",
            "description": "Погода",
            "parameters": {"type": "object", "properties": {}}}},

        {"type": "function", "function": {
            "name": "get_time",
            "description": "Текущее время и дата на Mac",
            "parameters": {"type": "object", "properties": {}}}},

        {"type": "function", "function": {
            "name": "run_git",
            "description": "Выполнить git-команду в рабочей папке Mac "
                           "(status, pull, push, commit -m, log, diff)",
            "parameters": {"type": "object", "properties": {
                "args": {"type": "string",
                         "description": "Аргументы git, например 'status' или 'commit -m msg'"}},
                "required": ["args"]}}},

        {"type": "function", "function": {
            "name": "find_file",
            "description": "Найти файл или папку на Mac по имени/части имени",
            "parameters": {"type": "object", "properties": {
                "query": {"type": "string",
                          "description": "Имя файла или ключевые слова"}},
                "required": ["query"]}}},

        {"type": "function", "function": {
            "name": "build_project",
            "description": "Собрать проект: Swift/Xcode, cargo, npm",
            "parameters": {"type": "object", "properties": {
                "path": {"type": "string",
                         "description": "Путь к проекту (опционально)"}}}}},

        {"type": "function", "function": {
            "name": "get_self_profile",
            "description": (
                "Получить достоверную информацию о собственной "
                "идентичности, архитектуре, окружении и возможностях JARVIS."
            ),
            "parameters": {
                "type": "object",
                "properties": {}
            }}},

        {"type": "function", "function": {
            "name": "get_self_model",
            "description": (
                "Получить единую актуальную модель JARVIS: идентичность, "
                "должностную инструкцию, возможности и диагностику."
            ),
            "parameters": {
                "type": "object",
                "properties": {}
            }}},

        {"type": "function", "function": {
            "name": "get_system_inspection",
            "description": (
                "Получить реальное состояние модулей JARVIS, "
                "конфигурации и доступности компонентов."
            ),
            "parameters": {
                "type": "object",
                "properties": {}
            }}},
    ] + _computer_tool_defs()


def _computer_tool_defs():
    from tgbot.computer.tools import computer_tool_defs
    return computer_tool_defs()
def _run_tool_legacy(name, args, ctx):
    try:
        args = args or {}
        if name.startswith("computer_"):
            from tgbot.computer.tools import run_computer_tool
            return run_computer_tool(name, args, ctx)
        if name == "system_status":
            from tgbot import system
            return system.cmd_mem() + "\n\n" + system.cmd_disk() + "\n\n" + system.cmd_top()
        if name == "set_reminder":
            from tgbot import remind
            due = remind.parse_due(str(args.get("when", "")))
            if not due:
                return "Не понял время — уточни у пользователя"
            return remind.add_reminder(ctx.get("chat_id"),
                                       ctx.get("thread_id"),
                                       str(args.get("text", "")), due)
        if name == "create_event":
            from tgbot import calendar
            dur = args.get("duration_minutes")
            when = str(args.get("when", ""))
            if dur:
                when += f" на {dur} минут"
            return calendar.cmd_event([f"{when} {args.get('title', 'Событие')}".strip()])
        if name == "web_search":
            from tgbot import web
            return web.cmd_search(str(args.get("query", "")).split())
        if name == "remember":
            from tgbot import memory
            return memory.add_fact(
                str(args.get("fact", "")),
                str(ctx.get("chat_id") or "legacy"),
            )
        if name == "get_memory":
            from tgbot import memory
            return memory.get_facts(str(ctx.get("chat_id") or "legacy"))
        
        if name == "forget":
            from tgbot import memory
            return memory.forget(
                str(args.get("match", "all")),
                str(ctx.get("chat_id") or "legacy"),
            )
        if name == "get_weather":
            from tgbot import web
            return web.cmd_weather()
        if name == "get_time":
            return datetime.now().strftime("%d.%m.%Y %H:%M:%S")
        if name == "run_git":
            from tgbot import dev
            return dev.cmd_git(str(args.get("args", "status")).split(),
                               ctx.get("state") or {})
        if name == "find_file":
            from tgbot import fs
            return fs.cmd_find([str(args.get("query", ""))],
                               ctx.get("state") or {})
        if name == "build_project":
            from tgbot import fs
            path = str(args.get("path") or "").strip()
            return fs.cmd_build(
                [path] if path else [],
                ctx.get("state") or {},
                cancel=ctx.get("cancel_token"),
            )
        if name == "get_self_profile":
            from tgbot.identity import get_self_profile
            from tgbot.charter import get_charter
            return json.dumps(
                {
                    "self_profile": get_self_profile(),
                    "operating_charter": get_charter(),
                },
                ensure_ascii=False,
                indent=2,
            )
        if name == "get_self_model":
            from tgbot.self_model import get_self_model
            return json.dumps(
                get_self_model(),
                ensure_ascii=False,
                indent=2,
            )
        if name == "get_system_inspection":
            from tgbot.inspector import get_system_inspection
            return json.dumps(
                get_system_inspection(),
                ensure_ascii=False,
                indent=2,
            )
        return f"Неизвестный инструмент: {name}"
    except Exception as e:
        return f"Ошибка инструмента {name}: {e}"


_TOOL_OPERATIONS = {
    "system_status": "read",
    "get_weather": "read",
    "get_time": "read",
    "web_search": "read",
    "find_file": "read",
    "get_self_profile": "read",
    "get_system_inspection": "read",
    "get_self_model": "read",
    "get_memory": "read",
    "set_reminder": "create",
    "create_event": "create",
    "remember": "write",
    "forget": "delete",
    "run_git": "execute",
    "build_project": "execute",
    "computer_find_application": "read",
    "computer_is_running": "read",
    "computer_list_processes": "read",
    "computer_launch_application": "launch",
    "computer_activate_application": "activate",
    "computer_terminate_application": "terminate",
    "computer_search_files": "read",
    "computer_open_file": "open",
    "computer_create_directory": "create",
    "computer_create_file": "create",
}


def _governance_action(name, args, ctx):
    operation = _TOOL_OPERATIONS.get(name, "unknown")
    return ActionRequest(
        request_id=str(ctx.get("request_id") or ctx.get("chat_id") or "legacy"),
        user_id=str(ctx.get("chat_id") or ctx.get("user_id") or "legacy"),
        session_id=str(ctx.get("session_id") or ctx.get("chat_id") or "legacy"),
        tool_name=name,
        operation=operation,
        arguments=args,
        source="llm_tool",
        created_at=datetime.now(timezone.utc),
    )


def run_tool(name, args, ctx):
    """Controlled execution entry point for every tool call."""
    args = args or {}
    ctx = ctx or {}
    from tgbot import executions
    from tgbot.governance.tool_policy import get_tool_policy

    policy = get_tool_policy(name)
    execution_id = executions.EXECUTIONS.begin(
        user_id=str(ctx.get("chat_id") or ctx.get("user_id") or "legacy"),
        tool_name=name,
        operation=policy.operation if policy else "",
        arguments=args,
        describe=ctx.get("describe") or "",
        channel=ctx.get("channel") or "",
        conversation_id=ctx.get("conversation_id"),
        approval_id=ctx.get("approval_id"),
    )
    action = _governance_action(name, args, ctx)
    engine = GovernanceEngine()
    execution = ExecutionGovernance(engine, _run_tool_legacy)
    # Cooperative cancellation: the token is persisted-request driven —
    # the process watcher sets it when another process (or this one)
    # records cancel_requested for this execution.
    token = executions.EXECUTIONS.cancel_token(execution_id)
    ctx = {**ctx, "cancel_token": token}
    try:
        outcome = execution.execute(
            action,
            ctx,
            approval=ctx.get("approval_id"),
        )
    except Exception as exc:
        executions.EXECUTIONS.finish(
            execution_id, {"status": "failed", "reason": str(exc)}
        )
        raise
    if token.fired and isinstance(outcome, dict):
        outcome = {**outcome, "cancelled": True}
    executions.EXECUTIONS.finish(execution_id, outcome)
    if outcome["status"] == "blocked":
        return json.dumps(outcome, ensure_ascii=False)
    return outcome["result"]
