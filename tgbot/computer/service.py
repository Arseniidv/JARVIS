"""ComputerControl service — resolution, launch orchestration, verification.

Channel-agnostic: Telegram, Flutter/API and future clients all reach this
through the unified tool executor (`tools.run_tool`), never directly.
"""

from __future__ import annotations

import os
from pathlib import Path

from tgbot.computer.base import ApplicationInfo, ComputerPlatform
from tgbot.computer.macos import get_platform
from tgbot.config import ALLOWED_ROOTS, BLOCKED_PATHS

_MAX_CANDIDATES = 5
_MAX_FILE_RESULTS = 10
_MAX_FILE_CONTENT = 256 * 1024

# Processes that must never be terminated through the agent, regardless of
# approval state. Matching is case-insensitive on the executable name.
_PROTECTED_PROCESSES = frozenset(
    {
        "kernel_task",
        "launchd",
        "windowserver",
        "loginwindow",
        "systemuiserver",
        "finder",
        "dock",
        "opendirectoryd",
        "securityd",
        "syspolicyd",
    }
)


class ComputerControl:
    def __init__(self, platform: ComputerPlatform | None = None):
        self._platform = platform or get_platform()

    @property
    def platform(self) -> ComputerPlatform:
        return self._platform

    def find_applications(self, query: str) -> dict:
        matches = self._platform.discover_applications(query)
        return {
            "query": query,
            "count": len(matches),
            "applications": [
                {
                    "name": app.name,
                    "bundle_id": app.bundle_id,
                    "path": app.path,
                }
                for app in matches[:_MAX_CANDIDATES]
            ],
        }

    def launch(self, name_or_query: str) -> dict:
        """Resolve an app name and launch it with verification.

        Ambiguous queries return candidates instead of guessing.
        """
        query = (name_or_query or "").strip()
        if not query:
            return {"status": "error", "message": "Empty application name"}

        matches = self._platform.discover_applications(query)
        if not matches:
            return {
                "status": "not_found",
                "message": f"Приложение «{query}» не найдено",
                "query": query,
            }
        if len(matches) > 1 and not self._is_exact(matches, query):
            return {
                "status": "ambiguous",
                "message": (
                    f"Найдено несколько приложений по «{query}» — "
                    "уточните название:"
                ),
                "candidates": [app.name for app in matches[:_MAX_CANDIDATES]],
            }

        app = self._pick(matches, query)
        result = self._platform.launch_application(app)
        return {
            "status": "launched" if result.launched else "failed",
            "app": app.name,
            "bundle_id": app.bundle_id,
            "path": app.path,
            "pid": result.pid,
            "verified": result.pid is not None,
            "detail": result.detail,
        }

    def is_running(self, name: str) -> dict:
        process = self._platform.find_process(name.strip())
        if process is None:
            return {"running": False, "name": name}
        return {
            "running": True,
            "name": process.name,
            "pid": process.pid,
            "command": process.command,
        }

    def list_processes(self, limit: int = 30) -> dict:
        processes = self._platform.list_processes(limit=limit)
        return {
            "count": len(processes),
            "processes": [
                {"pid": p.pid, "name": p.name, "command": p.command}
                for p in processes
            ],
        }

    def activate(self, name_or_query: str) -> dict:
        """Bring an already-installed app to the foreground."""
        query = (name_or_query or "").strip()
        if not query:
            return {"status": "error", "message": "Empty application name"}
        matches = self._platform.discover_applications(query)
        if not matches:
            return {
                "status": "not_found",
                "message": f"Приложение «{query}» не найдено",
                "query": query,
            }
        if len(matches) > 1 and not self._is_exact(matches, query):
            return {
                "status": "ambiguous",
                "message": (
                    f"Найдено несколько приложений по «{query}» — "
                    "уточните название:"
                ),
                "candidates": [app.name for app in matches[:_MAX_CANDIDATES]],
            }
        app = self._pick(matches, query)
        running = self._platform.find_process(app.name)
        if running is None:
            result = self.launch(app.name)
            result["activated"] = False
            return result
        # `open` on a running .app activates it without relaunching.
        open_result = self._platform.open_path(app.path)
        return {
            "status": "activated" if open_result.opened else "failed",
            "app": app.name,
            "pid": running.pid,
            "activated": open_result.opened,
            "detail": open_result.detail,
        }

    def terminate(self, name_or_query: str) -> dict:
        """Terminate a user process by name. System processes are denied
        before any signal is sent; the tool itself still requires
        governance approval upstream."""
        query = (name_or_query or "").strip()
        if not query:
            return {"status": "error", "message": "Empty process name"}
        process = self._platform.find_process(query)
        if process is None:
            return {
                "status": "not_running",
                "message": f"Процесс «{query}» не запущен",
                "query": query,
            }
        if process.name.lower() in _PROTECTED_PROCESSES:
            return {
                "status": "denied",
                "message": (
                    f"⛔ «{process.name}» — защищённый системный процесс, "
                    "завершение запрещено"
                ),
                "pid": process.pid,
            }
        result = self._platform.terminate_process(process.pid)
        return {
            "status": "terminated" if result.terminated else "failed",
            "name": process.name,
            "pid": process.pid,
            "detail": result.detail,
        }

    def search_files(self, query: str, limit: int = _MAX_FILE_RESULTS) -> dict:
        q = (query or "").strip()
        if not q:
            return {"status": "error", "message": "Empty search query"}
        matches = self._platform.search_files(q, limit=max(1, int(limit)))
        allowed = [m for m in matches if self._path_allowed(m.path)]
        return {
            "status": "ok",
            "query": q,
            "count": len(allowed),
            "files": [
                {"path": m.path, "name": m.name, "is_dir": m.is_dir}
                for m in allowed[:_MAX_FILE_RESULTS]
            ],
        }

    def open_file(self, path: str, workdir: str | None = None) -> dict:
        resolved, err = self._resolve(path, workdir, must_exist=False)
        if err:
            return {"status": "denied", "message": err}
        info = self._platform.path_info(str(resolved))
        if not info.exists:
            return {
                "status": "not_found",
                "message": f"Путь не найден: {resolved}",
                "path": str(resolved),
            }
        result = self._platform.open_path(str(resolved))
        return {
            "status": "opened" if result.opened else "failed",
            "path": str(resolved),
            "is_dir": info.is_dir,
            "detail": result.detail,
        }

    def create_directory(self, path: str, workdir: str | None = None) -> dict:
        resolved, err = self._resolve(path, workdir, must_exist=False)
        if err:
            return {"status": "denied", "message": err}
        result = self._platform.create_directory(str(resolved))
        return {
            "status": "created" if result.ok else "failed",
            "path": str(resolved),
            "detail": result.detail,
        }

    def create_file(
        self,
        path: str,
        content: str = "",
        workdir: str | None = None,
        overwrite: bool = False,
    ) -> dict:
        resolved, err = self._resolve(path, workdir, must_exist=False)
        if err:
            return {"status": "denied", "message": err}
        if len(content) > _MAX_FILE_CONTENT:
            return {
                "status": "error",
                "message": "Содержимое превышает лимит 256 КБ",
            }
        result = self._platform.write_file(
            str(resolved), content, overwrite=overwrite
        )
        return {
            "status": "created" if result.ok else "failed",
            "path": str(resolved),
            "detail": result.detail,
        }

    def path_info(self, path: str, workdir: str | None = None) -> dict:
        resolved, err = self._resolve(path, workdir)
        if err:
            return {"status": "denied", "message": err}
        info = self._platform.path_info(str(resolved))
        return {
            "status": "ok",
            "path": info.path,
            "exists": info.exists,
            "is_dir": info.is_dir,
            "is_file": info.is_file,
            "size": info.size,
            "modified": info.modified,
        }

    def _resolve(
        self, path: str, workdir: str | None, must_exist: bool = True
    ):
        """Expand + sandbox a user-supplied path. Returns (Path|None, err)."""
        raw = (path or "").strip()
        if not raw:
            return None, "Empty path"
        p = Path(os.path.expanduser(raw))
        if not p.is_absolute():
            base = Path(workdir).expanduser() if workdir else Path.cwd()
            p = base / p
        p = p.resolve()
        if not self._path_allowed(str(p)):
            return None, (
                f"Путь вне разрешённых зон ({', '.join(ALLOWED_ROOTS)})"
            )
        for bad in BLOCKED_PATHS:
            if bad in str(p):
                return None, "Доступ к этому пути запрещён"
        if must_exist and not p.exists():
            return None, f"Путь не найден: {p}"
        return p, None

    @staticmethod
    def _path_allowed(path: str) -> bool:
        # Roots are resolved too: /tmp is a symlink to /private/tmp on
        # macOS, and Path.resolve() rewrites the candidate path.
        for root in ALLOWED_ROOTS:
            if path.startswith(root):
                return True
            try:
                if path.startswith(str(Path(root).resolve())):
                    return True
            except OSError:
                continue
        return False

    @staticmethod
    def _is_exact(matches: list[ApplicationInfo], query: str) -> bool:
        q = query.lower()
        return any(app.name.lower() == q for app in matches)

    @staticmethod
    def _pick(matches: list[ApplicationInfo], query: str) -> ApplicationInfo:
        q = query.lower()
        for app in matches:
            if app.name.lower() == q:
                return app
        return matches[0]


_CONTROL: ComputerControl | None = None


def get_control() -> ComputerControl:
    global _CONTROL
    if _CONTROL is None:
        _CONTROL = ComputerControl()
    return _CONTROL
