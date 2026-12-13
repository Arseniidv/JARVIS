"""Computer Control Layer — contracts shared by all platforms."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class ApplicationInfo:
    """A discovered installed application."""

    name: str
    bundle_id: str
    path: str


@dataclass(frozen=True)
class ProcessInfo:
    pid: int
    name: str
    command: str


@dataclass(frozen=True)
class LaunchResult:
    """Outcome of an application launch attempt."""

    launched: bool
    app: ApplicationInfo | None
    pid: int | None
    detail: str


@dataclass(frozen=True)
class FileMatch:
    """A file-system search hit."""

    path: str
    name: str
    is_dir: bool


@dataclass(frozen=True)
class PathInfo:
    """Metadata for a resolved path."""

    path: str
    exists: bool
    is_dir: bool
    is_file: bool
    size: int | None
    modified: float | None


@dataclass(frozen=True)
class OpenResult:
    """Outcome of opening a file/URL with the default handler."""

    opened: bool
    path: str
    detail: str


@dataclass(frozen=True)
class WriteResult:
    """Outcome of a file-system mutation."""

    ok: bool
    path: str
    detail: str


@dataclass(frozen=True)
class TerminateResult:
    """Outcome of a process-termination attempt."""

    terminated: bool
    pid: int | None
    detail: str


class ComputerPlatform(Protocol):
    """Platform-specific computer control primitives."""

    def discover_applications(self, query: str | None = None) -> list[ApplicationInfo]:
        ...

    def launch_application(self, app: ApplicationInfo) -> LaunchResult:
        ...

    def find_process(self, name: str) -> ProcessInfo | None:
        ...

    def list_processes(self, limit: int = 50) -> list[ProcessInfo]:
        ...

    def terminate_process(self, pid: int) -> TerminateResult:
        ...

    def search_files(self, query: str, limit: int = 20) -> list[FileMatch]:
        ...

    def open_path(self, path: str) -> OpenResult:
        ...

    def create_directory(self, path: str) -> WriteResult:
        ...

    def write_file(self, path: str, content: str, overwrite: bool) -> WriteResult:
        ...

    def path_info(self, path: str) -> PathInfo:
        ...
