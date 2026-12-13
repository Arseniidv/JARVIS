
"""Catalog publication for the existing legacy tool surface."""
from __future__ import annotations

from tgbot.domain.types import RiskLevel
from tgbot.tools.contracts import RetryPolicy, ToolDefinition
from tgbot.tools.legacy import tool_defs


_RISK_BY_TOOL = {
    "system_status": RiskLevel.LOW,
    "get_weather": RiskLevel.LOW,
    "get_time": RiskLevel.LOW,
    "web_search": RiskLevel.LOW,
    "find_file": RiskLevel.LOW,
    "get_self_profile": RiskLevel.LOW,
    "get_system_inspection": RiskLevel.LOW,
    "get_self_model": RiskLevel.LOW,
    "get_memory": RiskLevel.LOW,
    "set_reminder": RiskLevel.MEDIUM,
    "create_event": RiskLevel.MEDIUM,
    "remember": RiskLevel.MEDIUM,
    "forget": RiskLevel.HIGH,
    "run_git": RiskLevel.HIGH,
    "build_project": RiskLevel.HIGH,
    "get_memory": RiskLevel.LOW,
    "computer_find_application": RiskLevel.LOW,
    "computer_is_running": RiskLevel.LOW,
    "computer_list_processes": RiskLevel.LOW,
    "computer_launch_application": RiskLevel.LOW,
    "computer_activate_application": RiskLevel.LOW,
    "computer_terminate_application": RiskLevel.HIGH,
    "computer_search_files": RiskLevel.LOW,
    "computer_open_file": RiskLevel.LOW,
    "computer_create_directory": RiskLevel.MEDIUM,
    "computer_create_file": RiskLevel.MEDIUM,
}

_PERMISSION_BY_TOOL = {
    "system_status": "system.read",
    "get_weather": "weather.read",
    "get_time": "time.read",
    "web_search": "web.search",
    "find_file": "filesystem.read",
    "get_self_profile": "self.read",
    "get_system_inspection": "system.inspect",
    "get_self_model": "self.read",
    "get_memory": "memory.read",
    "set_reminder": "reminder.create",
    "create_event": "calendar.create",
    "remember": "memory.write",
    "forget": "memory.delete",
    "run_git": "development.execute",
    "build_project": "development.execute",
    "get_memory": "memory.read",
    "computer_find_application": "computer.read",
    "computer_is_running": "computer.read",
    "computer_list_processes": "computer.read",
    "computer_launch_application": "computer.launch",
    "computer_activate_application": "computer.launch",
    "computer_terminate_application": "computer.terminate",
    "computer_search_files": "computer.read",
    "computer_open_file": "computer.read",
    "computer_create_directory": "computer.write",
    "computer_create_file": "computer.write",
}


def build_legacy_tool_definitions() -> tuple[ToolDefinition, ...]:
    """Return immutable definitions for every published legacy tool."""
    definitions = []

    for tool in tool_defs():
        function = tool["function"]
        name = function["name"]

        definitions.append(
            ToolDefinition(
                name=name,
                version="1.0.0",
                description=function["description"],
                input_schema=function["parameters"],
                output_schema={"type": "object"},
                permission=_PERMISSION_BY_TOOL[name],
                risk_level=_RISK_BY_TOOL[name],
                timeout_seconds=30,
                retry_policy=RetryPolicy(),
                idempotent=name not in {
                    "set_reminder",
                    "create_event",
                    "remember",
                    "forget",
                    "run_git",
                    "build_project",
                    "computer_terminate_application",
                    "computer_create_directory",
                    "computer_create_file",
                },
                adapter_key=f"legacy:{name}",
            )
        )

    return tuple(definitions)
