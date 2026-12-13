"""Напоминания: /remind, список, удаление, планировщик."""
from __future__ import annotations

import re
import time
import uuid
from datetime import datetime, timedelta
from tgbot.store import load_reminders, save_reminders


def add_reminder(chat_id, thread_id, text, due):
    items = load_reminders()
    items.append({
        "id": uuid.uuid4().hex[:8],
        "chat_id": chat_id, "thread_id": thread_id,
        "text": text, "due": due.timestamp(),
    })
    save_reminders(items)
    return f"⏰ Напомню {due.strftime('%d.%m %H:%M')}: {text}"


def cmd_remind(args, chat_id, thread_id):
    """/remind <когда> <текст>. Когда: '30m', '2h', 'в 18:30', 'завтра в 9:00'."""
    if not args:
        return ("Использование: /remind <когда> <текст>\n"
                "Например: /remind 30m позвонить маме\n"
                "/remind в 18:30 встреча\n"
                "/remind завтра в 9:00 отчёт")
    now = datetime.now()
    raw = " ".join(args)
    due = None
    rest = None

    m = re.match(r"^(\d+)\s*([mчhм]|мин|часов?|hours?)\s+", raw, re.I)
    if m:
        n = int(m.group(1))
        secs = n * (3600 if m.group(2).lower().startswith(("ч", "h")) else 60)
        due = now + timedelta(seconds=secs)
        rest = raw[m.end():]
    else:
        m = re.search(r"(?<!\d)(\d{1,2})[:.](\d{2})(?!\d)", raw)
        if m:
            hh, mm = int(m.group(1)), int(m.group(2))
            due = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
            if "завтра" in raw.lower() or due <= now:
                due += timedelta(days=1)
            rest = (raw[:m.start()] + " " + raw[m.end():]).strip()
            rest = re.sub(r"^(?:завтра\s+)?в\s+", "", rest)
    if due is None:
        return "Не понял время. Примеры: /remind 30m текст, /remind в 18:30 текст"
    rest = (rest or "").strip()
    if not rest:
        return "Пустой текст напоминания"
    return add_reminder(chat_id, thread_id, rest, due)


def cmd_reminders_list():
    items = load_reminders()
    now = time.time()
    future = [r for r in items if r["due"] > now]
    if not future:
        return "⏰ Активных напоминаний нет"
    future.sort(key=lambda r: r["due"])
    lines = ["⏰ Напоминания:"]
    for r in future[:15]:
        d = datetime.fromtimestamp(r["due"])
        lines.append(f"• {d.strftime('%d.%m %H:%M')} — {r['text']} (id {r['id']})")
    return "\n".join(lines)


def cmd_remind_del(args):
    items = load_reminders()
    if args and args[0] == "all":
        save_reminders([])
        return "⏰ Все напоминания удалены"
    if args:
        before = len(items)
        items = [r for r in items if r["id"] != args[0]]
        save_reminders(items)
        return f"Удалено ({before - len(items)})" if len(items) < before else f"id {args[0]} не найден"
    return "Укажи id или 'all': /remind del <id|all>"


def reminders_scheduler(send_fn):
    while True:
        try:
            items = load_reminders()
            now = time.time()
            due = [r for r in items if r["due"] <= now]
            if due:
                keep = [r for r in items if r["due"] > now]
                save_reminders(keep)
                for r in due:
                    try:
                        send_fn(r["chat_id"], f"⏰ Напоминание: {r['text']}", r.get("thread_id"))
                    except Exception as e:
                        print(f"reminder send: {e}", flush=True)
        except Exception as e:
            print(f"reminders: {e}", flush=True)
        time.sleep(20)


WD = {"понедельник": 0, "вторник": 1, "сред": 2, "четверг": 3,
      "пятниц": 4, "суббот": 5, "воскресень": 6,
      "пн": 0, "вт": 1, "ср": 2, "чт": 3, "пт": 4, "сб": 5, "вс": 6}


def _weekday_num(low):
    for name, d in WD.items():
        if len(name) <= 2:
            if re.search(rf"\b{name}\b", low):
                return d
        elif re.search(rf"\b{name}", low):
            return d
    return None


def parse_due(s, now=None):
    """'30m' | '2h' | 'в 18:30' | 'завтра 9:00' | 'в пятницу в 18:00' → datetime."""
    now = now or datetime.now()
    s = s.strip()
    m = re.match(r"(\d+)\s*([mчhм]|мин|часов?|hours?)\b", s, re.I)
    if m:
        n = int(m.group(1))
        secs = n * (3600 if m.group(2).lower().startswith(("ч", "h")) else 60)
        return now + timedelta(seconds=secs)
    low = s.lower()
    wd = _weekday_num(low)
    if wd is not None:
        ahead = (wd - now.weekday()) % 7 or 7
        due = now + timedelta(days=ahead)
        m = re.search(r"(?<!\d)(\d{1,2})[:.](\d{2})(?!\d)", s)
        if m:
            due = due.replace(hour=int(m.group(1)), minute=int(m.group(2)),
                              second=0, microsecond=0)
        return due
    m = re.search(r"(?<!\d)(\d{1,2})[:.](\d{2})(?!\d)", s)
    if m:
        hh, mm = int(m.group(1)), int(m.group(2))
        due = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
        if "завтра" in s.lower() or due <= now:
            due += timedelta(days=1)
        return due
    return None


def cmd_alarm(args, chat_id, thread_id):
    """/alarm 7:30 — разбудить/напомнить в указанное время."""
    if not args:
        return "Использование: /alarm 7:30  или  /alarm через 30 минут"
    due = parse_due(" ".join(args))
    if not due:
        return "Не понял время. /alarm 7:30 или /alarm через 30 минут"
    return add_reminder(chat_id, thread_id, "⏰ Будильник", due)


def cmd_remind_nl(text, chat_id, thread_id):
    """«напомни через 30 минут купить молоко» / «напомни в 18:30 про встречу»."""
    low = re.sub(r"^.*?напомн[иь][тч]?\s*", "", text.lower().strip())
    low = re.sub(r"^(?:мне\s+)?(?:через|поставь|добавь)\s*", "", low)
    now = datetime.now()
    due = None
    rest = low

    # день недели: «в пятницу [в 18:00] текст»
    m = re.search(r"(?:^|\s)(?:в|во)\s+"
                  r"(понедельник\w*|вторник\w*|сред\w*|четверг\w*|пятниц\w*|"
                  r"суббот\w*|воскресень\w*|пн|вт|ср|чт|пт|сб|вс)"
                  r"(?:\s+в\s+\d{1,2}[:.]\d{2})?", rest)
    if m and _weekday_num(m.group(1)) is not None:
        spec = m.group(0).strip()
        due = parse_due(spec, now)
        rest = (rest[:m.start()] + " " + rest[m.end():]).strip(" ,.;")

    if due is None:
        m = re.match(r"(\d+)\s*(минут[уы]?|мин|min|час[аов]?|часов|hours?|h|м|ч)\s+", rest)
        if m:
            n = int(m.group(1))
            unit = m.group(2)
            secs = n * (3600 if unit.startswith(("ч", "h")) else 60)
            due = now + timedelta(seconds=secs)
            rest = rest[m.end():]
        else:
            m = re.match(r"(завтра\s+)?(?:в\s+)?(\d{1,2})[:.](\d{2})\s+", rest)
            if m:
                hh, mm = int(m.group(2)), int(m.group(3))
                due = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
                if m.group(1) or due <= now:
                    due += timedelta(days=1)
                rest = rest[m.end():]
    rest = rest.strip(" ,.;")
    if not due or not rest:
        return ("Не понял когда. Примеры:\n"
                "«напомни через 30 минут купить молоко»\n"
                "«напомни в 18:30 про встречу»\n"
                "«напомни завтра в 9:00 отчёт»")
    return add_reminder(chat_id, thread_id, rest, due)
