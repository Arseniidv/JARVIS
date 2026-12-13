"""Единая актуальная модель самого JARVIS."""
from __future__ import annotations

from tgbot.charter import get_charter
from tgbot.diagnostics import get_diagnostics
from tgbot.identity import get_identity
from tgbot.capabilities import get_registered_capabilities
from tgbot.inspector import get_system_inspection


def get_self_model():
    """Объединяет identity, charter, capabilities и реальное состояние."""
    return {
        "identity": get_identity(),
        "operating_charter": get_charter(),
        "capabilities": get_registered_capabilities(),
        "system": get_system_inspection(),
        "diagnostics": get_diagnostics(),
    }
