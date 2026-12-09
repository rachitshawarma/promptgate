"""Context-word confidence adjustment for rule detections.

Looks at up to 5 words on each side of a span (the span itself is excluded):
  boost words   -> +0.10   (aadhaar, upi, password, mera number, phone, ...)
  penalty words -> -0.30   (example, sample, dummy, test, xxxx, ...)
The result is clamped to [0, 1].
"""

from __future__ import annotations

import re

WINDOW_WORDS = 5
BOOST = 0.10
PENALTY = 0.30

BOOST_TERMS = (
    # identifiers (English + romanised Hindi spellings)
    "aadhaar", "aadhar", "adhaar", "adhar", "uid", "pan", "pan card", "pan number", "pan no",
    "gst", "gstin", "gstn", "upi", "vpa", "ifsc", "bank account", "account number", "a/c",
    "vehicle", "gaadi", "gadi", "number plate", "reg no", "registration", "rc",
    # secrets
    "password", "passwd", "pwd", "passcode", "api key", "apikey", "key", "token", "secret", "bearer",
    "credentials", "login",
    # contact
    "phone", "mobile", "mob", "contact", "whatsapp", "call", "email", "mail", "ip", "address",
    "mera number", "meri number", "mera phone", "mera mobile", "mera email", "mera",
)
PENALTY_TERMS = (
    "example", "examples", "sample", "dummy", "test", "testing", "fake", "demo", "placeholder",
    "mock", "lorem", "xxxx", "udaharan", "namuna", "nakli", "farzi",
)
_SPAN_PLACEHOLDER = re.compile(r"x{4,}", re.I)

_SPLIT = re.compile(r"[\s_=:;,|/\\()\[\]{}\"'<>!?]+")


def _words(fragment: str) -> list[str]:
    out = []
    for w in _SPLIT.split(fragment.lower()):
        w = w.strip(".-@")
        if w:
            out.append(w)
    return out


def _has_term(words: list[str], terms: tuple[str, ...]) -> bool:
    joined = " " + " ".join(words) + " "
    return any(f" {t} " in joined for t in terms)


def adjust_confidence(text: str, start: int, end: int, confidence: float) -> float:
    """Apply the context boost/penalty for the span text[start:end]."""
    left = _words(text[:start])[-WINDOW_WORDS:]
    right = _words(text[end:])[:WINDOW_WORDS]
    boosted = _has_term(left, BOOST_TERMS) or _has_term(right, BOOST_TERMS)
    penalised = (
        _has_term(left, PENALTY_TERMS)
        or _has_term(right, PENALTY_TERMS)
        or bool(_SPAN_PLACEHOLDER.search(text[start:end]))
    )
    if boosted:
        confidence += BOOST
    if penalised:
        confidence -= PENALTY
    return max(0.0, min(1.0, confidence))
