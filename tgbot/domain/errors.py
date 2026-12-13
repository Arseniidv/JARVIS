"""Machine-readable errors shared by JARVIS components."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping

from tgbot.domain.immutable import immutable_mapping


@dataclass(frozen=True)
class JarvisError:
    code: str
    message: str
    retryable: bool
    trace_id: str
    step_id: str | None = None
    details: Mapping[str, object] | None = None

    def __post_init__(self):
        object.__setattr__(self, "details", immutable_mapping(self.details or {}))

    def to_dict(self) -> dict[str, object]:
        return {
            "code": self.code,
            "message": self.message,
            "retryable": self.retryable,
            "trace_id": self.trace_id,
            "step_id": self.step_id,
            "details": dict(self.details or {}),
        }
