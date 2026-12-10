"""Context-word confidence adjustment for rule detections.

Looks at up to 5 words on each side of a span (the span itself is excluded):
  boost words   -> +0.10   (aadhaar, upi, password, mera number, phone, ...)
  penalty words -> -0.30   (example, sample, dummy, test, xxxx; the CLAUDE.md list)
The result is clamped to [0, 1].

The penalty list is deliberately short. Words such as "demo", "fake" or "mock" are NOT
penalties: "let me demo this: my aadhaar is ..." still contains a real number, and a presenter
saying "demo" must not weaken the BLOCK. Bare "mera"/"call"/"address" are not boosts either:
they occur in almost every Hinglish sentence and would boost everything.
"""

from __future__ import annotations

import re

WINDOW_WORDS = 5
BOOST = 0.10
PENALTY = 0.30
_SLICE = 160  # chars; 5 words always fit

BOOST_TERMS = (
    # identifiers (English + romanised Hindi spellings)
    "aadhaar", "aadhar", "adhaar", "adhar", "uid", "pan", "pan card", "pan number", "pan no",
    "gst", "gstin", "gstn", "upi", "vpa", "ifsc", "bank account", "account number", "a/c",
    "vehicle", "gaadi", "gadi", "number plate", "reg no", "registration", "rc",
    # secrets
    "password", "passwd", "pwd", "passcode", "api key", "apikey", "access key", "secret key",
    "token", "secret", "bearer", "credentials",
    # contact
    "phone", "mobile", "mob", "contact", "whatsapp", "email", "e-mail", "ip address",
    "mera number", "meri number", "mera phone", "mera mobile", "mera email",
)
PENALTY_TERMS = (
    "example", "examples", "sample", "samples", "dummy", "test", "xxxx", "udaharan", "namuna",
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
    # Only a short slice is split: splitting the whole prefix per span was O(n * spans).
    left = _words(text[max(0, start - _SLICE):start])[-WINDOW_WORDS:]
    right = _words(text[end:end + _SLICE])[:WINDOW_WORDS]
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
