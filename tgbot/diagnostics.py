"""Self-Diagnostics — проверка реального состояния JARVIS."""
from __future__ import annotations

from datetime import datetime
import os

from tgbot.capabilities import get_registered_capabilities
from tgbot.inspector import get_system_inspection


def _llm_provider_status():
    from tgbot.llm import get_llm_keys

    keys = get_llm_keys()
    providers = [
        name
        for name in ("groq", "anthropic", "openai")
        if keys.get(name)
    ]
    return {
        "available": bool(providers),
        "providers": providers,
        "model": keys.get("model"),
    }


def _memory_status():
    from tgbot import knowledge

    path = knowledge.DB_PATH
    parent = path.parent
    if path.exists():
        writable = os.access(path, os.W_OK)
    else:
        writable = os.access(parent, os.W_OK)
    return {
        "path": str(path),
        "exists": path.exists(),
        "writable": writable,
        "status": "available" if writable else "unavailable",
    }


def get_diagnostics():
    """Собирает фактические проверки без раскрытия секретов."""
    inspection = get_system_inspection()
    capabilities = get_registered_capabilities()
    llm = _llm_provider_status()
    memory = _memory_status()

    issues = []
    if inspection["missing_modules"]:
        issues.append({
            "code": "modules.missing",
            "message": "Некоторые модули JARVIS недоступны",
            "details": inspection["missing_modules"],
        })
    if inspection["missing_required_configuration"]:
        issues.append({
            "code": "configuration.missing",
            "message": "Отсутствует обязательная конфигурация",
            "details": inspection["missing_required_configuration"],
        })
    if not llm["available"]:
        issues.append({
            "code": "llm.provider_unavailable",
            "message": "Нет доступного LLM-провайдера",
            "details": [],
        })
    if memory["status"] != "available":
        issues.append({
            "code": "memory.unavailable",
            "message": "Хранилище памяти недоступно",
            "details": [memory["path"]],
        })
    if not capabilities:
        issues.append({
            "code": "capabilities.empty",
            "message": "Реестр возможностей пуст",
            "details": [],
        })

    return {
        "checked_at": datetime.now().isoformat(),
        "status": "healthy" if not issues else "degraded",
        "issues": issues,
        "modules": inspection,
        "llm": llm,
        "memory": memory,
        "capability_count": len(capabilities),
    }
