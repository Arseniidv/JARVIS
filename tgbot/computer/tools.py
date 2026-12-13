"""Tool definitions exposing Computer Control through the unified executor.

Every call goes through ``tools.run_tool`` → Governance → audit. These
definitions are merged into the legacy ``tool_defs()`` list so both the
Groq function-calling path and the Core ToolRegistry see them.
"""

from __future__ import annotations

import json


def computer_tool_defs() -> list[dict]:
    return [
        {
            "type": "function",
            "function": {
                "name": "computer_find_application",
                "description": (
                    "Найти установленное приложение на компьютере "
                    "по названию или частичному совпадению"
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "query": {
                            "type": "string",
                            "description": "Название или часть названия приложения",
                        }
                    },
                    "required": ["query"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "computer_launch_application",
                "description": (
                    "Запустить установленное приложение на компьютере "
                    "и проверить результат"
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "name": {
                            "type": "string",
                            "description": "Название приложения, например Telegram или Safari",
                        }
                    },
                    "required": ["name"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "computer_is_running",
                "description": "Проверить, запущено ли приложение или процесс",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "name": {
                            "type": "string",
                            "description": "Название приложения или процесса",
                        }
                    },
                    "required": ["name"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "computer_list_processes",
                "description": (
                    "Список самых ресурсоёмких процессов на компьютере"
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "limit": {
                            "type": "integer",
                            "description": "Максимум процессов (по умолчанию 30)",
                        }
                    },
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "computer_activate_application",
                "description": (
                    "Переключиться на уже установленное приложение "
                    "(вывести его окно на передний план)"
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "name": {
                            "type": "string",
                            "description": "Название приложения",
                        }
                    },
                    "required": ["name"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "computer_terminate_application",
                "description": (
                    "Завершить запущенное приложение или процесс. "
                    "Требует подтверждения пользователя. "
                    "Системные процессы завершить нельзя."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "name": {
                            "type": "string",
                            "description": "Название приложения или процесса",
                        }
                    },
                    "required": ["name"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "computer_search_files",
                "description": (
                    "Найти файлы и папки на компьютере по имени "
                    "(Spotlight)"
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "query": {
                            "type": "string",
                            "description": "Имя файла или часть имени",
                        },
                        "limit": {
                            "type": "integer",
                            "description": "Максимум результатов (по умолчанию 10)",
                        },
                    },
                    "required": ["query"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "computer_open_file",
                "description": (
                    "Открыть файл или папку в приложении по умолчанию. "
                    "Путь должен находиться в разрешённых зонах "
                    "(домашняя папка, /tmp, /Volumes)"
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "path": {
                            "type": "string",
                            "description": "Путь к файлу или папке",
                        }
                    },
                    "required": ["path"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "computer_create_directory",
                "description": (
                    "Создать папку на компьютере. "
                    "Требует подтверждения пользователя."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "path": {
                            "type": "string",
                            "description": "Полный или относительный путь новой папки",
                        }
                    },
                    "required": ["path"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "computer_create_file",
                "description": (
                    "Создать текстовый файл с содержимым. "
                    "Требует подтверждения пользователя."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "path": {
                            "type": "string",
                            "description": "Путь к новому файлу",
                        },
                        "content": {
                            "type": "string",
                            "description": "Текстовое содержимое файла",
                        },
                        "overwrite": {
                            "type": "boolean",
                            "description": "Перезаписать существующий файл (по умолчанию false)",
                        },
                    },
                    "required": ["path"],
                },
            },
        },
    ]


def run_computer_tool(name: str, args: dict, ctx: dict | None = None) -> str:
    """Execute a computer-control tool. Called only via run_tool
    (post-governance)."""
    from tgbot.computer import get_control

    control = get_control()
    args = args or {}
    try:
        if name == "computer_find_application":
            return json.dumps(
                control.find_applications(str(args.get("query", ""))),
                ensure_ascii=False,
            )
        if name == "computer_launch_application":
            return json.dumps(
                control.launch(str(args.get("name", ""))),
                ensure_ascii=False,
            )
        if name == "computer_is_running":
            return json.dumps(
                control.is_running(str(args.get("name", ""))),
                ensure_ascii=False,
            )
        if name == "computer_list_processes":
            try:
                limit = int(args.get("limit") or 30)
            except (TypeError, ValueError):
                limit = 30
            return json.dumps(
                control.list_processes(limit=limit),
                ensure_ascii=False,
            )
        if name == "computer_activate_application":
            return json.dumps(
                control.activate(str(args.get("name", ""))),
                ensure_ascii=False,
            )
        if name == "computer_terminate_application":
            return json.dumps(
                control.terminate(str(args.get("name", ""))),
                ensure_ascii=False,
            )
        if name == "computer_search_files":
            try:
                limit = int(args.get("limit") or 10)
            except (TypeError, ValueError):
                limit = 10
            return json.dumps(
                control.search_files(str(args.get("query", "")), limit),
                ensure_ascii=False,
            )
        workdir = (ctx or {}).get("state", {}).get("workdir") if ctx else None
        if name == "computer_open_file":
            return json.dumps(
                control.open_file(str(args.get("path", "")), workdir),
                ensure_ascii=False,
            )
        if name == "computer_create_directory":
            return json.dumps(
                control.create_directory(str(args.get("path", "")), workdir),
                ensure_ascii=False,
            )
        if name == "computer_create_file":
            return json.dumps(
                control.create_file(
                    str(args.get("path", "")),
                    str(args.get("content", "") or ""),
                    workdir,
                    overwrite=bool(args.get("overwrite")),
                ),
                ensure_ascii=False,
            )
        return f"Неизвестный computer-инструмент: {name}"
    except Exception as exc:
        return f"Ошибка computer-инструмента {name}: {exc}"
