"""API configuration from environment and existing JARVIS config."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from tgbot.config import read_env_file


@dataclass(frozen=True)
class ApiConfig:
    bot_token: str
    session_secret: str
    allowed_origins: tuple[str, ...]
    db_path: str
    state_root: str
    session_ttl_seconds: int
    init_data_ttl_seconds: int


def load_api_config() -> ApiConfig:
    cfg = read_env_file()
    bot_token = (
        os.environ.get("TELEGRAM_BOT_TOKEN")
        or cfg.get("TELEGRAM_BOT_TOKEN")
        or ""
    )
    session_secret = (
        os.environ.get("JARVIS_API_SESSION_SECRET")
        or cfg.get("JARVIS_API_SESSION_SECRET")
    )
    if not bot_token:
        raise RuntimeError("TELEGRAM_BOT_TOKEN is required")
    if not session_secret:
        raise RuntimeError("JARVIS_API_SESSION_SECRET is required")

    origins = os.environ.get("JARVIS_API_ALLOWED_ORIGINS", "")
    return ApiConfig(
        bot_token=bot_token,
        session_secret=session_secret,
        allowed_origins=tuple(
            origin.strip() for origin in origins.split(",") if origin.strip()
        ),
        db_path=os.environ.get(
            "JARVIS_API_DB_PATH",
            str(Path.home() / ".cache" / "jarvis-api.db"),
        ),
        state_root=os.environ.get(
            "JARVIS_API_STATE_ROOT",
            str(Path.home() / ".cache" / "jarvis-api-users"),
        ),
        session_ttl_seconds=int(
            os.environ.get("JARVIS_API_SESSION_TTL", "86400")
        ),
        init_data_ttl_seconds=int(
            os.environ.get("JARVIS_API_INIT_DATA_TTL", "300")
        ),
    )
