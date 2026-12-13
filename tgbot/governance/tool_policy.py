
"""Trusted tool policy registry."""
from __future__ import annotations

from dataclasses import dataclass

from tgbot.governance.contracts import RiskLevel


@dataclass(frozen=True)
class ToolPolicy:
    operation: str
    risk_level: RiskLevel
    approval_required: bool
    # Cooperative cancellation: the executor must poll the cancel token
    # at safe points for this flag to mean anything.
    cancellable: bool = False


TOOL_POLICIES = {
    "get_self_profile": ToolPolicy("read", RiskLevel.LOW, False),
    "get_self_model": ToolPolicy("read", RiskLevel.LOW, False),
    "get_system_inspection": ToolPolicy("read", RiskLevel.LOW, False),
    "get_memory": ToolPolicy("read", RiskLevel.LOW, False),
    "system_status": ToolPolicy("read", RiskLevel.LOW, False),
    "get_weather": ToolPolicy("read", RiskLevel.LOW, False),
    "get_time": ToolPolicy("read", RiskLevel.LOW, False),
    "web_search": ToolPolicy("read", RiskLevel.LOW, False),
    "find_file": ToolPolicy("read", RiskLevel.LOW, False),
    "set_reminder": ToolPolicy("create", RiskLevel.MEDIUM, True),
    "create_event": ToolPolicy("create", RiskLevel.HIGH, True),
    "remember": ToolPolicy("write", RiskLevel.MEDIUM, True),
    "forget": ToolPolicy("delete", RiskLevel.CRITICAL, True),
    "run_git": ToolPolicy("execute", RiskLevel.HIGH, True),
    "build_project": ToolPolicy("execute", RiskLevel.HIGH, True,
                                cancellable=True),
    "computer_find_application": ToolPolicy("read", RiskLevel.LOW, False),
    "computer_is_running": ToolPolicy("read", RiskLevel.LOW, False),
    "computer_list_processes": ToolPolicy("read", RiskLevel.LOW, False),
    "computer_launch_application": ToolPolicy("launch", RiskLevel.LOW, False),
    "computer_activate_application": ToolPolicy("activate", RiskLevel.LOW, False),
    "computer_terminate_application": ToolPolicy("terminate", RiskLevel.HIGH, True),
    "computer_search_files": ToolPolicy("read", RiskLevel.LOW, False),
    "computer_open_file": ToolPolicy("open", RiskLevel.LOW, False),
    "computer_create_directory": ToolPolicy("create", RiskLevel.MEDIUM, True),
    "computer_create_file": ToolPolicy("create", RiskLevel.MEDIUM, True),
}


def get_tool_policy(tool_name):
    return TOOL_POLICIES.get(tool_name)
