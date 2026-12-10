"""detect(text): normalise -> rules -> NER -> context -> merge -> original offsets."""

from __future__ import annotations

import time
from dataclasses import dataclass, field, replace

from app.detection import indian_ids, secrets
from app.detection.context import adjust_confidence
from app.detection.merge import merge_spans
from app.detection.ner import NERBackend, get_backend
from app.detection.normalise import normalise
from app.detection.stoplist import clean_ner_spans
from app.detection.types import Span


@dataclass
class DetectionResult:
    spans: list[Span]
    timing_ms: dict[str, float] = field(default_factory=dict)
    ner_backend: str = "none"
    ner_available: bool = False


def _ms(start: float) -> float:
    return round((time.perf_counter() - start) * 1000, 3)


def detect(text: str, *, ner: NERBackend | None = None, use_ner: bool = True) -> DetectionResult:
    """Detect all entities in `text`. Returned spans use ORIGINAL-text offsets."""
    t0 = time.perf_counter()
    timing: dict[str, float] = {}

    t = time.perf_counter()
    norm = normalise(text)
    timing["normalise"] = _ms(t)

    t = time.perf_counter()
    candidates: list[Span] = []
    for detector in (*indian_ids.DETECTORS, *secrets.DETECTORS):
        candidates.extend(detector(norm.text))
    candidates = [
        replace(s, confidence=adjust_confidence(norm.text, s.start, s.end, s.confidence))
        for s in candidates
    ]
    timing["rules"] = _ms(t)

    backend: NERBackend | None = None
    t = time.perf_counter()
    if use_ner:
        backend = ner or get_backend()
        try:
            candidates.extend(clean_ner_spans(backend.detect(norm.text), norm.text))
        except Exception:  # NER must never break detection
            pass
    timing["ner"] = _ms(t)

    t = time.perf_counter()
    merged = merge_spans(
        candidates,
        agreement_bonus=backend.agreement_bonus if backend else 0.0,
        prefer_model_bounds=backend.prefer_model_bounds if backend else False,
    )
    timing["merge"] = _ms(t)

    spans: list[Span] = []
    for s in merged:
        start, end = norm.to_original(s.start, s.end)
        spans.append(replace(s, start=start, end=end, text=text[start:end]))
    timing["total"] = _ms(t0)
    return DetectionResult(
        spans=spans,
        timing_ms=timing,
        ner_backend=backend.name if backend else "none",
        ner_available=bool(backend and backend.available),
    )
