"""Tool system package with legacy compatibility exports.

The public imports ``from tgbot.tools import tool_defs, run_tool`` remain stable.
New registry/executor contracts live alongside this compatibility facade.
"""
from __future__ import annotations

from tgbot.tools.legacy import (
    run_tool,
    tool_defs,
)

__all__ = ["run_tool", "tool_defs"]
