"""One scan = detect -> policy -> risk -> protect. Shared by /v1/scan and /v1/chat."""

from __future__ import annotations

import time
from collections import Counter
from dataclasses import dataclass, replace

from app.detection import detect
from app.detection.types import Span
from app.policy import Policy, resolve
from app.protect import GateResult, apply_gate, make_rng
from app.risk import build_reasons, risk_level, risk_score
from app.schemas import ScanResponse, ScanSpan

SEPARATOR = "\n\n"


@dataclass
class ScanOutcome:
    original: str
    spans: list[Span]
    gate: GateResult
    score: float
    level: str
    action: str
    reasons: list[str]
    latency_ms: float
    segment_bounds: list[tuple[int, int]]  # each message's (start, end) in `original`

    @property
    def protected_text(self) -> str:
        return self.gate.protected_text

    def protected_segments(self) -> list[str]:
        text = self.gate.protected_text
        return [text[self.gate.map_pos(a):self.gate.map_pos(b)] for a, b in self.segment_bounds]

    def entity_counts(self) -> dict[str, int]:
        return dict(Counter(s.type for s in self.spans))

    def treatment_counts(self) -> dict[str, int]:
        return dict(Counter(r.treatment for r in self.gate.results))

    def to_response(self, policy: Policy) -> ScanResponse:
        spans = [
            ScanSpan(
                start=r.span.start, end=r.span.end, type=r.span.type, text=r.span.text,
                confidence=round(r.span.confidence, 4), severity=policy.severity(r.span.type),
                source=r.span.source, treatment=r.treatment,  # type: ignore[arg-type]
            )
            for r in self.gate.results
        ]
        return ScanResponse(
            original=self.original, protected_text=self.protected_text, spans=spans,
            risk_score=self.score, risk_level=self.level, action=self.action,
            reasons=self.reasons, latency_ms=self.latency_ms,
        )


def run_scan(segments: list[str], policy: Policy) -> ScanOutcome:
    """Scan one or more texts (chat messages) as one conversation; offsets refer to the joined text."""
    t0 = time.perf_counter()
    original = SEPARATOR.join(segments)
    spans: list[Span] = []
    bounds: list[tuple[int, int]] = []
    offset = 0
    for seg in segments:  # detect per message so no span can straddle two messages
        bounds.append((offset, offset + len(seg)))
        for s in detect(seg).spans:
            spans.append(replace(s, start=s.start + offset, end=s.end + offset))
        offset += len(seg) + len(SEPARATOR)
    spans.sort(key=lambda s: (s.start, s.end))

    decision = resolve(policy, spans)
    score = risk_score(spans, policy)
    reasons = build_reasons(spans, policy, decision, score)
    rng = make_rng(policy.global_.demo_seed)
    gate = apply_gate(original, spans, decision.span_actions, decision.action, policy, rng)
    latency = round((time.perf_counter() - t0) * 1000, 2)
    return ScanOutcome(original, spans, gate, score, risk_level(score), decision.action,
                       reasons, latency, bounds)
