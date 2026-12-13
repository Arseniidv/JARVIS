"""Пути, константы и конфиг бота."""
from __future__ import annotations

import os
import sys
from pathlib import Path

CONFIG_PATH = Path.home() / ".config" / "telegram_bot.env"
OFFSET_PATH = Path.home() / ".cache" / "telegram_bot_offset"
STATE_PATH = Path.home() / ".cache" / "tg_bot_state.json"
TOPICS_PATH = Path.home() / ".cache" / "tg_topics.json"
ROUTES_PATH = Path.home() / ".cache" / "tg_routes.json"
REMINDERS_PATH = Path.home() / ".cache" / "tg_reminders.json"
JOBS_PATH = Path.home() / ".cache" / "tg_jobs.json"
ALERTS_PATH = Path.home() / ".cache" / "tg_alerts.json"
APPROVALS_PATH = Path.home() / ".cache" / "tg_approvals.json"
GOVERNANCE_APPROVALS_PATH = (
    Path.home() / ".cache" / "tg_governance_approvals.db"
)
GOVERNANCE_AUDIT_PATH = (
    Path.home() / ".cache" / "tg_governance_audit.db"
)
EXECUTIONS_DB_PATH = (
    Path.home() / ".cache" / "tg_executions.db"
)
PROJECTS_DB_PATH = Path.home() / ".cache" / "tg_projects.db"
DEVICES_DB_PATH = Path.home() / ".cache" / "tg_devices.db"
AUTOMATIONS_DB_PATH = Path.home() / ".cache" / "tg_automations.db"
INTEGRATIONS_PATH = Path.home() / ".cache" / "tg_integrations.json"
MEMORY_PATH = Path.home() / ".cache" / "tg_memory.md"
WHISPER_MODEL = Path.home() / ".cache" / "whisper" / "ggml-base.bin"
WHISPER_CLI = str(Path.home() / "homebrew/bin/whisper-cli")
DDGR = str(Path.home() / "homebrew/bin/ddgr")
STATS_PATH = Path.home() / ".cache" / "tg_stats.jsonl"
TMP_DIR = Path("/tmp/tg_bot_voice")

PAGE_SIZE = 16384
MAX_TEXT = 3500
ALLOWED_ROOTS = [str(Path.home()), "/tmp", "/Volumes"]
BLOCKED_PATHS = [".ssh", ".gnupg", "telegram_bot.env", "memreport.env", ".aws", ".kube"]


def read_env_file(path=CONFIG_PATH):
    cfg = {}
    if Path(path).exists():
        for line in Path(path).read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                cfg[k.strip()] = v.strip()
    return cfg


def load_config():
    cfg = read_env_file()
    token = os.environ.get("TELEGRAM_BOT_TOKEN") or cfg.get("TELEGRAM_BOT_TOKEN")
    chat_id = os.environ.get("TELEGRAM_CHAT_ID") or cfg.get("TELEGRAM_CHAT_ID")
    if not token or not chat_id:
        sys.exit(f"Нет конфига {CONFIG_PATH}")
    user_id = int(os.environ.get("TELEGRAM_USER_ID") or cfg.get("TELEGRAM_USER_ID") or chat_id)
    return token, int(chat_id), user_id
