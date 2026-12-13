"""Общие хелперы."""
from __future__ import annotations

import subprocess
from tgbot.config import MAX_TEXT


def run(cmd, timeout=60, cwd=None):
    return subprocess.run(cmd, capture_output=True, text=True,
                          timeout=timeout, cwd=cwd)

def gb(n):
    return n / (1024 ** 3)

def sh(cmd, timeout=60, cwd=None):
    r = run(cmd, timeout=timeout, cwd=cwd)
    return (r.stdout + r.stderr).strip()


def trunc(text, limit=MAX_TEXT):
    if len(text) <= limit:
        return text
    return text[:limit] + f"\n… [обрезано, всего {len(text)} символов]"
