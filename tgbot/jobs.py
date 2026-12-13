"""Проактивные задачи: бот сам пишет по расписанию.

/job add every 30m say:текст        — каждые 30 минут
/job add daily 09:00 report:briefing — каждый день в 09:00
/job add once 18:30 say:текст        — один раз
/job list|del <id>|run <id>
"""
from __future__ import annotations

import re
import time
import uuid
from datetime import datetime, timedelta
from tgbot.store import load_jobs, save_jobs
from tgbot.util import trunc


def _parse_duration(spec):
    m = re.fullmatch(r"(\d+)\s*([smhd]|сек|мин|час|дн|ч)?", spec.strip().lower())
    if not m:
        return None
    n = int(m.group(1))
    unit = m.group(2) or "m"
    mult = {"s": 1, "сек": 1, "m": 60, "мин": 60, "h": 3600, "час": 3600,
            "ч": 3600, "d": 86400, "дн": 86400}.get(unit)
    return n * mult if mult else None


def _parse_hhmm(spec):
    m = re.fullmatch(r"(\d{1,2})[:.](\d{2})", spec.strip())
    if m and int(m.group(1)) < 24 and int(m.group(2)) < 60:
        return f"{int(m.group(1)):02d}:{m.group(2)}"
    return None


def _parse_once(spec, now):
    """'30m' | '18:30' | 'завтра 9:00' → timestamp."""
    spec = spec.strip()
    secs = _parse_duration(spec)
    if secs:
        return now.timestamp() + secs
    m = re.match(r"^(завтра\s+)?(?:в\s+)?(\d{1,2})[:.](\d{2})", spec)
    if m:
        hh, mm = int(m.group(2)), int(m.group(3))
        due = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
        if m.group(1) or due <= now:
            due += timedelta(days=1)
        return due.timestamp()
    return None


def _new_job(kind, chat_id, thread_id, **kw):
    return {"id": uuid.uuid4().hex[:8], "kind": kind, "enabled": True,
            "chat_id": chat_id, "thread_id": thread_id,
            "last": time.time(), **kw}


def cmd_job_add(args, chat_id, thread_id):
    if len(args) < 3:
        return ("Использование:\n"
                "/job add every 30m say:текст\n"
                "/job add daily 09:00 report:briefing\n"
                "/job add once 18:30 say:текст\n"
                "Действия: say:текст | report:mem|disk|top|briefing|notify:1h")
    kind = args[0].lower()
    spec = args[1]
    action = " ".join(args[2:])
    now = datetime.now()

    if kind == "every":
        secs = _parse_duration(spec)
        if not secs or secs < 60:
            return "Интервал не понят (мин. 1m): 30m, 2h, 1d"
        job = _new_job("interval", chat_id, thread_id, every=secs, action=action)
        sched = f"каждые {spec}"
    elif kind == "daily":
        hhmm = _parse_hhmm(spec)
        if not hhmm:
            return "Время дня в формате HH:MM, например 09:00"
        job = _new_job("daily", chat_id, thread_id, time=hhmm, action=action)
        sched = f"ежедневно в {hhmm}"
    elif kind == "once":
        at = _parse_once(spec, now)
        if not at:
            return "Не понял время: 30m, 18:30 или 'завтра 9:00'"
        job = _new_job("once", chat_id, thread_id, at=at, action=action)
        sched = f"один раз {datetime.fromtimestamp(at).strftime('%d.%m %H:%M')}"
    else:
        return "kind: every | daily | once"

    # дедупликация: та же периодичность + действие не создаём дважды
    for j in load_jobs():
        same = (j["kind"] == ("interval" if kind == "every" else kind)
                and j.get("action") == action
                and ((kind == "every" and j.get("every") == secs)
                     or (kind == "daily" and j.get("time") == hhmm)
                     or (kind == "once" and abs(j.get("at", 0) - at) < 60)))
        if same:
            return f"⚠️ Такая задача уже есть: [{j['id']}] {j['action']}"

    jobs = load_jobs()
    jobs.append(job)
    save_jobs(jobs)
    return f"✅ Задача {job['id']} создана: {sched}\nДействие: {action}"


def cmd_job_list():
    jobs = [j for j in load_jobs() if j.get("enabled", True)]
    if not jobs:
        return "📋 Активных задач нет. /job add ... чтобы создать."
    lines = ["📋 Задачи:"]
    for j in jobs:
        if j["kind"] == "interval":
            s = f"каждые {j['every']//60}м" if j["every"] % 60 == 0 else f"каждые {j['every']}с"
        elif j["kind"] == "daily":
            s = f"ежедневно {j['time']}"
        else:
            s = f"один раз {datetime.fromtimestamp(j['at']).strftime('%d.%m %H:%M')}"
        lines.append(f"• [{j['id']}] {s} → {j['action']}")
    return "\n".join(lines)


def cmd_job_del(args):
    if not args:
        return "Укажи id: /job del <id>"
    jobs = load_jobs()
    before = len(jobs)
    jobs = [j for j in jobs if j["id"] != args[0]]
    save_jobs(jobs)
    return f"Удалено ({before - len(jobs)})" if len(jobs) < before else f"id {args[0]} не найден"


def run_action(action):
    """Возвращает текст для действия задачи."""
    from tgbot import system
    action = action.strip()
    if action.startswith("report:"):
        what = action[7:]
        if what == "mem":
            return system.cmd_mem()
        if what == "disk":
            return system.cmd_disk()
        if what == "top":
            return system.cmd_top()
        if what == "uptime":
            return system.cmd_uptime()
        if what == "briefing":
            return briefing()
        if what == "evening":
            return evening()
        if what.startswith("notify:"):
            return system.cmd_notify([what[7:]])
        return f"Неизвестный report: {what}"
    if action.startswith("say:"):
        return action[4:].replace("{date}", datetime.now().strftime("%d.%m.%Y")) \
                            .replace("{time}", datetime.now().strftime("%H:%M"))
    return action  # голый текст = say


def briefing():
    """Утренняя/дневная сводка: погода + план + память + диск + напоминания."""
    from tgbot import system, calendar, web
    from tgbot.store import load_reminders
    from tgbot.util import gb
    now = datetime.now()
    hour = now.hour
    greet = "☀️ Доброе утро" if hour < 12 else "🌤 Добрый день" if hour < 18 else "🌙 Добрый вечер"
    total, used = system.mem_used_bytes()
    disk_free = gb(system.disk_free_bytes())
    mem_pct = used / total * 100 if total else 0

    lines = [f"{greet}, сэр! Вот сводка на {now.strftime('%d.%m %H:%M')}:\n",
             web.cmd_weather(),
             f"🧠 RAM: {gb(used):.1f}/{gb(total):.1f} ГБ ({mem_pct:.0f}%)",
             f"💾 Диск свободно: {disk_free:.1f} ГБ"]

    # напоминания на ближайшие сутки
    today_end = (now + timedelta(days=1)).timestamp()
    rem = sorted((r for r in load_reminders() if now.timestamp() < r["due"] <= today_end),
                 key=lambda r: r["due"])
    if rem:
        lines.append("\n⏰ Напоминания:")
        for r in rem[:5]:
            lines.append(f"• {datetime.fromtimestamp(r['due']).strftime('%H:%M')} — {r['text']}")

    lines.append("\n" + calendar.cmd_plan(["1"]))
    return trunc("\n".join(lines))


def evening():
    """Вечерняя сводка: завтрашние события + что ещё напомню + отбой."""
    from tgbot import calendar, system
    from tgbot.store import load_reminders
    from tgbot.util import gb
    now = datetime.now()
    lines = [f"🌙 Добрый вечер! Сводка на {now.strftime('%d.%m %H:%M')}:\n",
             calendar.cmd_plan(["1"])]
    future = sorted((r for r in load_reminders()
                     if r["due"] > now.timestamp()), key=lambda r: r["due"])
    if future:
        lines.append("\n⏰ Ещё напомню:")
        for r in future[:5]:
            lines.append(f"• {datetime.fromtimestamp(r['due']).strftime('%d.%m %H:%M')}"
                         f" — {r['text']}")
    total, used = system.mem_used_bytes()
    lines.append(f"\n🧠 RAM: {gb(used):.1f}/{gb(total):.1f} ГБ"
                 f" ({used / total * 100:.0f}%)")
    lines.append("\nСпокойной ночи, сэр. До завтра.")
    return trunc("\n".join(lines))


DEFAULT_JOBS = [("09:00", "report:briefing"), ("21:00", "report:evening")]


def ensure_default_jobs(chat_id, thread_id=None):
    """Создаёт стандартные ежедневные задачи, если их ещё не было.

    - chat_id/thread_id существующих авто-задач всегда синхронизируются
      (чинит задачи, созданные с тестовым/чужим chat_id);
    - создание — только пока не выставлен флаг _defaults_seeded в state:
      если пользователь удалил авто-задачу, она не воскреснет.
    """
    from tgbot.store import load_state, save_state
    jobs = load_jobs()
    state = load_state()
    seeded = bool(state.get("_defaults_seeded"))
    changed = False
    for hhmm, action in DEFAULT_JOBS:
        match = next((j for j in jobs
                      if j.get("kind") == "daily" and j.get("time") == hhmm
                      and j.get("action") == action), None)
        if match is not None:
            if (match.get("chat_id") != chat_id
                    or match.get("thread_id") != thread_id):
                match["chat_id"] = chat_id
                match["thread_id"] = thread_id
                changed = True
        elif not seeded:
            jobs.append(_new_job("daily", chat_id, thread_id,
                                 time=hhmm, action=action))
            changed = True
    if changed:
        save_jobs(jobs)
    if not seeded:
        state["_defaults_seeded"] = True
        save_state(state)


def cmd_job_toggle(args, enabled):
    """/job off|on <id> — вкл/выкл задачу, не удаляя."""
    if not args:
        return "Укажи id: /job off|on <id>"
    jobs = load_jobs()
    for j in jobs:
        if j["id"] == args[0]:
            j["enabled"] = enabled
            save_jobs(jobs)
            state = "▶️ включена" if enabled else "⏸ выключена"
            return f"Задача [{j['id']}] {state}: {j['action']}"
    return f"id {args[0]} не найден"


def _job_due(j, now):
    if j["kind"] == "interval":
        return now.timestamp() - j.get("last", 0) >= j["every"]
    if j["kind"] == "daily":
        hh, mm = map(int, j["time"].split(":"))
        today_at = now.replace(hour=hh, minute=mm, second=0, microsecond=0).timestamp()
        return now.timestamp() >= today_at and j.get("last", 0) < today_at
    if j["kind"] == "once":
        return now.timestamp() >= j.get("at", 0)
    return False


def jobs_scheduler(send_fn):
    """Фоновый поток: проверяет задачи каждые 30 сек."""
    while True:
        try:
            jobs = load_jobs()
            now = datetime.now()
            changed = False
            for j in list(jobs):
                if not j.get("enabled", True) or not _job_due(j, now):
                    continue
                try:
                    send_fn(j["chat_id"], "🤖 " + run_action(j["action"]),
                            j.get("thread_id"))
                except Exception as e:
                    print(f"job {j['id']} send: {e}", flush=True)
                    continue
                j["last"] = now.timestamp()
                changed = True
                if j["kind"] == "once":
                    jobs.remove(j)
            if changed:
                save_jobs(jobs)
        except Exception as e:
            print(f"jobs: {e}", flush=True)
        time.sleep(30)
