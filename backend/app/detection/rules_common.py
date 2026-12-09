"""Shared constants/helpers for rule-based detectors."""

from __future__ import annotations

from app.detection.severity import severity_for
from app.detection.types import Span

CONF_VALID = 0.97     # rule match that passes validation
CONF_INVALID = 0.55   # right format, fails validation (kept, not dropped)


def rule_span(entity_type: str, start: int, end: int, text: str, valid: bool) -> Span:
    return Span(
        type=entity_type,
        start=start,
        end=end,
        text=text[start:end],
        confidence=CONF_VALID if valid else CONF_INVALID,
        severity=severity_for(entity_type),
        source="rule",
        validated=valid,
    )
