"""Сторожевые алерты: диск, RAM, батарея. Пишет сам, без запроса.

/alerts — статус, /alerts off|on, /alerts disk 15, /alerts mem 85, /alerts battery off
"""
from __future__ import annotations

import re
import time
from tgbot.store import load_alerts, save_alerts
from tgbot.system import mem_used_bytes, disk_free_bytes
from tgbot.util import run, gb, sh

CHECK_INTERVAL = 300  # каждые 5 минут
COOLDOWN = {"disk": 6 * 3600, "mem": 2 * 3600, "battery": 12 * 3600}


def _cooldown_ok(cfg, key):
    last = cfg.get("cooldowns", {}).get(key, 0)
    return time.time() - last >= COOLDOWN.get(key, 3600)


def _mark(cfg, key):
    cfg.setdefault("cooldowns", {})[key] = time.time()
    save_alerts(cfg)


def _battery_pct():
    """(pct, on_ac) или None если нет батареи (десктоп)."""
    try:
        out = sh(["pmset", "-g", "batt"], timeout=10)
    except Exception:
        return None
    m = re.search(r"(\d+)%", out)
    if not m:
        return None
    return int(m.group(1)), "AC Power" in out


def cmd_alerts(args):
    cfg = load_alerts()
    if not args:
        st = "вкл" if cfg["enabled"] else "выкл"
        batt = _battery_pct()
        batt_s = f"{batt[0]}%{' (от сети)' if batt[1] else ''}" if batt else "нет батареи"
        return (f"🚨 Алерты: {st}\n"
                f"• Диск < {cfg['disk_gb']} ГБ\n"
                f"• RAM > {cfg['mem_pct']}%\n"
                f"• Батарея ≤20% (сейчас {batt_s})\n"
                f"/alerts off|on, /alerts disk <ГБ>, /alerts mem <%>, /alerts battery on|off")
    a = args[0].lower()
    if a == "off":
        cfg["enabled"] = False
        save_alerts(cfg)
        return "🚨 Алерты выключены"
    if a == "on":
        cfg["enabled"] = True
        cfg["cooldowns"] = {}
        save_alerts(cfg)
        return "🚨 Алерты включены"
    if a in ("disk", "mem") and len(args) > 1:
        try:
            cfg["disk_gb" if a == "disk" else "mem_pct"] = float(args[1])
            save_alerts(cfg)
            return f"✅ Порог {a} = {args[1]}"
        except ValueError:
            return "Нужно число"
    if a == "battery" and len(args) > 1:
        cfg["battery"] = args[1].lower() in ("on", "1", "да")
        save_alerts(cfg)
        return f"✅ Батарея-алерт {'вкл' if cfg['battery'] else 'выкл'}"
    return "Не понял. /alerts — справка"


def watchdog(send_fn, chat_id, sfx=None):
    """Фоновый поток: проверяет метрики, шлёт алерты.

    sfx(event) — опциональный колбэк для звукового сопровождения.
    """
    while True:
        try:
            cfg = load_alerts()
            if cfg["enabled"]:
                def alert(key, text):
                    if _cooldown_ok(cfg, key):
                        send_fn(chat_id, text, None)
                        if sfx:
                            sfx("resource.limit")
                        _mark(cfg, key)
                # диск
                free_gb = gb(disk_free_bytes())
                if free_gb < cfg["disk_gb"]:
                    alert("disk",
                          f"⚠️ Диск почти полон: свободно {free_gb:.1f} ГБ "
                          f"(порог {cfg['disk_gb']} ГБ). «почисти кэш» или /cleanup deep")
                # память
                total, used = mem_used_bytes()
                pct = used / total * 100
                if pct > cfg["mem_pct"]:
                    alert("mem",
                          f"⚠️ RAM под завязку: {gb(used):.1f}/{gb(total):.1f} ГБ "
                          f"({pct:.0f}%). «топ процессов» — кто ест")
                # батарея
                if cfg["battery"]:
                    batt = _battery_pct()
                    if batt and batt[0] <= 20 and not batt[1]:
                        alert("battery",
                              f"🔋 Батарея {batt[0]}% и не заряжается — "
                              f"воткни зарядку")
        except Exception as e:
            print(f"alerts: {e}", flush=True)
        time.sleep(CHECK_INTERVAL)
