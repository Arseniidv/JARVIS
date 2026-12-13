"""Git и сборка проектов."""
from __future__ import annotations

import subprocess
from tgbot.util import run, trunc


def cmd_git(args, state):
    if not args:
        return "Использование: /git <args> — например /git status, /git pull, /git log --oneline -10"
    try:
        r = run(["git", "-C", state["workdir"]] + args, timeout=60)
        out = (r.stdout + r.stderr).strip()
        if not out:
            return f"git {' '.join(args)} — без вывода (cwd: {state['workdir']})"
        return trunc(f"$ git {' '.join(args)}\n{out}")
    except subprocess.TimeoutExpired:
        return "git: таймаут 60с"
