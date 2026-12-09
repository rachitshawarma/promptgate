"""Overlap resolution between rule, NER and gazetteer spans.

Priority (highest first):
  1. validated rule spans
  2. higher confidence
  3. more severe entity type
  4. longer span
Lower-priority spans that overlap an accepted span are dropped, so there are
never overlapping or duplicate spans in the output.
"""

from __future__ import annotations

from app.detection.severity import SEVERITY_WEIGHT
from app.detection.types import Span

AGREEMENT_BONUS = 0.10
AGREEMENT_MAX = 0.95


def _overlaps(a: Span, b: Span) -> bool:
    return a.start < b.end and b.start < a.end


def _combine_agreeing_ner(spans: list[Span]) -> list[Span]:
    """spaCy + gazetteer flagging the same PERSON region = stronger evidence."""
    ner = [s for s in spans if s.source == "ner"]
    gaz = [s for s in spans if s.source == "gazetteer"]
    used: set[int] = set()
    combined: list[Span] = []
    for n in ner:
        for g in gaz:
            if id(g) not in used and n.type == g.type and _overlaps(n, g):
                used.update({id(n), id(g)})
                # keep the gazetteer bounds when spaCy over-reaches (e.g. trailing "ko")
                start, end = g.start, g.end
                text = g.text
                conf = min(AGREEMENT_MAX, max(n.confidence, g.confidence) + AGREEMENT_BONUS)
                combined.append(Span(n.type, start, end, text, conf, n.severity, "ner+gazetteer"))
                break
    return [s for s in spans if id(s) not in used] + combined


def _priority(s: Span) -> tuple[int, float, float, int]:
    rule_valid = 1 if (s.source == "rule" and s.validated) else 0
    return (rule_valid, round(s.confidence, 2), SEVERITY_WEIGHT.get(s.severity, 0.0), s.end - s.start)


def merge_spans(spans: list[Span]) -> list[Span]:
    candidates = _combine_agreeing_ner(spans)
    accepted: list[Span] = []
    for s in sorted(candidates, key=_priority, reverse=True):
        if s.end > s.start and not any(_overlaps(s, a) for a in accepted):
            accepted.append(s)
    return sorted(accepted, key=lambda s: (s.start, s.end))
