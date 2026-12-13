"""Dispatch команд и главный цикл long polling."""
from __future__ import annotations

import json
import re
import threading
import time
from datetime import datetime, timezone
from tgbot.config import OFFSET_PATH, load_config
from tgbot.store import (load_state, load_topics, load_routes, save_topics,
                         save_state, load_jobs, save_jobs, topic_name, auto_route)
from tgbot.system import stats_sampler
from tgbot.remind import reminders_scheduler
from tgbot.jobs import (jobs_scheduler, cmd_job_add, cmd_job_list, cmd_job_del,
                        cmd_job_toggle, run_action, ensure_default_jobs)
from tgbot.wake import wake_greeter
from tgbot.alerts import watchdog, cmd_alerts
from tgbot import approvals, suggestions, voicepack
from tgbot.intents import GREET_RE
from tgbot.telegram import (api, send_text, send_file, send_voice,
                            transcribe_voice, handle_callback)
from tgbot.intents import natural_dispatch, detect_voice_toggle
from tgbot import llm
from tgbot import system, fs, dev, web, calendar, remind, forum
from tgbot.governance import (
    ActionRequest,
    GovernanceDecision,
    GovernanceEngine,
)

from tgbot.compatibility import (
    core_enabled,
    build_user_request,
    core_result_to_legacy,
)

_core_runtime = None
_core_initialized = False
_device_pairings = None


def _device_pairing_store():
    """Shared file-backed store used by the API process for pair/start."""
    global _device_pairings
    if _device_pairings is None:
        from tgbot.api.pairing import DevicePairingStore
        _device_pairings = DevicePairingStore()
    return _device_pairings


def _handle_device_pairing_cb(token, cb):
    """Handle `dpair:<id>:<y|n>` callbacks from device-pairing messages.

    Returns True when the callback belonged to the pairing flow.
    """
    data = cb.get("data") or ""
    if not data.startswith("dpair:"):
        return False
    parts = data.split(":")
    if len(parts) != 3:
        return True
    _, pairing_id, verdict = parts
    store = _device_pairing_store()
    ok = store.confirm(pairing_id) if verdict == "y" else store.deny(pairing_id)
    msg = cb.get("message") or {}
    chat_id = (msg.get("chat") or {}).get("id")
    if chat_id is None:
        # Fallback: in the owner's private chat the sender id is the chat id.
        chat_id = (cb.get("from") or {}).get("id")
    thread_id = msg.get("message_thread_id")
    try:
        api(token, "answerCallbackQuery",
            {"callback_query_id": cb.get("id")}, timeout=10)
    except Exception:
        pass
    if verdict == "y":
        text = ("✅ Устройство подключено — JARVIS Desktop войдёт "
                "автоматически." if ok else
                "⚠️ Запрос на подключение уже неактуален.")
    else:
        text = ("❌ Подключение отклонено." if ok else
                "⚠️ Запрос на подключение уже неактуален.")
    if chat_id is None:
        print("pairing cb: no chat_id in callback message", flush=True)
        return True
    try:
        send_text(token, chat_id, text, thread_id)
    except Exception as exc:
        detail = ""
        try:
            detail = exc.read().decode()[:300]
        except Exception:
            pass
        print(f"pairing cb reply error: {exc} {detail}", flush=True)
    return True


def cmd_help():
    return (
        "Команды:\n"
        "/mem /disk /top /uptime — система\n"
        "/cleanup [deep] — чистка кэшей\n"
        "/notify 1h|2h|3h|5h|day — отчёт за период\n"
        "/git <args> — git в текущей папке\n"
        "/cd <путь> /pwd /ls [путь] /cat <файл> /get <файл> /find <запрос>\n"
        "/plan [дней] — календарь (Apple)\n"
        "/event <когда> <текст> — создать событие в Calendar\n"
        "/alarm <когда> — будильник-напоминание\n"
        "/search <запрос> — веб-поиск\n"
        "/raw <запрос> — сырой API-запрос\n"
        "/voice — переключить голосовые ответы\n"
        "/topics /bind <имя> /unbind — темы форума\n"
        "/route [add <тема> ключи...|del <тема>] — авто-маршрутизация\n"
        "/remind <когда> <текст> — напоминания\n"
        "/reminders — список, /remind del <id|all>\n"
        "/build [папка] — собрать проект\n"
        "/job add every|daily|once ... — проактивные задачи\n"
        "/job list|del|run|off|on — управление задачами\n"
        "/alerts — сторожевые уведомления (диск/RAM/батарея)\n"
        "/brief — сводка: план + память + диск\n"
        "/jarvis <вопрос> — спросить ИИ напрямую\n"
        "/remember <факт> — запомнить о вас\n"
        "/forget <текст|all> /memory — долговременная память\n"
        "/graph — карта знаний обо мне + что узнать дальше\n"
        "/whoami — программная идентичность JARVIS\n"
        "/sfx on|off — звуки JARVIS"
    )


def _cmd_mem(args, state, chat_id, thread_id, topics, routes, ctx):
    return system.cmd_mem(), None


def _cmd_disk(args, state, chat_id, thread_id, topics, routes, ctx):
    return system.cmd_disk(), None


def _cmd_top(args, state, chat_id, thread_id, topics, routes, ctx):
    return system.cmd_top(), None


def _cmd_uptime(args, state, chat_id, thread_id, topics, routes, ctx):
    return system.cmd_uptime(), None


def _cmd_cleanup(args, state, chat_id, thread_id, topics, routes, ctx):
    return system.cmd_cleanup(args), None


def _cmd_notify(args, state, chat_id, thread_id, topics, routes, ctx):
    return system.cmd_notify(args), None


def _cmd_git(args, state, chat_id, thread_id, topics, routes, ctx):
    return dev.cmd_git(args, state), None


def _cmd_cd(args, state, chat_id, thread_id, topics, routes, ctx):
    return fs.cmd_cd(args, state), None


def _cmd_pwd(args, state, chat_id, thread_id, topics, routes, ctx):
    return f"📁 {state['workdir']}", None


def _cmd_ls(args, state, chat_id, thread_id, topics, routes, ctx):
    return fs.cmd_ls(args, state), None


def _cmd_cat(args, state, chat_id, thread_id, topics, routes, ctx):
    return fs.cmd_cat(args, state), None


def _cmd_find(args, state, chat_id, thread_id, topics, routes, ctx):
    return fs.cmd_find(args, state), None


def _cmd_get(args, state, chat_id, thread_id, topics, routes, ctx):
    path, err = fs.cmd_get(args, state)
    if err:
        return err, None
    return None, path


def _cmd_build(args, state, chat_id, thread_id, topics, routes, ctx):
    return fs.cmd_build(args, state), None


def _cmd_plan(args, state, chat_id, thread_id, topics, routes, ctx):
    return calendar.cmd_plan(args), None


def _cmd_event(args, state, chat_id, thread_id, topics, routes, ctx):
    return calendar.cmd_event(args, chat_id, thread_id), None


def _cmd_alarm(args, state, chat_id, thread_id, topics, routes, ctx):
    return remind.cmd_alarm(args, chat_id, thread_id), None


def _cmd_search(args, state, chat_id, thread_id, topics, routes, ctx):
    return web.cmd_search(args), None


def _cmd_raw(args, state, chat_id, thread_id, topics, routes, ctx):
    return web.cmd_raw(args), None


def _cmd_voice(args, state, chat_id, thread_id, topics, routes, ctx):
    return forum.cmd_voice(args, state), None


def _cmd_topics(args, state, chat_id, thread_id, topics, routes, ctx):
    return forum.cmd_topics(args, chat_id, thread_id, topics or {}), None


def _cmd_bind(args, state, chat_id, thread_id, topics, routes, ctx):
    return forum.cmd_bind(args, chat_id, thread_id, topics or {}), None


def _cmd_unbind(args, state, chat_id, thread_id, topics, routes, ctx):
    return forum.cmd_unbind(chat_id, thread_id, topics or {}), None


def _cmd_route(args, state, chat_id, thread_id, topics, routes, ctx):
    return forum.cmd_route(args, chat_id, routes or {}, topics or {}), None


def _cmd_remind(args, state, chat_id, thread_id, topics, routes, ctx):
    if args and args[0].lower() == "del":
        return remind.cmd_remind_del(args[1:]), None
    return remind.cmd_remind(args, chat_id, thread_id), None


def _cmd_reminders(args, state, chat_id, thread_id, topics, routes, ctx):
    return remind.cmd_reminders_list(), None


def _cmd_job(args, state, chat_id, thread_id, topics, routes, ctx):
    if args and args[0].lower() == "add":
        return cmd_job_add(args[1:], chat_id, thread_id), None
    if args and args[0].lower() == "del":
        return cmd_job_del(args[1:]), None
    if args and args[0].lower() in ("off", "on"):
        return cmd_job_toggle(args[1:], args[0].lower() == "on"), None
    if args and args[0].lower() == "run" and len(args) > 1:
        jobs = [j for j in load_jobs() if j["id"] == args[1]]
        if not jobs:
            return f"Задача {args[1]} не найдена", None
        job = jobs[0]
        if job["kind"] == "once":
            save_jobs([j for j in load_jobs() if j["id"] != job["id"]])
        return "▶️ " + run_action(job["action"]), None
    return cmd_job_list(), None


def _cmd_alerts(args, state, chat_id, thread_id, topics, routes, ctx):
    return cmd_alerts(args), None


def _cmd_brief(args, state, chat_id, thread_id, topics, routes, ctx):
    return run_action("report:briefing"), None


def _cmd_remember(args, state, chat_id, thread_id, topics, routes, ctx):
    from tgbot import memory
    return memory.add_fact(
        " ".join(args),
        state.get("_owner_id", "legacy"),
    ), None


def _cmd_forget(args, state, chat_id, thread_id, topics, routes, ctx):
    from tgbot import memory
    return memory.forget(
        " ".join(args) or "all",
        state.get("_owner_id", "legacy"),
    ), None


def _cmd_memory(args, state, chat_id, thread_id, topics, routes, ctx):
    from tgbot import memory
    return memory.cmd_memory(state.get("_owner_id", "legacy")), None


def _cmd_graph(args, state, chat_id, thread_id, topics, routes, ctx):
    from tgbot import memory
    return memory.cmd_graph(state.get("_owner_id", "legacy")), None


def _cmd_whoami(args, state, chat_id, thread_id, topics, routes, ctx):
    import json
    from tgbot.charter import get_charter
    from tgbot.identity import get_self_profile

    profile = {
        "self_profile": get_self_profile(),
        "operating_charter": get_charter(),
    }
    return json.dumps(profile, ensure_ascii=False, indent=2), None


def _cmd_selfmodel(args, state, chat_id, thread_id, topics, routes, ctx):
    import json
    from tgbot.self_model import get_self_model

    return json.dumps(get_self_model(), ensure_ascii=False, indent=2), None


def _cmd_jarvis(args, state, chat_id, thread_id, topics, routes, ctx):
    question = (ctx + " ".join(args)).strip()
    if not question:
        return ("Использование: /jarvis <вопрос>\n"
                "Спросить ИИ напрямую, минуя команды."), None
    ans = llm.llm_chat(question, chat_id=chat_id,
                       thread_id=thread_id, state=state)
    if ans:
        state["_llm_done"] = True
    return (ans or "⚠️ ИИ недоступен — проверь GROQ_API_KEY в конфиге"), None


def _cmd_sfx(args, state, chat_id, thread_id, topics, routes, ctx):
    if args and args[0].lower() in ("on", "off", "1", "0"):
        state["sfx"] = args[0].lower() in ("on", "1")
        from tgbot.store import save_state
        save_state(state)
        return f"🔊 Звуки JARVIS {'вкл' if state['sfx'] else 'выкл'}", None
    return f"🔊 Звуки JARVIS: {'вкл' if state.get('sfx', True) else 'выкл'} (/sfx on|off)", None


def _cmd_help(args, state, chat_id, thread_id, topics, routes, ctx):
    return cmd_help(), None


COMMANDS = {
    "/mem": _cmd_mem,
    "/disk": _cmd_disk,
    "/top": _cmd_top,
    "/uptime": _cmd_uptime,
    "/cleanup": _cmd_cleanup,
    "/notify": _cmd_notify,
    "/git": _cmd_git,
    "/cd": _cmd_cd,
    "/pwd": _cmd_pwd,
    "/ls": _cmd_ls,
    "/cat": _cmd_cat,
    "/find": _cmd_find,
    "/get": _cmd_get,
    "/build": _cmd_build,
    "/plan": _cmd_plan,
    "/event": _cmd_event,
    "/alarm": _cmd_alarm,
    "/search": _cmd_search,
    "/raw": _cmd_raw,
    "/voice": _cmd_voice,
    "/topics": _cmd_topics,
    "/bind": _cmd_bind,
    "/unbind": _cmd_unbind,
    "/route": _cmd_route,
    "/remind": _cmd_remind,
    "/reminders": _cmd_reminders,
    "/job": _cmd_job,
    "/alerts": _cmd_alerts,
    "/brief": _cmd_brief,
    "/remember": _cmd_remember,
    "/forget": _cmd_forget,
    "/memory": _cmd_memory,
    "/graph": _cmd_graph,
    "/whoami": _cmd_whoami,
    "/selfmodel": _cmd_selfmodel,
    "/jarvis": _cmd_jarvis,
    "/ai": _cmd_jarvis,
    "/ask": _cmd_jarvis,
    "/sfx": _cmd_sfx,
    "/help": _cmd_help,
    "/start": _cmd_help,
}


def dispatch(text, state, chat_id=None, thread_id=None, topics=None,
             routes=None, ctx="", core_runtime=None,
             channel="", conversation_id=None):
    """Возвращает (reply_text, file_path_or_None)."""
    runtime = core_runtime if core_runtime is not None else _core_runtime
    if runtime is not None:
        try:
            import asyncio
            from tgbot.compatibility import dispatch_via_core
            intelligence = getattr(runtime, "intelligence", None)
            if intelligence is None:
                intelligence = getattr(
                    getattr(runtime, "runtime", None), "intelligence", None)
            if intelligence is None:
                raise AttributeError(
                    "Core runtime has no intelligence handler")
            return asyncio.run(dispatch_via_core(
                core_handler=intelligence,
                text=text,
                chat_id=chat_id,
                thread_id=thread_id,
                state=state,
                topics=topics or {},
                routes=routes or {},
                ctx=ctx,
            ))
        except Exception as exc:
            print(f"[CORE] dispatch failed: {exc}", flush=True)

    parts = text.strip().split(None, 1)
    cmd = parts[0].lower().split("@")[0]
    args = parts[1].split() if len(parts) > 1 else []

    if cmd.startswith("/"):
        handler = COMMANDS.get(cmd)
        if handler:
            action = _governance_command_action(
                cmd,
                args,
                state,
                chat_id,
            )
            result = GovernanceEngine().evaluate_action(
                action,
                state.get("_governance_approval_id"),
            )
            if result.decision != GovernanceDecision.ALLOW:
                return json.dumps({
                    "status": "blocked",
                    "decision": result.decision.value,
                    "reason": result.reason,
                    "audit_id": result.audit_id,
                }, ensure_ascii=False), None
            return handler(args, state, chat_id, thread_id, topics, routes, ctx)
        if text.startswith("/"):
            return "Неизвестная команда. /help", None

    return natural_dispatch(text, state, chat_id, thread_id, topics, routes,
                            ctx, channel=channel,
                            conversation_id=conversation_id)


def _governance_command_action(cmd, args, state, chat_id):
    operation = _command_operation(cmd, args)
    return ActionRequest(
        request_id=f"command-{chat_id or 'local'}",
        user_id=str(state.get("_owner_id") or chat_id or "legacy"),
        session_id=str(chat_id or "legacy"),
        tool_name=_command_tool_name(cmd),
        operation=operation,
        arguments={"args": args},
        source="slash_command",
        created_at=datetime.now(timezone.utc),
    )


def _command_tool_name(cmd):
    mapping = {
        "/mem": "system_status",
        "/disk": "system_status",
        "/top": "system_status",
        "/uptime": "get_time",
        "/pwd": "get_time",
        "/ls": "find_file",
        "/cat": "find_file",
        "/find": "find_file",
        "/get": "find_file",
        "/plan": "create_event",
        "/search": "web_search",
        "/raw": "web_search",
        "/reminders": "set_reminder",
        "/job": "set_reminder",
        "/alerts": "system_status",
        "/brief": "system_status",
        "/memory": "remember",
        "/graph": "remember",
        "/whoami": "get_self_profile",
        "/selfmodel": "get_self_model",
        "/help": "get_self_model",
        "/start": "get_self_model",
        "/jarvis": "get_self_model",
        "/ai": "get_self_model",
        "/ask": "get_self_model",
        "/git": "run_git",
        "/build": "build_project",
        "/event": "create_event",
        "/alarm": "set_reminder",
        "/remember": "remember",
        "/forget": "forget",
        "/remind": "set_reminder",
        "/cleanup": "system_status",
        "/cd": "system_status",
        "/voice": "system_status",
        "/bind": "system_status",
        "/unbind": "system_status",
        "/route": "system_status",
        "/sfx": "system_status",
    }
    return mapping.get(cmd, "unknown")


def _command_operation(cmd, args):
    read_commands = {
        "/help", "/start", "/mem", "/disk", "/top", "/uptime", "/pwd",
        "/ls", "/cat", "/find", "/get", "/plan", "/search", "/raw",
        "/topics", "/reminders", "/alerts", "/brief", "/memory", "/graph",
        "/whoami", "/selfmodel", "/jarvis", "/ai", "/ask",
    }
    if cmd in read_commands:
        return "read"
    if cmd == "/git":
        sub = args[0].lower() if args else "status"
        return "read" if sub in GIT_QUERY else "execute"
    if cmd == "/job":
        sub = args[0].lower() if args else "list"
        if sub in ("list",):
            return "read"
        if sub == "add":
            return "create"
        if sub == "del":
            return "delete"
        if sub in ("off", "on"):
            return "write"
        return "execute"
    if cmd == "/remind":
        return "delete" if args and args[0].lower() == "del" else "create"
    if cmd == "/forget":
        return "delete"
    if cmd == "/remember":
        return "write"
    if cmd in ("/event", "/alarm"):
        return "create"
    if cmd in ("/cleanup", "/build"):
        return "execute"
    if cmd == "/unbind":
        return "delete"
    if cmd in ("/cd", "/voice", "/bind", "/route", "/sfx"):
        return "write"
    return "unknown"


ACTION_CMDS = {"/cleanup", "/build", "/remind", "/job", "/bind", "/unbind",
               "/route", "/cd", "/get", "/sfx", "/event", "/alarm"}
NEEDS_ARGS = {"/event", "/cd", "/cat", "/get", "/find", "/search",
              "/bind", "/alarm", "/remind", "/remember", "/forget"}
GIT_QUERY = {"status", "log", "diff", "show", "branch"}


def _is_task(text):
    """True если запрос — действие (меняет состояние), а не информационный вопрос."""
    t = text.strip()
    if t.startswith("/"):
        parts = t.split()
        cmd = parts[0].lower().split("@")[0]
        if cmd in ACTION_CMDS:
            return True
        if cmd == "/git":
            sub = parts[1].split()[0] if len(parts) > 1 else ""
            return sub not in GIT_QUERY
        return False
    low = t.lower()
    return bool(re.search(
        r"напомн|кажд|собер|создай|добавь|запланир|будильник|разбуди|"
        r"почист|перейди|открой|скачай", low))


BOT_COMMANDS = [
    ("mem", "Память: занято/свободно RAM"),
    ("disk", "Место на диске"),
    ("top", "Топ процессов по CPU"),
    ("uptime", "Аптайм системы"),
    ("cleanup", "Чистка кэшей [deep]"),
    ("notify", "Отчёт за период: 1h|2h|3h|5h|day"),
    ("git", "Git: status/pull/push/commit/log/diff"),
    ("cd", "Сменить рабочую папку"),
    ("pwd", "Текущая папка"),
    ("ls", "Список файлов [путь]"),
    ("cat", "Прочитать файл"),
    ("get", "Отправить файл документом"),
    ("find", "Найти файл по имени"),
    ("build", "Собрать проект [папка]"),
    ("plan", "Календарь на сегодня [дней]"),
    ("event", "Создать событие: /event завтра 15:00 встреча"),
    ("alarm", "Будильник: /alarm 7:30"),
    ("search", "Поиск в интернете"),
    ("raw", "Сырой запрос к DuckDuckGo API"),
    ("voice", "Голосовые ответы вкл/выкл"),
    ("sfx", "Звуки JARVIS вкл/выкл"),
    ("topics", "Темы форума"),
    ("bind", "Привязать топик к имени"),
    ("unbind", "Отвязать топик"),
    ("route", "Авто-маршрутизация по темам"),
    ("remind", "Напоминание: /remind 30m текст"),
    ("reminders", "Список напоминаний"),
    ("job", "Проактивные задачи: add/list/del/run"),
    ("alerts", "Сторожевые уведомления"),
    ("brief", "Сводка: план + память + диск"),
    ("jarvis", "Спросить ИИ напрямую"),
    ("remember", "Запомнить факт о вас"),
    ("forget", "Забыть факт (all — всё)"),
    ("memory", "Долговременная память"),
    ("graph", "Карта знаний обо мне + suggestions"),
    ("whoami", "Программная идентичность JARVIS"),
    ("selfmodel", "Единая модель и диагностика JARVIS"),
    ("help", "Все команды"),
]


def register_commands(token):
    """Регистрирует команды для автодополнения в Telegram."""
    cmds = json.dumps([{"command": c, "description": d}
                       for c, d in BOT_COMMANDS])
    scopes = [None, "all_private_chats", "all_group_chats",
              "all_chat_administrators"]
    for s in scopes:
        params = {"commands": cmds}
        if s:
            params["scope"] = json.dumps({"type": s})
        try:
            api(token, "setMyCommands", params, timeout=15)
        except Exception as e:
            print(f"setMyCommands {s}: {e}", flush=True)


def get_offset():
    if OFFSET_PATH.exists():
        try:
            return int(OFFSET_PATH.read_text().strip())
        except ValueError:
            pass
    return 0


def set_offset(v):
    OFFSET_PATH.parent.mkdir(exist_ok=True)
    OFFSET_PATH.write_text(str(v))


def main():
    global _core_runtime, _core_initialized
    token, chat_id, user_id = load_config()
    offset = get_offset()
    state = load_state()
    state["_owner_id"] = user_id
    topics = load_topics()
    routes = load_routes()
    threading.Thread(target=stats_sampler, daemon=True).start()
    ensure_default_jobs(chat_id)

    if core_enabled():
        import asyncio
        from tgbot.app import build_app
        from tgbot.core.planner import LLMPlanner
        from tgbot.security.contracts import ExecutionContext

        class _CoreContextFactory:
            async def create(
                self,
                request,
                *,
                request_id,
                trace_id,
                workflow_id,
                step_id,
                timeout_seconds=None,
            ):
                from tgbot.domain.security import Principal
                from tgbot.security.contracts import CancellationToken
                return ExecutionContext(
                    trace_id=trace_id,
                    request_id=request_id,
                    workflow_id=workflow_id,
                    step_id=step_id,
                    principal=Principal(
                        principal_id=request.user_id,
                        kind="user",
                        trusted_channel="telegram",
                        user_id=request.user_id,
                        session_id=request.session_id,
                    ),
                    session_id=request.session_id,
                    permissions=frozenset(),
                    idempotency_key=None,
                    deadline=None,
                    cancellation_token=CancellationToken(
                        token_id="",
                        cancelled=False,
                    ),
                )

        _core_runtime = asyncio.run(build_app(
            planner=LLMPlanner(),
            context_factory=_CoreContextFactory(),
        ))
        _core_initialized = True
        print("[CORE] Intelligence Core runtime initialized", flush=True)

    def jsend(c, t, th=None):
        """Проактивные сообщения — тоже голосом JARVIS."""

        send_text(token, c, llm.jarvis_wrap("системное сообщение", t), th)

    threading.Thread(target=reminders_scheduler, args=(jsend,), daemon=True).start()
    threading.Thread(target=jobs_scheduler, args=(jsend,), daemon=True).start()
    threading.Thread(target=wake_greeter,
                     args=(jsend, chat_id, None), daemon=True).start()
    threading.Thread(target=watchdog,
                     args=(jsend, chat_id,
                           lambda ev: voicepack.play(token, chat_id, None, ev,
                                                     state.get("sfx", True))),
                     daemon=True).start()
    print(f"Bot started. chat_id={chat_id}, user_id={user_id}, workdir={state['workdir']}", flush=True)
    register_commands(token)

    while True:
        try:
            resp = api(token, "getUpdates", {
                "offset": offset,
                "timeout": 50,
                "allowed_updates": '["message","callback_query"]',
            })
            if not resp.get("ok"):
                time.sleep(5)
                continue
            for upd in resp.get("result", []):
                offset = upd["update_id"] + 1
                set_offset(offset)
                msg = upd.get("message", {})
                update_id=upd.get("update_id")
                message_id = msg.get("message_id")

                print(
                f"[TRACE] update_received "
                f"update_id={update_id} message_id={message_id}",
                flush=True,
                )
                cb = upd.get("callback_query")
                if cb:
                    try:
                        if not _handle_device_pairing_cb(token, cb):
                            if not approvals.respond(token, cb, state):
                                handle_callback(token, cb, state)
                    except Exception as e:
                        print(f"callback: {e}", flush=True)
                    continue

                msg = upd.get("message", {})
                sender_id = (msg.get("from") or {}).get("id")
                chat = msg.get("chat", {})
                # личка с ботом (chat_id) или любое сообщение от владельца (user_id)
                if not (chat.get("id") == chat_id or sender_id == user_id):
                    continue
                cur_chat = chat.get("id")
                thread_id = msg.get("message_thread_id")

                # учим названия топиков из service-сообщений форума
                for key in ("forum_topic_created", "forum_topic_edited"):
                    if key in msg:
                        name = (msg[key].get("name")
                                or topic_name(topics, cur_chat, thread_id))
                        if name and thread_id:
                            topics.setdefault(str(cur_chat), {})[str(thread_id)] = name
                            save_topics(topics)

                text = (msg.get("text") or "").strip()
                from_voice = False
                if not text:
                    for kind in ("voice", "audio", "video_note"):
                        media = msg.get(kind)
                        if media and media.get("file_id"):
                            transcript = transcribe_voice(token, media["file_id"])
                            if transcript:
                                text = transcript
                                from_voice = True
                            break
                if not text:
                    doc = msg.get("document")
                    if doc and doc.get("file_id"):
                        try:
                            from tgbot import docs
                            doc_reply = docs.handle_document(token, doc)
                        except Exception as e:
                            doc_reply = f"⚠️ Документ: {e}"
                        if doc_reply:
                            try:
                                send_text(token, cur_chat, doc_reply, thread_id)
                                llm.history_add(
                                    str(cur_chat),
                                    f"[документ] {doc.get('file_name', '')}",
                                    doc_reply)
                                if state["voice_mode"]:
                                    send_voice(token, cur_chat, doc_reply,
                                               thread_id)
                            except Exception as e:
                                print(f"doc send: {e}", flush=True)
                    continue
                if from_voice:
                    try:
                        send_text(token, cur_chat, f"🎙 «{text}»", thread_id)
                    except Exception:
                        pass

                # контекст reply: на что отвечает пользователь
                ctx = ""
                rt = msg.get("reply_to_message") or {}
                quote = (rt.get("text") or rt.get("caption") or "").strip()
                if quote:
                    ctx = (f"[Пользователь отвечает на сообщение: "
                           f"«{quote[:300]}»]\n")

                toggle_reply = detect_voice_toggle(text, state)
                if toggle_reply:
                    try:
                        send_text(token, cur_chat,
                                  llm.jarvis_wrap(text, toggle_reply), thread_id)
                    except Exception as e:
                        print(f"send error: {e}", flush=True)
                    continue

                # диалог: команда без аргументов → ждём данные следующим сообщением
                parts = text.strip().split(None, 1)
                first_cmd = parts[0].lower().split("@")[0] if parts else ""
                rest_args = parts[1].strip() if len(parts) > 1 else ""

                pend = state.get("_pending")
                if pend and pend.get("chat_id") == cur_chat:
                    if first_cmd.startswith("/"):
                        state.pop("_pending", None)  # юзер передумал
                    else:
                        text = f"{pend['cmd']} {text.strip()}"
                        state.pop("_pending", None)
                        save_state(state)
                        parts = text.split(None, 1)
                        first_cmd = parts[0].lower().split("@")[0]
                        rest_args = parts[1] if len(parts) > 1 else ""

                if first_cmd in NEEDS_ARGS and not rest_args:
                    state["_pending"] = {"cmd": first_cmd, "chat_id": cur_chat}
                    save_state(state)
                    ask = (f"Что указать для {first_cmd}? "
                           f"Пришлите данные следующим сообщением, сэр.")
                    try:
                        send_text(token, cur_chat,
                                  llm.jarvis_wrap(text, ask), thread_id)
                        voicepack.play(token, cur_chat, thread_id,
                                       "input.required",
                                       state.get("sfx", True))
                    except Exception as e:
                        print(f"pending ask: {e}", flush=True)
                    continue

                sfx_on = state.get("sfx", True)
                low_pre = text.lower().strip()
                is_greet = (bool(GREET_RE.match(low_pre))
                            or low_pre.startswith(("/start", "/help")))
                if (sfx_on and not is_greet
                        and (_is_task(text) or not text.startswith("/"))):
                    voicepack.play(token, cur_chat, thread_id,
                                   "task.acknowledge", sfx_on)
                try:
                    reply, file_path = dispatch(text, state, cur_chat, thread_id,
                                                topics, routes, ctx,
                                                core_runtime=_core_runtime,
                                                channel="telegram")
                except Exception as e:
                    reply, file_path = f"⚠️ Ошибка: {e}", None
                    voicepack.play(token, cur_chat, thread_id, "task.error", sfx_on)

                target_thread = thread_id
                if not text.strip().startswith("/route"):
                    target_thread = auto_route(text, cur_chat, thread_id, topics, routes)

                try:
                    markup = state.pop("_markup", None)
                    answered = False
                    spoken = None
                    if file_path is not None:
                        print(f"[TRACE] send_file {file_path}", flush=True)
                        send_file(token, cur_chat, file_path, target_thread)
                        print(f"[TRACE] send_file done", flush=True)
                        answered = True
                        
                    elif reply is not None:
                        spoken = (reply if state.pop("_llm_done", False)
                                  else llm.jarvis_wrap(ctx + text, reply))
                        send_text(token, cur_chat, spoken, target_thread, markup)
                        answered = True

                        if state["voice_mode"]:
                            send_voice(token, cur_chat, spoken, target_thread)

                    if answered:
                        if spoken:
                            llm.history_add(str(cur_chat), text, spoken)
                        try:
                            from tgbot import conversations
                            conversations.record_exchange(
                                str(state.get("_owner_id") or cur_chat),
                                channel="telegram",
                                user_text=text,
                                assistant_text=spoken,
                                metadata=(
                                    {"thread_id": thread_id}
                                    if thread_id else None
                                ),
                            )
                        except Exception as e:
                            print(f"conversation record error: {e}",
                                  flush=True)
                        sug = suggestions.suggestions(text, state)
                        if sug:
                            send_text(token, cur_chat, sug, target_thread)
                        low = text.lower().strip()
                        if (GREET_RE.match(low) or low.startswith("/start")
                                or low.startswith("/help")):
                            voicepack.play(token, cur_chat, target_thread,
                                           "session.start", sfx_on)
                        elif reply and ("Не совсем понял" in reply
                                        or "Неизвестная команда" in reply
                                        or "Не понял" in reply
                                        or "Использование" in reply
                                        or "⚠️" in reply):
                            voicepack.play(token, cur_chat, target_thread,
                                           "input.required", sfx_on)
                        elif _is_task(text) or file_path is not None:
                            voicepack.play(token, cur_chat, target_thread,
                                           "task.complete", sfx_on)
                except Exception as e:
                    print(f"send error: {e}", flush=True)
        except Exception as e:
            print(f"poll error: {e}", flush=True)
            time.sleep(5)


if __name__ == "__main__":
    main()
