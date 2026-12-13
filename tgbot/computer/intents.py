"""Deterministic natural-language intents for computer control.

These run before the generic file/LLM fallbacks in ``intents.natural_dispatch``
so phrases like «запусти Telegram» or «открой Spotify» reach the Computer
Control service even when no LLM key is configured. Execution still goes
through ``tools.run_tool`` → Governance → audit.
"""

from __future__ import annotations

import json
import re

_LAUNCH_RE = re.compile(
    r"^(?:"
    r"(?:запусти|запустить|стартуй|стартануть|включи|включить|открой|"
    r"open|launch|run|start)"
    r"[\s,]+"
    r"|"
    r"(?:запуск|открытие|старт)\s+(?:игры|приложения|программы)?\s*"
    r")"
    r"(.+)$",
    re.IGNORECASE,
)

_QUIT_RE = re.compile(
    r"^(?:закрой|закрыть|заверши|завершить|выруби|выключи|kill|quit|"
    r"terminate|stop)\s+(.+)$",
    re.IGNORECASE,
)

_CREATE_DIR_RE = re.compile(
    r"^(?:создай|создать|mkdir|новая папка|новую папку)\s+"
    r"(?:папку|папка|директорию|директория|каталог|каталога|folder|"
    r"directory)\s+(.+)$",
    re.IGNORECASE,
)

_CREATE_FILE_RE = re.compile(
    r"^(?:создай|создать|сделай|напиши)\s+"
    r"(?:файл|файла|file|текстовый файл)\s+(.+)$",
    re.IGNORECASE,
)

_OPEN_FILE_RE = re.compile(
    r"^(?:открой|открыть|покажи в приложении|open)\s+"
    r"(?:файл|файла|папку|папка|директорию|документ|документа|file|"
    r"folder|document)\s+(.+)$",
    re.IGNORECASE,
)

_FIND_FILE_RE = re.compile(
    r"^(?:найди|найти|поищи|search|find)\s+"
    r"(?:файл|файла|папку|папка|директорию|документ|документа)\s+"
    r"(.+)$",
    re.IGNORECASE,
)

_ACTIVATE_RE = re.compile(
    r"^(?:переключись на|переключись в|активируй|activate|switch to|"
    r"focus)\s+(.+)$",
    re.IGNORECASE,
)

# Requests that mention files/paths must NOT be treated as app launches.
_FILE_HINT_RE = re.compile(
    r"\.(pdf|docx?|xlsx?|pptx?|zip|rar|png|jpe?g|swift|py|rs|txt|md|json|"
    r"ya?ml|mp[34]|mov|dmg|pkg|app)\b|файл|папк|директор|проводник|"
    r"finder|~/|/Users/|/Volumes/|/tmp/",
    re.IGNORECASE,
)


def try_computer_intent(text: str, ctx: dict) -> str | None:
    """Handle computer-control requests (apps, processes, files).

    Returns a reply string when the request was handled, otherwise None so
    normal dispatch continues. Mutating tools still pass through
    ``tools.run_tool`` → Governance; approval-required results produce a
    confirmation request instead of executing.
    """
    low = text.strip().lower()
    if low.startswith("/"):
        return None

    # Process termination first — «закрой X» must not hit the launch regex.
    match = _QUIT_RE.match(low)
    if match:
        return _quit(match.group(1).strip(), ctx)

    # File-system intents carry explicit file/folder keywords so they can
    # be told apart from application launches.
    match = _CREATE_DIR_RE.match(low)
    if match:
        return _create_directory(match.group(1).strip(), ctx)
    match = _CREATE_FILE_RE.match(low)
    if match:
        return _create_file(match.group(1).strip(), ctx)
    match = _OPEN_FILE_RE.match(low)
    if match:
        return _open_file(match.group(1).strip(), ctx)
    match = _FIND_FILE_RE.match(low)
    if match:
        return _find_file(match.group(1).strip(), ctx)

    match = _ACTIVATE_RE.match(low)
    if match:
        query = _clean(match.group(1))
        if query:
            return _governed(
                "computer_activate_application",
                {"name": query},
                ctx,
                f"переключиться на «{query}»",
                _format_activate,
            )

    match = _LAUNCH_RE.match(low)
    if not match:
        return None
    query = _clean(match.group(1))
    if not query or _FILE_HINT_RE.search(query):
        return None
    # «открой браузер» / «запусти игру» без конкретики — уточнение через
    # find, а не launch со случайным кандидатом.
    if _is_vague(query):
        return _handle_vague(query, ctx)
    return _launch(query, ctx)


def _clean(query: str) -> str:
    query = query.strip().strip('"\'«»').rstrip(".!?")
    return re.sub(r"^мне\s+", "", query)


def _user_id(ctx: dict) -> str:
    "# Same identity the governance ActionRequest will compute."""
    return str(ctx.get("chat_id") or ctx.get("user_id") or "legacy")


def _parse(raw):
    try:
        result = json.loads(raw) if isinstance(raw, str) else raw
    except (TypeError, json.JSONDecodeError):
        return None
    return result if isinstance(result, dict) else None


def _request_approval(tool: str, args: dict, ctx: dict, describe: str) -> str:
    """Create a governance approval and offer Telegram buttons when the
    request came from the owner's Telegram chat."""
    from tgbot.governance.approvals import APPROVAL_MANAGER
    from tgbot.governance.tool_policy import get_tool_policy

    policy = get_tool_policy(tool)
    operation = policy.operation if policy else "execute"
    user_id = _user_id(ctx)
    approval = APPROVAL_MANAGER.create(
        user_id=user_id,
        action=f"{tool}.{operation}",
        arguments=args,
        ttl_seconds=600,
        context={
            "tool": tool,
            "args": args,
            "describe": describe,
            "state_workdir": (ctx.get("state") or {}).get("workdir"),
            "record": {
                "channel": ctx.get("channel") or "api",
                "conversation_id": ctx.get("conversation_id"),
            },
        },
    )
    proposed = _propose_telegram(tool, args, approval, ctx, describe)
    where = "кнопка подтверждения отправлена в Telegram" if proposed else (
        "подтвердите в разделе «Разрешения» приложения JARVIS — "
        "действие выполнится автоматически"
    )
    return (
        f"🔐 Действие требует подтверждения: {describe}\n"
        f"{where} (approval {approval.approval_id[:8]}, "
        "действует 10 минут)."
    )


def _propose_telegram(tool, args, approval, ctx, describe) -> bool:
    """Best-effort inline-button proposal via the legacy approvals store.
    Only fires when the ctx chat is the configured Telegram owner chat."""
    try:
        import os
        from tgbot import approvals as tg_approvals
        from tgbot.config import read_env_file

        token = os.environ.get("TELEGRAM_BOT_TOKEN") or (
            read_env_file().get("TELEGRAM_BOT_TOKEN")
        )
        owner_chat = os.environ.get("TELEGRAM_CHAT_ID") or (
            read_env_file().get("TELEGRAM_CHAT_ID")
        )
        chat_id = ctx.get("chat_id")
        if not token or not owner_chat or str(chat_id) != str(owner_chat):
            return False
        state = ctx.get("state") or {}
        tg_approvals.propose(
            token,
            int(chat_id),
            ctx.get("thread_id"),
            f"JARVIS хочет: {describe}",
            {
                "type": "governed_tool",
                "name": tool,
                "args": args,
                "approval_id": approval.approval_id,
                "user_id": approval.user_id,
                "state_workdir": state.get("workdir"),
            },
        )
        return True
    except Exception:
        return False


def _governed(tool, args, ctx, describe, formatter):
    """Run a tool through governance; on approval_required, ask the user."""
    from tgbot import tools

    raw = tools.run_tool(tool, args, ctx)
    result = _parse(raw)
    if result is None:
        return str(raw)
    if (
        result.get("status") == "blocked"
        and result.get("decision") == "approval_required"
    ):
        return _request_approval(tool, args, ctx, describe)
    if result.get("status") == "blocked":
        return f"⛔ Действие отклонено governance: {result.get('reason', '')}"
    return formatter(result, describe)


def _format_activate(result, describe) -> str:
    status = result.get("status")
    if status == "activated":
        return f"🪟 {result.get('app', describe)} — окно на переднем плане"
    if status == "launched":
        return f"✅ {result.get('app', describe)} запущен"
    if status == "ambiguous":
        return "Уточните приложение: " + ", ".join(
            result.get("candidates", [])
        )
    if status == "not_found":
        return f"⚠️ Приложение не найдено: {describe}"
    return f"⚠️ Не удалось: {result.get('detail', result)}"


def _format_terminate(result, describe) -> str:
    status = result.get("status")
    if status == "terminated":
        return f"✅ {result.get('name', describe)} завершён (pid {result.get('pid')})"
    if status == "not_running":
        return f"ℹ️ {result.get('message', 'Процесс не запущен')}"
    if status == "denied":
        return f"⛔ {result.get('message', 'Операция запрещена')}"
    return f"⚠️ Не удалось завершить: {result.get('detail', result)}"


def _format_file_op(result, describe, ok_status=("opened", "created")) -> str:
    status = result.get("status")
    if status in ok_status:
        return f"✅ {describe}: {result.get('path', '')}"
    if status == "denied":
        return f"⛔ {result.get('message', 'Доступ запрещён')}"
    if status == "not_found":
        return f"⚠️ {result.get('message', 'Не найдено')}"
    return f"⚠️ Не удалось: {result.get('detail', result.get('message', result))}"


def _quit(query, ctx) -> str:
    if re.search(r"все|всё|everything|all\b", query):
        return (
            "⚠️ Массовое завершение процессов не поддерживается — "
            "укажите конкретное приложение, например «закрой Telegram»."
        )
    if re.search(r"окн|window", query):
        return (
            "🪟 Управление окнами (список, сворачивание, перемещение) "
            "появится в следующем этапе — пока могу завершить приложение "
            "целиком: «закрой <название приложения>»."
        )
    return _governed(
        "computer_terminate_application",
        {"name": query},
        ctx,
        f"завершить процесс «{query}»",
        _format_terminate,
    )


def _create_directory(rest, ctx) -> str:
    # «создай папку X в Y» / «создай папку X на рабочем столе»
    path = rest.strip()
    path = re.sub(r"\s+(?:в|на)\s+(?:папке|директории)\s+", " в ", path)
    return _governed(
        "computer_create_directory",
        {"path": path},
        ctx,
        f"создать папку «{path}»",
        lambda r, d: _format_file_op(r, d, ("created",)),
    )


def _create_file(rest, ctx) -> str:
    # «создай файл X с текстом Y» / «создай файл X.txt»
    m = re.match(r"(.+?)\s+(?:с\s+(?:текстом|содержимым|наполнением)|"
                 r"где\s+текст)\s+(.+)$", rest, re.IGNORECASE)
    if m:
        path, content = m.group(1).strip(), m.group(2).strip()
    else:
        path, content = rest.strip(), ""
    return _governed(
        "computer_create_file",
        {"path": path, "content": content},
        ctx,
        f"создать файл «{path}»",
        lambda r, d: _format_file_op(r, d, ("created",)),
    )


def _open_file(rest, ctx) -> str:
    path = rest.strip().strip('"\'«»')
    return _governed(
        "computer_open_file",
        {"path": path},
        ctx,
        f"открыть «{path}»",
        lambda r, d: _format_file_op(r, d, ("opened",)),
    )


def _find_file(rest, ctx) -> str:
    query = rest.strip().strip('"\'«»')
    # Route through the governed find_file tool so the search is audited
    # and stays on the unified executor.
    return _governed(
        "find_file",
        {"query": query},
        ctx,
        f"найти файл «{query}»",
        lambda r, d: str(r)[:1500],
    )


def _is_vague(query: str) -> bool:
    vague = {
        "игру", "игра", "приложение", "программу", "игры", "приложения",
        "что-нибудь", "что нибудь", "что-то", "что то", "любую", "любой",
        "браузер", "браузера",
    }
    return query in vague or query.startswith("игр")


def _launch(query: str, ctx: dict) -> str:
    from tgbot import tools

    raw = tools.run_tool(
        "computer_launch_application", {"name": query}, ctx
    )
    try:
        result = json.loads(raw) if isinstance(raw, str) else raw
    except (TypeError, json.JSONDecodeError):
        return str(raw)
    if not isinstance(result, dict):
        return str(result)

    status = result.get("status")
    if status == "launched":
        app = result.get("app", query)
        pid = result.get("pid")
        verified = " (процесс подтверждён)" if result.get("verified") else ""
        return f"✅ {app} запущен{verified}"
    if status == "ambiguous":
        candidates = ", ".join(result.get("candidates", []))
        return f"Уточните, какое приложение запустить: {candidates}"
    if status == "not_found":
        return (
            f"⚠️ Приложение «{query}» не найдено. "
            "Попробуйте другое название или /help."
        )
    if status == "blocked":
        return f"⛔ Действие отклонено governance: {result.get('reason', '')}"
    return f"⚠️ Не удалось запустить «{query}»: {result.get('detail', result)}"


def _handle_vague(query: str, ctx: dict) -> str:
    from tgbot import tools

    raw = tools.run_tool(
        "computer_find_application", {"query": ""}, ctx
    )
    try:
        result = json.loads(raw) if isinstance(raw, str) else raw
    except (TypeError, json.JSONDecodeError):
        return str(raw)
    if not isinstance(result, dict):
        return str(result)
    names = [
        item.get("name", "")
        for item in result.get("applications", [])
        if item.get("name")
    ][:8]
    if not names:
        return "⚠️ Не нашёл установленных приложений."
    hint = query if query not in {"игру", "игра", "приложение"} else "приложение"
    return (
        f"Какое именно {hint} запустить? Например: "
        + ", ".join(names)
    )
