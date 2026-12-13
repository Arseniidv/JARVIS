"""Файлы и папки: resolve_path, cd/ls/cat/get/find (fuzzy), build."""
from __future__ import annotations

import os
import re
import subprocess
import time
from pathlib import Path
from tgbot.config import ALLOWED_ROOTS, BLOCKED_PATHS
from tgbot.store import save_state
from tgbot.util import run, gb, trunc


def resolve_path(path_str, state):
    p = Path(os.path.expanduser(path_str.strip() or "."))
    if not p.is_absolute():
        p = Path(state["workdir"]) / p
    p = p.resolve()
    allowed = any(str(p).startswith(r) for r in ALLOWED_ROOTS)
    if not allowed:
        return None, f"Путь вне разрешённых зон ({', '.join(ALLOWED_ROOTS)})"
    for bad in BLOCKED_PATHS:
        if bad in str(p):
            return None, "Доступ к этому пути запрещён"
    return p, None


def cmd_cd(args, state):
    if not args:
        return f"Текущая папка: {state['workdir']}"
    p, err = resolve_path(args[0], state)
    if err:
        return err
    if not p.is_dir():
        return f"Не папка: {p}"
    state["workdir"] = str(p)
    save_state(state)
    return f"📁 cwd → {p}"


def cmd_ls(args, state):
    p, err = resolve_path(args[0] if args else ".", state)
    if err:
        return err
    if not p.is_dir():
        return f"Не папка: {p}"
    items = sorted(p.iterdir(), key=lambda x: (x.is_file(), x.name.lower()))
    lines = [f"📁 {p} ({len(items)} items)"]
    for it in items[:100]:
        icon = "📂" if it.is_dir() else "  "
        size_str = ""
        if it.is_file():
            try:
                sz = it.stat().st_size
                if sz > 100 * 1024**2:
                    size_str = f"  {gb(sz):.2f} ГБ"
                elif sz > 1024**2:
                    size_str = f"  {sz/1024**2:.0f} МБ"
            except OSError:
                pass
        lines.append(f"{icon} {it.name}{'/' if it.is_dir() else ''}{size_str}")
    if len(items) > 100:
        lines.append(f"… и ещё {len(items)-100}")
    return trunc("\n".join(lines))


def cmd_cat(args, state):
    if not args:
        return "Использование: /cat <файл>"
    p, err = resolve_path(args[0], state)
    if err:
        return err
    if not p.is_file():
        return f"Не файл: {p}"
    if p.stat().st_size > 1024 * 1024:
        return f"Файл слишком большой ({gb(p.stat().st_size):.1f} ГБ), используй /get"
    try:
        return trunc(f"📄 {p}\n```\n{p.read_text(errors='replace')}\n```")
    except Exception as e:
        return f"Не прочитать: {e}"


def mdfind_name(query):
    try:
        r = run(["mdfind", "-name", query], timeout=15)
        return [l for l in r.stdout.splitlines() if l.strip()]
    except Exception:
        return []


def fuzzy_find(query):
    """Точное → слова → пары → стебли."""
    res = mdfind_name(query)
    if res:
        return res, "точное"
    words = [w for w in re.split(r"\s+", query) if len(w) >= 3]
    if len(words) < 2:
        return res, "точное"
    seen, merged = set(), []
    for w in words:
        for p in mdfind_name(w):
            if p not in seen:
                seen.add(p)
                merged.append(p)
    if merged:
        return merged[:30], f"похожие (по словам: {', '.join(words)})"
    for i in range(len(words)):
        for j in range(i + 1, len(words)):
            for p in mdfind_name(f"{words[i]} {words[j]}"):
                if p not in seen:
                    seen.add(p)
                    merged.append(p)
    if merged:
        return merged[:30], "похожие (попарно)"
    stems = []
    for w in words:
        s = w[:6] if len(w) > 6 else w
        if s not in stems:
            stems.append(s)
    for s in stems:
        for p in mdfind_name(s):
            if p not in seen:
                seen.add(p)
                merged.append(p)
    return merged[:30], "похожие (по стеблям)" if merged else "ничего"


def fallback_find(query):
    """Если Spotlight молчит — find -iname по домашним папкам."""
    words = [w for w in re.split(r"\s+", query) if len(w) >= 3]
    roots = [Path.home() / d for d in ("Downloads", "Desktop", "Documents")]
    roots = [r for r in roots if r.is_dir()]
    if not roots:
        return []
    patterns = [query] + words + [w[:6] for w in words if len(w) > 6]
    seen, out = set(), []
    for root in roots:
        for pat in patterns[:4]:
            try:
                r = run(["find", str(root), "-iname", f"*{pat}*",
                         "-not", "-path", "*/.*"], timeout=20)
                for l in r.stdout.splitlines():
                    if l not in seen:
                        seen.add(l)
                        out.append(l)
            except Exception:
                pass
            if len(out) >= 30:
                return out[:30]
    return out[:30]


def cmd_find(args, state):
    if not args:
        return "Использование: /find <запрос> — поиск файлов через Spotlight"
    query = " ".join(args)
    lines, mode = fuzzy_find(query)
    if not lines:
        lines = fallback_find(query)
        mode = "похожие (find)" if lines else "ничего"
    print(f"find '{query}': {len(lines)} results ({mode})", flush=True)
    if not lines:
        return f"Ничего не найдено по «{query}» (даже похожего)"
    top5 = lines[:5]
    state["_pending_files"] = top5
    state["_markup"] = {"inline_keyboard": [[
        {"text": f"📎 {Path(p).name[:30]}", "callback_data": f"get:{i}"}
    ] for i, p in enumerate(top5)]}
    header = f"🔍 «{query}» — {len(lines)} результатов ({mode}):"
    return trunc(header + "\n" + "\n".join(lines))


def cmd_get(args, state):
    # отправляет файл документом — обрабатывается в main
    if not args:
        return "Использование: /get <файл>"
    p, err = resolve_path(args[0], state)
    if err:
        return None, err
    if not p.is_file():
        return None, f"Не файл: {p}"
    if p.stat().st_size > 45 * 1024 * 1024:
        return None, "Файл >45 МБ — Telegram не пропустит"
    return p, None


def cmd_build(args, state, cancel=None):
    """Собирает проект: swift build / cargo build / npm build.

    ``cancel`` — опциональный CancelToken: сборка опрашивает его и
    завершает дочерний процесс по запросу отмены."""
    target = args[0] if args else state["workdir"]
    p = Path(os.path.expanduser(target))
    if not p.is_absolute():
        p = Path(state["workdir"]) / p
    p = p.resolve()
    if not p.is_dir():
        return f"Не папка: {p}"
    if (p / "Package.swift").exists():
        cmd = ["swift", "build"]
    elif (p / "Cargo.toml").exists():
        cmd = ["cargo", "build"]
    elif (p / "package.json").exists():
        cmd = ["npm", "run", "build"]
    else:
        return f"В {p} нет Package.swift / Cargo.toml / package.json"
    proc = subprocess.Popen(
        cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        text=True, cwd=str(p),
    )
    deadline = time.time() + 600
    while True:
        try:
            out_raw, err_raw = proc.communicate(timeout=0.5)
            break
        except subprocess.TimeoutExpired:
            if cancel is not None and cancel.is_set():
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                return "🔨 build: отменено пользователем"
            if time.time() > deadline:
                proc.kill()
                proc.communicate()
                return "🔨 build: таймаут 10 минут"
    out = ((out_raw or "") + (err_raw or "")).strip()
    status = "✅" if proc.returncode == 0 else f"❌ (exit {proc.returncode})"
    return trunc(f"🔨 build {p.name}: {status}\n$ {' '.join(cmd)}\n\n{out[-2500:]}")
