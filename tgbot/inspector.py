"""System Inspector — реальная самодиагностика JARVIS."""
from __future__ import annotations

from datetime import datetime
import importlib.util
import os

from tgbot.config import read_env_file


MODULES = (
    "tgbot.bot",
    "tgbot.llm",
    "tgbot.tools",
    "tgbot.identity",
    "tgbot.charter",
    "tgbot.capabilities",
    "tgbot.memory",
    "tgbot.system",
    "tgbot.fs",
    "tgbot.dev",
    "tgbot.web",
    "tgbot.calendar",
    "tgbot.remind",
    "tgbot.jobs",
    "tgbot.approvals",
    "tgbot.integrations",
)

CONFIG_KEYS = (
    "TELEGRAM_BOT_TOKEN",
    "TELEGRAM_CHAT_ID",
    "TELEGRAM_USER_ID",
    "GROQ_API_KEY",
    "ANTHROPIC_API_KEY",
    "OPENAI_API_KEY",
    "TG_LLM_MODEL",
)


def inspect_modules():
    result = []
    for name in MODULES:
        try:
            available = importlib.util.find_spec(name) is not None
            status = "available" if available else "missing"
        except (ImportError, ModuleNotFoundError, ValueError):
            status = "error"
        result.append({"name": name, "status": status})
    return result


def inspect_configuration():
    env_file = read_env_file()
    result = []
    for key in CONFIG_KEYS:
        configured = bool(os.environ.get(key) or env_file.get(key))
        result.append({
            "name": key,
            "configured": configured,
            "source": (
                "environment"
                if os.environ.get(key)
                else "env_file" if env_file.get(key) else "missing"
            ),
        })
    return result


def get_system_inspection():
    modules = inspect_modules()
    configuration = inspect_configuration()
    missing_modules = [
        item["name"] for item in modules if item["status"] != "available"
    ]
    missing_config = [
        item["name"] for item in configuration
        if item["name"] in (
            "TELEGRAM_BOT_TOKEN",
            "TELEGRAM_CHAT_ID",
            "GROQ_API_KEY",
        )
        and not item["configured"]
    ]
    return {
        "checked_at": datetime.now().isoformat(),
        "modules": modules,
        "configuration": configuration,
        "status": (
            "degraded"
            if missing_modules or missing_config
            else "healthy"
        ),
        "missing_modules": missing_modules,
        "missing_required_configuration": missing_config,
    }
