"""Risk scoring: risk_score = 1 - prod(1 - weight_i * confidence_i), bands, readable reasons."""

from __future__ import annotations

from collections.abc import Sequence

from app.detection.types import Span
from app.policy import Decision, Policy

SEVERITY_WEIGHT: dict[str, float] = {"LOW": 0.20, "MEDIUM": 0.50, "HIGH": 0.80, "CRITICAL": 1.00}

LABELS: dict[str, str] = {
    "AADHAAR": "Aadhaar number", "PAN": "PAN number", "GSTIN": "GSTIN", "UPI_ID": "UPI ID",
    "IFSC": "IFSC code", "PHONE_IN": "Indian phone number", "VEHICLE_IN": "vehicle registration number",
    "API_KEY": "API key / secret", "PASSWORD": "password", "EMAIL": "email address",
    "IP_ADDRESS": "IP address", "PERSON": "person name", "ORG": "organisation name",
    "LOCATION": "location",
}


def risk_score(spans: Sequence[Span], policy: Policy) -> float:
    safe = 1.0
    for s in spans:
        weight = SEVERITY_WEIGHT.get(policy.severity(s.type), 0.0)
        safe *= 1.0 - weight * min(max(s.confidence, 0.0), 1.0)
    return round(1.0 - safe, 4)


def risk_level(score: float) -> str:
    if score < 0.50:
        return "LOW"
    if score < 0.75:
        return "MEDIUM"
    if score < 0.90:
        return "HIGH"
    return "CRITICAL"


def build_reasons(spans: Sequence[Span], policy: Policy, decision: Decision, score: float) -> list[str]:
    """One line per detection, e.g. 'Validated Aadhaar number (CRITICAL) -> BLOCK'."""
    if not spans:
        return ["No sensitive entities detected -> ALLOW"]
    reasons: list[str] = []
    for span, action in zip(spans, decision.span_actions):
        label = LABELS.get(span.type, span.type)
        sev = policy.severity(span.type)
        if span.validated:
            reasons.append(f"Validated {label} ({sev}) -> {action}")
        else:
            reasons.append(f"Possible {label} ({sev}, confidence {span.confidence:.2f}) -> {action}")
    reasons.append(f"Overall risk {score:.2f} ({risk_level(score)}); strongest action: {decision.action}")
    return reasons
