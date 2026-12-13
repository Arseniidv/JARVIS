"""Safe Self-Correction for temporary tool failures."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class CorrectionDecision:
    action: str
    reason: str
    retryable: bool


class SelfCorrection:
    def classify(self, error):
        code = getattr(error, "code", "") or str(error)
        retryable = code in (
            "tool.timeout",
            "tool.temporary_failure",
            "provider.unavailable",
        )
        if retryable:
            return CorrectionDecision(
                action="retry",
                reason="Temporary failure is retryable",
                retryable=True,
            )
        return CorrectionDecision(
            action="stop",
            reason="Failure is not safely retryable",
            retryable=False,
        )
