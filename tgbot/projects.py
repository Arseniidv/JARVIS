"""Project Runtime — registration, indexing and search over local code.

Stores project registrations and a file index in SQLite. Indexing walks
the project tree (skipping VCS/dependency dirs and binaries), records
per-file language/size, and derives a lightweight architecture summary
from manifests and directory layout. Search is substring matching over
indexed files with size caps — honest text search, not semantic.
"""
from __future__ import annotations

import json
import os
import sqlite3
import threading
import time
import uuid
from pathlib import Path

from tgbot.config import PROJECTS_DB_PATH

_INDEXING = "indexing"
_READY = "ready"
_FAILED = "failed"

_MAX_FILES = 20000
_MAX_FILE_BYTES = 512 * 1024
_MAX_SEARCH_RESULTS = 100
_MAX_SEARCH_FILE_BYTES = 256 * 1024

_SKIP_DIRS = {
    ".git", ".svn", ".hg", "node_modules", "__pycache__", ".venv", "venv",
    ".idea", ".vscode", "dist", "build", ".next", ".dart_tool", "Pods",
    ".gradle", "DerivedData", ".cache", "vendor", "target",
}
_SKIP_EXT = {
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".icns", ".pdf",
    ".zip", ".tar", ".gz", ".dmg", ".so", ".dylib", ".o", ".a", ".pyc",
    ".class", ".jar", ".wasm", ".mp3", ".mp4", ".mov", ".woff", ".woff2",
    ".ttf", ".otf", ".db", ".sqlite", ".bin", ".exe", ".dll",
}

_LANG_BY_EXT = {
    ".py": "python", ".js": "javascript", ".jsx": "javascript",
    ".ts": "typescript", ".tsx": "typescript", ".dart": "dart",
    ".swift": "swift", ".m": "objective-c", ".mm": "objective-c",
    ".c": "c", ".h": "c", ".cpp": "cpp", ".hpp": "cpp", ".cc": "cpp",
    ".rs": "rust", ".go": "go", ".java": "java", ".kt": "kotlin",
    ".rb": "ruby", ".php": "php", ".html": "html", ".css": "css",
    ".scss": "css", ".json": "json", ".yaml": "yaml", ".yml": "yaml",
    ".toml": "toml", ".md": "markdown", ".sh": "shell", ".sql": "sql",
    ".vue": "vue", ".lua": "lua", ".ex": "elixir", ".exs": "elixir",
}

_MANIFESTS = {
    "package.json": "node",
    "pubspec.yaml": "flutter",
    "pyproject.toml": "python",
    "requirements.txt": "python",
    "setup.py": "python",
    "Package.swift": "swift",
    "Cargo.toml": "rust",
    "go.mod": "go",
    "pom.xml": "java",
    "build.gradle": "java",
    "pubspec.lock": "flutter",
}

_ENTRY_CANDIDATES = {
    "python": ["main.py", "app.py", "__main__.py", "manage.py"],
    "javascript": ["index.js", "index.ts", "main.js", "main.ts",
                   "app.js", "server.js"],
    "typescript": ["index.ts", "main.ts", "index.tsx", "main.tsx"],
    "dart": ["main.dart", "app.dart"],
    "swift": ["main.swift", "App.swift", "AppDelegate.swift"],
    "rust": ["main.rs", "lib.rs"],
    "go": ["main.go"],
    "java": ["Main.java", "Application.java"],
}


def _language_for(path: Path) -> str:
    return _LANG_BY_EXT.get(path.suffix.lower(), "other")


def _iter_project_files(root: Path):
    """Yield (relative_path, absolute_path, size) for indexable files."""
    count = 0
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in _SKIP_DIRS
                       and not d.startswith(".git")]
        for name in filenames:
            if count >= _MAX_FILES:
                return
            path = Path(dirpath) / name
            try:
                if path.is_symlink():
                    continue
                size = path.stat().st_size
            except OSError:
                continue
            if size > _MAX_FILE_BYTES:
                continue
            if path.suffix.lower() in _SKIP_EXT:
                continue
            count += 1
            yield path.relative_to(root).as_posix(), path, size


class ProjectStore:
    """SQLite-backed project registry and file index."""

    def __init__(self, db_path=None):
        path = str(db_path or PROJECTS_DB_PATH)
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS projects("
            "id TEXT PRIMARY KEY,"
            "user_id TEXT NOT NULL,"
            "name TEXT NOT NULL,"
            "path TEXT NOT NULL,"
            "status TEXT NOT NULL,"
            "error TEXT,"
            "file_count INTEGER DEFAULT 0,"
            "indexed_at REAL,"
            "created_at REAL NOT NULL)"
        )
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS project_files("
            "project_id TEXT NOT NULL,"
            "path TEXT NOT NULL,"
            "size INTEGER NOT NULL,"
            "lang TEXT NOT NULL,"
            "mtime REAL,"
            "PRIMARY KEY(project_id, path))"
        )
        self._db.commit()

    def insert_project(self, record: dict) -> None:
        self._db.execute(
            "INSERT INTO projects(id,user_id,name,path,status,error,"
            "file_count,indexed_at,created_at) "
            "VALUES(?,?,?,?,?,?,?,?,?)",
            (record["id"], record["user_id"], record["name"],
             record["path"], record["status"], record.get("error"),
             record.get("file_count", 0), record.get("indexed_at"),
             record["created_at"]),
        )
        self._db.commit()

    def get(self, project_id: str):
        row = self._db.execute(
            "SELECT * FROM projects WHERE id=?", (project_id,)
        ).fetchone()
        return self._row_to_project(row) if row else None

    def list(self, user_id: str):
        rows = self._db.execute(
            "SELECT * FROM projects WHERE user_id=? ORDER BY created_at",
            (str(user_id),),
        ).fetchall()
        return [self._row_to_project(r) for r in rows]

    def update(self, project_id: str, fields: dict) -> None:
        cols = ",".join(f"{k}=?" for k in fields)
        self._db.execute(
            f"UPDATE projects SET {cols} WHERE id=?",
            (*fields.values(), project_id),
        )
        self._db.commit()

    def delete(self, project_id: str) -> None:
        self._db.execute(
            "DELETE FROM project_files WHERE project_id=?", (project_id,)
        )
        self._db.execute(
            "DELETE FROM projects WHERE id=?", (project_id,)
        )
        self._db.commit()

    def replace_files(self, project_id: str, files: list[dict]) -> None:
        self._db.execute(
            "DELETE FROM project_files WHERE project_id=?", (project_id,)
        )
        self._db.executemany(
            "INSERT OR REPLACE INTO project_files"
            "(project_id,path,size,lang,mtime) VALUES(?,?,?,?,?)",
            [(project_id, f["path"], f["size"], f["lang"], f["mtime"])
             for f in files],
        )
        self._db.commit()

    def files(self, project_id: str, prefix: str = "",
              limit: int = 2000):
        if prefix:
            rows = self._db.execute(
                "SELECT path,size,lang,mtime FROM project_files "
                "WHERE project_id=? AND path LIKE ? "
                "ORDER BY path LIMIT ?",
                (project_id, prefix + "%", limit),
            ).fetchall()
        else:
            rows = self._db.execute(
                "SELECT path,size,lang,mtime FROM project_files "
                "WHERE project_id=? ORDER BY path LIMIT ?",
                (project_id, limit),
            ).fetchall()
        return [{"path": r[0], "size": r[1], "lang": r[2],
                 "mtime": r[3]} for r in rows]

    def search_files(self, project_id: str, needle: str,
                     limit: int = _MAX_SEARCH_RESULTS):
        like = f"%{needle}%"
        rows = self._db.execute(
            "SELECT path,size,lang FROM project_files "
            "WHERE project_id=? AND lower(path) LIKE lower(?) "
            "ORDER BY path LIMIT ?",
            (project_id, like, limit * 4),
        ).fetchall()
        return [{"path": r[0], "size": r[1], "lang": r[2]}
                for r in rows[:limit]]

    @staticmethod
    def _row_to_project(row) -> dict:
        keys = ("id", "user_id", "name", "path", "status", "error",
                "file_count", "indexed_at", "created_at")
        return dict(zip(keys, row))


class ProjectManager:
    """Project lifecycle: register → index → analyze → search."""

    def __init__(self, db_path=None, store=None):
        self._store = store or ProjectStore(db_path)
        self._lock = threading.Lock()
        self._indexing: set[str] = set()

    def register(self, *, user_id, name: str, path: str) -> dict:
        root = Path(path).expanduser()
        if not root.is_dir():
            raise ValueError(f"Not a directory: {path}")
        now = time.time()
        project = {
            "id": uuid.uuid4().hex,
            "user_id": str(user_id),
            "name": name or root.name,
            "path": str(root),
            "status": _INDEXING,
            "error": None,
            "file_count": 0,
            "indexed_at": None,
            "created_at": now,
        }
        with self._lock:
            self._store.insert_project(project)
        self.reindex(project["id"])
        return self._store.get(project["id"])

    def reindex(self, project_id: str) -> None:
        """(Re)build the file index. Synchronous — bounded by caps."""
        project = self._store.get(project_id)
        if project is None:
            return
        root = Path(project["path"])
        files = []
        try:
            if not root.is_dir():
                raise ValueError(f"Not a directory: {root}")
            for rel, path, size in _iter_project_files(root):
                try:
                    mtime = path.stat().st_mtime
                except OSError:
                    mtime = None
                files.append({
                    "path": rel,
                    "size": size,
                    "lang": _language_for(Path(rel)),
                    "mtime": mtime,
                })
            self._store.replace_files(project_id, files)
            self._store.update(project_id, {
                "status": _READY,
                "error": None,
                "file_count": len(files),
                "indexed_at": time.time(),
            })
        except Exception as exc:
            self._store.update(project_id, {
                "status": _FAILED,
                "error": str(exc)[:500],
            })

    def get(self, project_id: str, user_id: str):
        project = self._store.get(project_id)
        if project is None or project["user_id"] != str(user_id):
            return None
        return project

    def list(self, user_id: str):
        return self._store.list(user_id)

    def delete(self, project_id: str, user_id: str) -> bool:
        project = self.get(project_id, user_id)
        if project is None:
            return False
        self._store.delete(project_id)
        return True

    def tree(self, project_id: str, user_id: str,
             prefix: str = "", limit: int = 2000) -> dict | None:
        if self.get(project_id, user_id) is None:
            return None
        files = self._store.files(project_id, prefix=prefix,
                                  limit=limit)
        dirs = {}
        for f in files:
            parts = f["path"].split("/")
            for i in range(1, len(parts)):
                d = "/".join(parts[:i])
                dirs[d] = dirs.get(d, 0) + 1
        return {"files": files, "directories": sorted(dirs)}

    def analysis(self, project_id: str, user_id: str) -> dict | None:
        project = self.get(project_id, user_id)
        if project is None:
            return None
        files = self._store.files(project_id, limit=20000)
        langs: dict[str, int] = {}
        total_size = 0
        manifests = []
        top_dirs: dict[str, int] = {}
        entries = set()
        root = Path(project["path"])
        indexed_paths = {f["path"] for f in files}
        for f in files:
            langs[f["lang"]] = langs.get(f["lang"], 0) + 1
            total_size += f["size"]
            top = f["path"].split("/", 1)[0]
            if "/" in f["path"]:
                top_dirs[top] = top_dirs.get(top, 0) + 1
            base = f["path"].rsplit("/", 1)[-1]
            if base in _MANIFESTS:
                manifests.append({"file": f["path"],
                                  "ecosystem": _MANIFESTS[base]})
        for lang, candidates in _ENTRY_CANDIDATES.items():
            for cand in candidates:
                if cand in indexed_paths or any(
                        p.endswith("/" + cand) for p in indexed_paths):
                    entries.add(cand)
        readme = next((f["path"] for f in files
                       if f["path"].lower().startswith("readme")), None)
        return {
            "project_id": project_id,
            "file_count": project["file_count"],
            "total_bytes": total_size,
            "languages": dict(sorted(
                langs.items(), key=lambda kv: -kv[1])),
            "manifests": manifests,
            "entry_candidates": sorted(entries),
            "readme": readme,
            "top_directories": dict(sorted(
                top_dirs.items(), key=lambda kv: -kv[1])[:15]),
            "indexed_at": project["indexed_at"],
            "status": project["status"],
        }

    def search(self, project_id: str, user_id: str, query: str,
               limit: int = _MAX_SEARCH_RESULTS) -> dict | None:
        """Text search: filename matches + content substring matches."""
        project = self.get(project_id, user_id)
        if project is None:
            return None
        query = (query or "").strip()
        if not query:
            return {"query": query, "results": []}
        root = Path(project["path"])
        results = []
        seen = set()

        # 1) filename matches from the index
        for f in self._store.search_files(project_id, query,
                                          limit=limit):
            results.append({"path": f["path"], "kind": "filename",
                            "line": None, "snippet": None})
            seen.add(f["path"])
            if len(results) >= limit:
                return {"query": query, "results": results}

        # 2) content matches — scan indexed files, capped
        needle = query.lower()
        for f in self._store.files(project_id, limit=20000):
            if len(results) >= limit:
                break
            if f["path"] in seen or f["size"] > _MAX_SEARCH_FILE_BYTES:
                continue
            if f["lang"] in ("image", "binary"):
                continue
            try:
                text = (root / f["path"]).read_text(
                    encoding="utf-8", errors="replace")
            except (OSError, UnicodeError):
                continue
            for lineno, line in enumerate(text.splitlines(), 1):
                if needle in line.lower():
                    results.append({
                        "path": f["path"],
                        "kind": "content",
                        "line": lineno,
                        "snippet": line.strip()[:200],
                    })
                    seen.add(f["path"])
                    break  # one hit per file keeps results diverse
            if len(results) >= limit:
                break
        return {"query": query, "results": results[:limit]}


PROJECTS = ProjectManager()
