"""Shared span type returned by every detector."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any


@dataclass(frozen=True)
class Span:
    """A detected entity. start/end are character offsets (end exclusive).

    Detectors work on normalised text; the pipeline maps every span back to
    offsets in the ORIGINAL text before returning it to callers.
    """

    type: str
    start: int
    end: int
    text: str
    confidence: float
    severity: str
    source: str  # "rule" | "ner" | "gazetteer" | "ner+gazetteer"
    validated: bool = False  # True when a rule match passed its validation

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
