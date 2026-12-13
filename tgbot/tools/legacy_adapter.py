
"""Compatibility adapter for the existing governed legacy tool runner."""

from __future__ import annotations

import asyncio
from collections.abc import Mapping
from typing import Any

from tgbot.security.contracts import ExecutionContext
from tgbot.tools.legacy import run_tool


class LegacyToolAdapter:
    """Routes a registered tool to the existing governed execution path.

    This adapter deliberately calls run_tool(), never _run_tool_legacy().
    Governance remains enforced by the legacy execution boundary until
    the new ToolExecutor replaces it.
    """

    _CONTEXT_FIELDS = (
        "chat_id",
        "thread_id",
        "request_id",
        "user_id",
        "session_id",
        "approval_id",
        "state",
    )

    def __init__(self, tool_name: str) -> None:
        if not isinstance(tool_name, str) or not tool_name.strip():
            raise ValueError("tool_name must be a non-empty string")

        self._tool_name = tool_name

    @property
    def tool_name(self) -> str:
        return self._tool_name

    @staticmethod
    def _read_context_value(context: Any, key: str) -> Any:
        if isinstance(context, Mapping):
            return context.get(key)

        return getattr(context, key, None)

    @classmethod
    def _build_legacy_context(
        cls,
        context: ExecutionContext,
    ) -> dict[str, object]:
        """Copy only explicitly supported fields.

        Credentials and unrelated security data are never forwarded.
        """
        result: dict[str, object] = {}

        for key in cls._CONTEXT_FIELDS:
            value = cls._read_context_value(context, key)

            if value is None:
                continue

            if key == "state":
                if isinstance(value, Mapping):
                    result[key] = dict(value)
                continue

            if isinstance(value, (str, int, float, bool)):
                result[key] = value

        return result

    async def invoke(
        self,
        arguments: Mapping[str, object],
        context: ExecutionContext,
        *,
        operation_metadata: Mapping[str, object],
    ) -> object:
        if not isinstance(arguments, Mapping):
            raise TypeError("Tool arguments must be a mapping")

        metadata_tool_name = operation_metadata.get("tool_name")

        if (
            metadata_tool_name is not None
            and metadata_tool_name != self._tool_name
        ):
            raise ValueError(
                "Operation metadata tool_name does not match adapter"
            )

        legacy_context = self._build_legacy_context(context)
        legacy_arguments = dict(arguments)

        # run_tool() is synchronous and performs Governance internally.
        # Move it off the event loop until the legacy layer is migrated.
        return await asyncio.to_thread(
            run_tool,
            self._tool_name,
            legacy_arguments,
            legacy_context,
        )
 