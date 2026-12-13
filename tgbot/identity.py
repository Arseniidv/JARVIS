"""Программная идентичность и самодиагностика JARVIS."""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime
import platform
import sys


IDENTITY = {
    "id": "jarvis",
    "name": "JARVIS",
    "type": "personal_ai_assistant",
    "version": "2.0.0",
    "mission": (
        "Персональный интеллектуальный ассистент, "
        "предназначенный для помощи своему владельцу."
    ),
    "responsibilities": [
        "Обрабатывать запросы пользователя",
        "Управлять доступными инструментами",
        "Работать с долговременной памятью",
        "Выполнять разрешённые системные задачи",
        "Сообщать о результатах и ошибках",
    ],
    "principles": [
        "Не выдавать неизвестное за достоверное",
        "Не скрывать ошибки выполнения",
        "Не выполнять запрещённые действия",
        "Запрашивать разрешение на действия, требующие подтверждения",
    ],
}


def get_identity():
    """Возвращает формальную идентичность."""
    return deepcopy(IDENTITY)


def get_environment():
    """Собирает реальные сведения об окружении."""
    return {
        "os": platform.system(),
        "os_version": platform.release(),
        "architecture": platform.machine(),
        "python_version": sys.version.split()[0],
        "runtime": sys.executable,
        "checked_at": datetime.now().isoformat(),
    }


def get_capabilities():
    """Получает возможности из Capability Registry."""
    from tgbot.capabilities import get_registered_capabilities

    return get_registered_capabilities()


def get_self_profile():
    """Формирует актуальный технический профиль JARVIS."""
    from tgbot.inspector import get_system_inspection

    return {
        "identity": get_identity(),
        "environment": get_environment(),
        "capabilities": get_capabilities(),
        "system": get_system_inspection(),
    }
