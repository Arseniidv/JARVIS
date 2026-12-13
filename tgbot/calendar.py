"""Apple Calendar через osascript: чтение (/plan) и создание событий."""
from __future__ import annotations

import re
from datetime import datetime, timedelta
from tgbot.util import sh, trunc


def cmd_plan(args):
    try:
        days = int(args[0]) if args else 0
    except ValueError:
        days = 0
    days = max(0, min(days, 30))
    script = f'''
tell application "Calendar"
    set now to current date
    set startDate to now - (time of now)
    set startDate to startDate + {days} * days
    set endDate to startDate + 1 * days + 86399
    set output to ""
    repeat with c in calendars
        try
            set evts to (every event of c whose start date ≥ startDate and start date < endDate)
            repeat with e in evts
                set s to start date of e as «class isot»
                set output to output & s & " | " & (summary of e) & " | " & (name of c) & linefeed
            end repeat
        end try
    end repeat
    return output
end tell
'''
    out = sh(["osascript", "-e", script], timeout=30)
    if not out.strip():
        return f"📅 На {days and f'+{days} дн.' or 'сегодня'} событий нет"
    lines = [f"📅 События ({days and f'+{days} дн.' or 'сегодня'}):"]
    for line in out.strip().splitlines():
        try:
            dt = datetime.fromisoformat(line.split(" | ")[0].strip())
            lines.append(f"• {dt.strftime('%H:%M')} — {' | '.join(line.split(' | ')[1:])}")
        except Exception:
            lines.append(f"• {line}")
    return trunc("\n".join(lines))


# ---------- создание событий ----------

_FILLER = re.compile(
    r"^(?:напомни(?:те)?|поставь|создай|добавь|запланируй|сделай|внеси|"
    r"запиши|мне|в календарь)\s+", re.I)

_UNIT = (r"\d+\s*(?:минут\w*|мин|час\w*|ч|m|h)?|полчаса|полтора часа|"
         r"часа|часов|час|минуту|минуты|мин")


def _delta_from(tok):
    """'2 часа' | 'час' | 'полчаса' | '30 минут' | '1h' → timedelta."""
    tok = tok.lower().strip()
    if "полчаса" in tok:
        return timedelta(minutes=30)
    if "полтора" in tok:
        return timedelta(minutes=90)
    m = re.match(r"(\d+)\s*(.*)", tok)
    if m:
        n = int(m.group(1))
        u = m.group(2)
        return timedelta(hours=n) if u.startswith(("ч", "h")) or "час" in u \
            else timedelta(minutes=n)
    if tok.startswith(("мин", "m")):
        return timedelta(minutes=1)
    return timedelta(hours=1)  # час/часа/часов


def parse_event(text, now=None):
    """'завтра в 15:00 встреча с командой на 2 часа' → (start, end, title) | None."""
    now = now or datetime.now()
    s = text.strip()
    for _ in range(2):
        s = _FILLER.sub("", s).strip()

    # длительность "на N час(ов|а)/минут"
    dur = timedelta(hours=1)
    dur_m = re.search(rf"\bна\s+({_UNIT})\b", s, re.I)
    if dur_m:
        dur = _delta_from(dur_m.group(1))
        s = (s[:dur_m.start()] + " " + s[dur_m.end():]).strip()

    # время HH:MM
    m = re.search(r"(?<!\d)(\d{1,2})[:.](\d{2})(?!\d)", s)
    if m:
        hh, mm = int(m.group(1)), int(m.group(2))
        start = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
        days = 0
        low = s.lower()
        if "послезавтра" in low:
            days = 2
        elif "завтра" in low:
            days = 1
        start += timedelta(days=days)
        if days == 0 and start <= now:
            start += timedelta(days=1)
        title = re.sub(r"(?<!\d)\d{1,2}[:.]\d{2}(?!\d)", "", s)
        title = re.sub(r"\b(завтра|послезавтра|сегодня|в)\b", " ", title, flags=re.I)
        title = re.sub(r"\s+", " ", title).strip(" ,.;")
        return start, start + dur, title or "Событие"

    # "через N минут/часов" или "через час/полчаса"
    m = re.search(rf"через\s+({_UNIT})\b\s*(.*)", s, re.I)
    if m:
        delta = _delta_from(m.group(1))
        start = now + delta
        title = (s[:m.start()] + " " + m.group(2)).strip(" ,.;")
        return start, start + dur, title or "Событие"
    return None


def create_event(title, start, end):
    off1 = (start - datetime.now()).total_seconds()
    off2 = (end - datetime.now()).total_seconds()
    t = title.replace("\\", "\\\\").replace('"', '\\"')[:200]
    script = f'''
tell application "Calendar"
    set cs to (every calendar whose writable is true)
    if (count of cs) is 0 then set cs to every calendar
    set c to item 1 of cs
    tell c
        set nowD to current date
        set newEvent to make new event with properties {{summary:"{t}", start date:nowD + {off1}, end date:nowD + {off2}}}
        return summary of newEvent
    end tell
end tell
'''
    return sh(["osascript", "-e", script], timeout=30)


def cmd_event(args, chat_id=None, thread_id=None):
    """/event завтра 15:00 встреча с командой [на 2 часа].

    «напомни …» → ставит напоминание, а не событие календаря.
    """
    raw = " ".join(args)
    if chat_id is not None and re.search(r"напомн", raw, re.I):
        parsed = parse_event(raw)
        if parsed:
            start, _, title = parsed
            from tgbot.remind import add_reminder
            return add_reminder(chat_id, thread_id, title, start)
        return ("Не понял, когда напомнить. Примеры:\n"
                "/event напомни через час пойти спать\n"
                "/event напомни завтра в 9:00 про отчёт")
    parsed = parse_event(raw)
    if not parsed:
        return ("Не понял время события. Примеры:\n"
                "/event завтра 15:00 встреча с командой\n"
                "/event через 2 часа звонок врачу\n"
                "/event 18:30 пробежка на 1 час")
    start, end, title = parsed
    try:
        name = create_event(title, start, end)
    except Exception as e:
        return f"⚠️ Calendar не ответил: {e}"
    return (f"📅 Создано: «{name}»\n"
            f"{start.strftime('%d.%m.%Y %H:%M')} — {end.strftime('%H:%M')}")
