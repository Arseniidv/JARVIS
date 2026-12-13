"""Приветствие при пробуждении Mac: бот пишет сам, без запроса.

Детект через sysctl kern.waketime/kern.sleeptime — мгновенно, в отличие от
pmset -g log (~10 сек). DarkWake (технические пробуждения для maintenance)
длится секунды и возвращает систему в сон: тогда sleeptime > waketime —
отсекаем паузой SETTLE и повторной проверкой.
"""
from __future__ import annotations

import re
import time
from datetime import datetime, timedelta

from tgbot.util import sh, trunc

POLL = 30            # как часто проверять waketime
SETTLE = 20          # пауза после смены waketime — dark wake успевает уснуть
MIN_SLEEP = 1200     # игнорируем «сон» короче 20 минут (lid open/close)
COOLDOWN = 90 * 60   # не чаще раза в 90 минут


def _sysctl_ts(name):
    """'kern.waketime: { sec = 1796812221, ... }' → unix ts."""
    try:
        out = sh(["sysctl", name], timeout=5)
        m = re.search(r"sec\s*=\s*(\d+)", out)
        return int(m.group(1)) if m else None
    except Exception:
        return None


def _briefing_soon(minutes=10):
    """True если плановый брифинг вот-вот придёт — не дублировать."""
    try:
        from tgbot.store import load_jobs
        now = datetime.now()
        horizon = now + timedelta(minutes=minutes)
        for j in load_jobs():
            if (j.get("kind") == "daily" and j.get("enabled", True)
                    and j.get("action") == "report:briefing"):
                hh, mm = map(int, j["time"].split(":"))
                due = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
                if now <= due <= horizon:
                    return True
    except Exception:
        pass
    return False


def _greeting(hour):
    if hour < 5:
        return "🌙 Доброй ночи"
    if hour < 12:
        return "☀️ С добрым утром"
    if hour < 18:
        return "🌤 Добрый день"
    return "🌙 Добрый вечер"


def _slept_for(sec):
    h = sec / 3600
    if h >= 1:
        return f"спал {h:.1f} ч".replace(".", ",")
    return f"спал {int(sec // 60)} мин"


def wake_greeter(send_fn, chat_id, thread_id=None):
    """Фоновый поток: шлёт приветствие+сводку при реальном пробуждении."""
    last_wt = _sysctl_ts("kern.waketime")
    last_greet = 0.0
    while True:
        time.sleep(POLL)
        try:
            wt = _sysctl_ts("kern.waketime")
            if wt is None or wt == last_wt:
                continue
            last_wt = wt
            time.sleep(SETTLE)  # дать dark wake вернуться в сон
            st = _sysctl_ts("kern.sleeptime")
            if st is None or st >= wt:
                continue  # уже снова спит — техническое пробуждение
            sleep_for = wt - st
            if sleep_for < MIN_SLEEP:
                continue  # короткий сон — открыли/закрыли крышку
            now = time.time()
            if now - last_greet < COOLDOWN or _briefing_soon():
                continue
            last_greet = now
            from tgbot.jobs import briefing
            now_dt = datetime.now()
            text = (f"{_greeting(now_dt.hour)}, сэр! "
                    f"Mac проснулся ({_slept_for(sleep_for)}).\n\n"
                    + briefing())
            send_fn(chat_id, trunc(text), thread_id)
        except Exception as e:
            print(f"wake: {e}", flush=True)
