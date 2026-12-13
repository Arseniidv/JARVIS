"""Системные команды: память, диск, CPU, cleanup, notify + сбор статистики."""
from __future__ import annotations

import json
import os
import time
from tgbot.config import STATS_PATH, PAGE_SIZE
from tgbot.util import run, gb, sh


def mem_used_bytes():
    total = int(sh(["sysctl", "-n", "hw.memsize"]))
    vm = {}
    for line in sh(["vm_stat"]).splitlines():
        if ":" in line:
            key, val = line.split(":", 1)
            val = val.strip().rstrip(".")
            if val.isdigit():
                vm[key.strip()] = int(val)
    pages = lambda n: vm.get(n, 0) * PAGE_SIZE
    used = (pages("Pages active") + pages("Pages wired down")
            + pages("Pages occupied by compressor"))
    return total, used


def disk_free_bytes():
    st = os.statvfs("/")
    return st.f_bavail * st.f_frsize


def stats_sampler():
    while True:
        try:
            total, used = mem_used_bytes()
            sample = {
                "ts": time.time(),
                "mem_used_gb": round(gb(used), 2),
                "mem_total_gb": round(gb(total), 1),
                "disk_free_gb": round(gb(disk_free_bytes()), 1),
            }
            STATS_PATH.parent.mkdir(exist_ok=True)
            with open(STATS_PATH, "a") as f:
                f.write(json.dumps(sample) + "\n")
            cutoff = time.time() - 8 * 86400
            lines = [l for l in STATS_PATH.read_text().splitlines()
                     if l.strip() and json.loads(l)["ts"] > cutoff]
            STATS_PATH.write_text("\n".join(lines) + "\n")
        except Exception as e:
            print(f"sampler: {e}", flush=True)
        time.sleep(300)


def cmd_mem():
    total, used = mem_used_bytes()
    vm = {}
    for line in sh(["vm_stat"]).splitlines():
        if ":" in line:
            key, val = line.split(":", 1)
            val = val.strip().rstrip(".")
            if val.isdigit():
                vm[key.strip()] = int(val)
    pages = lambda n: vm.get(n, 0) * PAGE_SIZE
    top = []
    for line in sh(["ps", "-axo", "rss=,comm="]).splitlines():
        p = line.strip().split(None, 1)
        if len(p) == 2 and p[0].isdigit():
            top.append((int(p[0]) * 1024, p[1]))
    top.sort(reverse=True)
    lines = [
        "🧠 Память",
        f"Всего: {gb(total):.1f} ГБ | Занято: {gb(used):.1f} ГБ ({gb(used)/gb(total)*100:.0f}%)",
        f"Free: {gb(pages('Pages free')):.2f} | Inactive: {gb(pages('Pages inactive')):.2f} "
        f"| Cache: {gb(pages('File-backed pages')):.2f} | Compressed: {gb(pages('Pages occupied by compressor')):.2f} ГБ",
        "", "Топ-5:",
    ]
    for rss, name in top[:5]:
        lines.append(f"• {os.path.basename(name)} — {gb(rss):.2f} ГБ")
    return "\n".join(lines)


def cmd_disk():
    parts = sh(["df", "-h", "/"]).splitlines()[-1].split()
    return (f"💾 Диск /\nРазмер: {parts[1]} | Занято: {parts[2]} ({parts[4]}) "
            f"| Свободно: {parts[3]}")


def cmd_top():
    rows = []
    for line in sh(["ps", "-axo", "%cpu=,rss=,comm="]).splitlines():
        p = line.strip().split(None, 2)
        if len(p) == 3 and p[0].replace(".", "").isdigit():
            rows.append((float(p[0]), os.path.basename(p[2]), int(p[1]) * 1024))
    rows.sort(reverse=True)
    lines = ["🔥 Топ по CPU:"]
    lines += [f"• {n} — CPU {c:.0f}%, RAM {gb(r):.2f} ГБ" for c, n, r in rows[:5]]
    return "\n".join(lines)


def cmd_uptime():
    return f"⏱ {sh(['uptime']).strip()}"


def cmd_cleanup(args):
    deep = "deep" in args
    before = disk_free_bytes()
    freed_steps = []

    steps = [
        (["brew", "cleanup", "-s"], "Homebrew"),
        (["rm", "-rf", os.path.expanduser("~/.npm/_cacache")], "npm"),
        (["rm", "-rf", os.path.expanduser("~/Library/Caches/pip")], "pip"),
        (["rm", "-rf", os.path.expanduser("~/.cache/uv")], "uv"),
        (["rm", "-rf", os.path.expanduser("~/Library/Caches/Homebrew/downloads")], "brew downloads"),
        (["rm", "-rf", os.path.expanduser("~/Library/Caches/org.swift.swiftpm")], "SwiftPM"),
        (["rm", "-rf", os.path.expanduser("~/Library/Caches/ms-playwright")], "Playwright"),
    ]
    if deep:
        steps.append((["rm", "-rf", os.path.expanduser("~/Library/Developer/Xcode/DerivedData")], "DerivedData"))

    for cmd, name in steps:
        try:
            run(cmd, timeout=300)
            freed_steps.append(name)
        except Exception as e:
            freed_steps.append(f"{name} (ошибка: {e})")

    after = disk_free_bytes()
    freed = gb(after - before)
    return (f"🧹 Cleanup {'deep' if deep else 'quick'}\n"
            f"Освобождено: *{freed:.1f} ГБ*\n"
            f"Шаги: {', '.join(freed_steps)}")


def parse_period(args):
    if not args:
        return None
    a = args[0].lower().rstrip("чh")
    if a in ("день", "day", "d"):
        return 24 * 3600
    try:
        n = float(a.replace(",", "."))
        return n * 3600
    except ValueError:
        return None


def cmd_notify(args):
    secs = parse_period(args)
    if secs is None:
        return "Использование: /notify 1h|2h|3h|5h|day"
    if not STATS_PATH.exists():
        return "Нет данных — сэмплер только запущен, подожди ~5 минут."
    cutoff = time.time() - secs
    samples = []
    for line in STATS_PATH.read_text().splitlines():
        try:
            s = json.loads(line)
            if s["ts"] >= cutoff:
                samples.append(s)
        except Exception:
            pass
    if len(samples) < 2:
        return f"За период little данных ({len(samples)} замеров, нужно ≥2)."
    mems = [s["mem_used_gb"] for s in samples]
    disks = [s["disk_free_gb"] for s in samples]
    period = f"{secs/3600:g} ч" if secs < 86400 else "день"
    return (
        f"📊 Отчёт за {period} ({len(samples)} замеров)\n\n"
        f"RAM занято: avg {sum(mems)/len(mems):.1f} ГБ, "
        f"min {min(mems):.1f}, max {max(mems):.1f}\n"
        f"Диск свободно: сейчас {disks[-1]:.1f} ГБ, "
        f"мин за период {min(disks):.1f} ГБ"
    )
