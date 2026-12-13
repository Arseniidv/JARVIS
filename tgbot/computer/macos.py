"""macOS implementation of the Computer Control Layer.

Uses native macOS mechanisms only: filesystem scan of standard app
directories, Spotlight (`mdfind`) as a supplement, `/usr/bin/open` for
launching, and `pgrep`/`ps`/`PlistBuddy` for process inspection. No shell
strings are ever passed to a shell — every call is an argv list.
"""

from __future__ import annotations

import os
import signal
import subprocess
import time
from pathlib import Path

from tgbot.computer.base import (
    ApplicationInfo,
    FileMatch,
    LaunchResult,
    OpenResult,
    PathInfo,
    ProcessInfo,
    TerminateResult,
    WriteResult,
)

_APP_DIRS = (
    Path("/Applications"),
    Path.home() / "Applications",
    Path("/System/Applications"),
    Path("/System/Applications/Utilities"),
)

_DISCOVERY_CACHE_TTL = 300.0
_discovery_cache: tuple[float, list[ApplicationInfo]] | None = None


def _run(args: list[str], timeout: int = 15) -> subprocess.CompletedProcess:
    return subprocess.run(
        args,
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )


def _bundle_id(app_path: Path) -> str:
    plist = app_path / "Contents" / "Info.plist"
    if not plist.exists():
        return ""
    try:
        result = _run(
            [
                "/usr/libexec/PlistBuddy",
                "-c",
                "Print :CFBundleIdentifier",
                str(plist),
            ],
            timeout=5,
        )
        return result.stdout.strip() if result.returncode == 0 else ""
    except Exception:
        return ""


def _scan_dirs() -> list[ApplicationInfo]:
    apps: dict[str, ApplicationInfo] = {}
    for directory in _APP_DIRS:
        try:
            entries = list(os.scandir(directory))
        except OSError:
            continue
        for entry in entries:
            if not entry.name.endswith(".app"):
                continue
            path = Path(entry.path)
            name = entry.name[: -len(".app")]
            apps[name.lower()] = ApplicationInfo(
                name=name,
                bundle_id="",
                path=str(path),
            )
    return sorted(apps.values(), key=lambda a: a.name.lower())


def _scan_mdfind() -> list[ApplicationInfo]:
    try:
        result = _run(
            [
                "mdfind",
                "kMDItemKind == 'Application'",
            ],
            timeout=10,
        )
    except Exception:
        return []
    apps: dict[str, ApplicationInfo] = {}
    for line in result.stdout.splitlines():
        line = line.strip()
        if not line.endswith(".app"):
            continue
        path = Path(line)
        name = path.name[: -len(".app")]
        apps.setdefault(
            name.lower(),
            ApplicationInfo(name=name, bundle_id="", path=str(path)),
        )
    return list(apps.values())


def _discover_all() -> list[ApplicationInfo]:
    global _discovery_cache
    now = time.time()
    if (
        _discovery_cache is not None
        and now - _discovery_cache[0] < _DISCOVERY_CACHE_TTL
    ):
        return _discovery_cache[1]
    merged: dict[str, ApplicationInfo] = {}
    for app in _scan_dirs() + _scan_mdfind():
        merged.setdefault(app.name.lower(), app)
    apps = sorted(merged.values(), key=lambda a: a.name.lower())
    _discovery_cache = (now, apps)
    return apps


def _match(query: str, apps: list[ApplicationInfo]) -> list[ApplicationInfo]:
    q = query.strip().lower()
    if not q:
        return []
    exact = [a for a in apps if a.name.lower() == q]
    if exact:
        return exact
    return [
        a
        for a in apps
        if q in a.name.lower() or q in a.path.lower()
    ]


def _parse_pid_comm_line(line: str) -> ProcessInfo | None:
    """Parse `ps -axo pid=,comm=` output: 'PID /path/to/executable'."""
    parts = line.strip().split(None, 1)
    if len(parts) < 2:
        return None
    try:
        pid = int(parts[0])
    except ValueError:
        return None
    command = parts[1].strip()
    name = Path(command).name
    return ProcessInfo(pid=pid, name=name, command=command)


class MacOSComputer:
    """Computer control primitives for macOS."""

    def discover_applications(
        self, query: str | None = None
    ) -> list[ApplicationInfo]:
        apps = _discover_all()
        if query:
            apps = _match(query, apps)
        # Fill bundle ids lazily only for matched results to stay fast.
        return [
            ApplicationInfo(
                name=app.name,
                bundle_id=_bundle_id(Path(app.path)) or app.bundle_id,
                path=app.path,
            )
            for app in apps[:50]
        ]

    def launch_application(self, app: ApplicationInfo) -> LaunchResult:
        try:
            result = _run(["/usr/bin/open", app.path], timeout=15)
        except Exception as exc:
            return LaunchResult(
                launched=False,
                app=app,
                pid=None,
                detail=f"open failed: {exc}",
            )
        if result.returncode != 0:
            detail = (result.stderr or result.stdout or "").strip()
            # Fallback: launch by bundle id when the path form fails.
            if app.bundle_id:
                fallback = _run(
                    ["/usr/bin/open", "-b", app.bundle_id], timeout=15
                )
                if fallback.returncode == 0:
                    result = fallback
                    detail = ""
            if result.returncode != 0:
                return LaunchResult(
                    launched=False,
                    app=app,
                    pid=None,
                    detail=detail or "open returned non-zero",
                )
        pid = self._wait_for_process(app.name, timeout=6.0)
        if pid is not None:
            return LaunchResult(
                launched=True, app=app, pid=pid, detail="process detected"
            )
        return LaunchResult(
            launched=True,
            app=app,
            pid=None,
            detail="open accepted; process not yet detected",
        )

    def _wait_for_process(self, name: str, timeout: float) -> int | None:
        deadline = time.time() + timeout
        while time.time() < deadline:
            process = self.find_process(name)
            if process is not None:
                return process.pid
            time.sleep(0.5)
        return None

    def find_process(self, name: str) -> ProcessInfo | None:
        """Find a running process by app/process name via `ps`."""
        needle = name.strip().lower()
        if not needle:
            return None
        try:
            result = _run(["ps", "-axo", "pid=,comm="], timeout=10)
        except Exception:
            return None
        if result.returncode != 0:
            return None
        fallback: ProcessInfo | None = None
        for line in result.stdout.splitlines():
            process = _parse_pid_comm_line(line)
            if process is None:
                continue
            comm = process.name.lower()
            if comm == needle or comm.startswith(needle):
                return process
            if needle in comm and fallback is None:
                fallback = process
        return fallback

    def list_processes(self, limit: int = 50) -> list[ProcessInfo]:
        try:
            result = _run(
                ["ps", "-axo", "pid=,rss=,comm="],
                timeout=15,
            )
        except Exception:
            return []
        rows = []
        for line in result.stdout.splitlines():
            parts = line.strip().split(None, 2)
            if len(parts) < 3:
                continue
            try:
                pid = int(parts[0])
                rss = int(parts[1])
            except ValueError:
                continue
            rows.append(
                (
                    rss,
                    ProcessInfo(
                        pid=pid,
                        name=Path(parts[2].strip()).name,
                        command=parts[2].strip(),
                    ),
                )
            )
        rows.sort(key=lambda item: item[0], reverse=True)
        return [process for _, process in rows[: max(1, limit)]]

    def terminate_process(self, pid: int) -> TerminateResult:
        """Graceful SIGTERM to a single pid, then verify exit."""
        try:
            os.kill(pid, signal.SIGTERM)
        except ProcessLookupError:
            return TerminateResult(
                terminated=True, pid=pid, detail="process already gone"
            )
        except PermissionError:
            return TerminateResult(
                terminated=False,
                pid=pid,
                detail="permission denied",
            )
        except Exception as exc:
            return TerminateResult(
                terminated=False, pid=pid, detail=str(exc)
            )
        deadline = time.time() + 5.0
        while time.time() < deadline:
            state = self._process_state(pid)
            if state is None or state.startswith("Z"):
                # Gone, or a zombie awaiting reap by its parent.
                return TerminateResult(
                    terminated=True, pid=pid, detail="process exited"
                )
            time.sleep(0.25)
        return TerminateResult(
            terminated=False,
            pid=pid,
            detail="process still running after SIGTERM",
        )

    @staticmethod
    def _process_state(pid: int) -> str | None:
        """Return the `ps` state letter for pid, or None if gone."""
        try:
            result = _run(
                ["ps", "-o", "stat=", "-p", str(pid)], timeout=5
            )
        except Exception:
            return None
        if result.returncode != 0:
            return None
        stat = result.stdout.strip()
        return stat[0] if stat else None

    def search_files(self, query: str, limit: int = 20) -> list[FileMatch]:
        """Spotlight name search (`mdfind -name`) with home-dir fallback."""
        q = query.strip()
        if not q:
            return []
        paths: list[str] = []
        try:
            result = _run(["mdfind", "-name", q], timeout=15)
            if result.returncode == 0:
                paths = [
                    line.strip()
                    for line in result.stdout.splitlines()
                    if line.strip()
                ]
        except Exception:
            paths = []
        if not paths:
            for root_name in ("Downloads", "Desktop", "Documents"):
                root = Path.home() / root_name
                if not root.is_dir():
                    continue
                try:
                    result = _run(
                        [
                            "find",
                            str(root),
                            "-iname",
                            f"*{q}*",
                            "-not",
                            "-path",
                            "*/.*",
                        ],
                        timeout=20,
                    )
                    paths.extend(
                        line.strip()
                        for line in result.stdout.splitlines()
                        if line.strip()
                    )
                except Exception:
                    continue
                if len(paths) >= limit:
                    break
        matches = []
        for raw in paths[: max(1, limit)]:
            p = Path(raw)
            try:
                is_dir = p.is_dir()
            except OSError:
                is_dir = False
            matches.append(
                FileMatch(path=raw, name=p.name, is_dir=is_dir)
            )
        return matches

    def open_path(self, path: str) -> OpenResult:
        """Open an absolute path/URL with the default macOS handler."""
        try:
            result = _run(["/usr/bin/open", path], timeout=15)
        except Exception as exc:
            return OpenResult(opened=False, path=path, detail=str(exc))
        if result.returncode != 0:
            detail = (result.stderr or result.stdout or "").strip()
            return OpenResult(
                opened=False, path=path, detail=detail or "open failed"
            )
        return OpenResult(opened=True, path=path, detail="opened")

    def create_directory(self, path: str) -> WriteResult:
        p = Path(path)
        try:
            p.mkdir(parents=True, exist_ok=False)
        except FileExistsError:
            return WriteResult(
                ok=False, path=path, detail="already exists"
            )
        except Exception as exc:
            return WriteResult(ok=False, path=path, detail=str(exc))
        return WriteResult(ok=True, path=path, detail="created")

    def write_file(
        self, path: str, content: str, overwrite: bool
    ) -> WriteResult:
        p = Path(path)
        if p.exists() and not overwrite:
            return WriteResult(
                ok=False, path=path, detail="file exists (overwrite=False)"
            )
        try:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(content, encoding="utf-8")
        except Exception as exc:
            return WriteResult(ok=False, path=path, detail=str(exc))
        return WriteResult(ok=True, path=path, detail="written")

    def path_info(self, path: str) -> PathInfo:
        p = Path(path)
        try:
            st = p.stat()
        except OSError:
            return PathInfo(
                path=path,
                exists=False,
                is_dir=False,
                is_file=False,
                size=None,
                modified=None,
            )
        return PathInfo(
            path=path,
            exists=True,
            is_dir=p.is_dir(),
            is_file=p.is_file(),
            size=st.st_size if p.is_file() else None,
            modified=st.st_mtime,
        )


_PLATFORM: MacOSComputer | None = None


def get_platform() -> MacOSComputer:
    """Return the platform computer-control implementation."""
    global _PLATFORM
    if _PLATFORM is None:
        _PLATFORM = MacOSComputer()
    return _PLATFORM
