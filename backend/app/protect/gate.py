"""Confidence gate: decides redact / perturb / keep for every span, then builds the safe text."""

from __future__ import annotations

import random
from collections.abc import Sequence
from dataclasses import dataclass, field

from app.detection.types import Span
from app.policy import Policy
from app.protect.ldp import perturb_text
from app.protect.redact import Redactor

NEVER_LDP = frozenset({"API_KEY", "PASSWORD"})  # secrets are always redacted, never noised


@dataclass(frozen=True)
class SpanResult:
    span: Span
    treatment: str  # redacted | perturbed | kept
    action: str  # effective policy action for this span


@dataclass
class GateResult:
    protected_text: str
    results: list[SpanResult]
    redactor: Redactor
    epsilon_used: float | None  # smallest epsilon among perturbed spans (None if no LDP)
    deltas: list[tuple[int, int, int]] = field(default_factory=list)  # (start, end, len change)

    @property
    def perturbed(self) -> bool:
        return any(r.treatment == "perturbed" for r in self.results)

    def map_pos(self, pos: int) -> int:
        """Translate an offset in the original text to the protected text."""
        return pos + sum(d for _, end, d in self.deltas if end <= pos)


def decide(span: Span, action: str, policy: Policy) -> str:
    g = policy.global_
    if action == "ALLOW":
        return "kept"
    if span.type in NEVER_LDP or span.confidence >= g.tau_high:
        return "redacted"
    if span.confidence >= g.tau_low:
        return "perturbed"
    return "kept"


def apply_gate(
    text: str,
    spans: Sequence[Span],
    span_actions: Sequence[str],
    overall_action: str,
    policy: Policy,
    rng: random.Random,
) -> GateResult:
    """Protection only happens when the overall action is SANITIZE; otherwise text is untouched."""
    redactor = Redactor()
    if overall_action != "SANITIZE":
        return GateResult(text, [SpanResult(s, "kept", a) for s, a in zip(spans, span_actions)],
                          redactor, None)

    order = sorted(range(len(spans)), key=lambda i: (spans[i].start, spans[i].end))
    results: list[SpanResult | None] = [None] * len(spans)
    pieces: list[str] = []
    deltas: list[tuple[int, int, int]] = []
    epsilons: list[float] = []
    pos = 0
    for i in order:
        span, action = spans[i], span_actions[i]
        treatment = decide(span, action, policy)
        if span.start < pos:  # overlapping span: leave it as part of the previous replacement
            results[i] = SpanResult(span, "kept", action)
            continue
        original = text[span.start:span.end]
        if treatment == "redacted":
            new = redactor.placeholder(span.type, original)
        elif treatment == "perturbed":
            eps = policy.epsilon(span.type)
            new = perturb_text(original, eps, rng)
            epsilons.append(eps)
        else:
            new = original
        pieces.append(text[pos:span.start])
        pieces.append(new)
        deltas.append((span.start, span.end, len(new) - len(original)))
        pos = span.end
        results[i] = SpanResult(span, treatment, action)
    pieces.append(text[pos:])
    return GateResult("".join(pieces), [r for r in results if r is not None], redactor,
                      min(epsilons) if epsilons else None, deltas)
