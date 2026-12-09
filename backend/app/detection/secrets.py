"""Rule detectors for technical secrets: API keys and passwords.

(Named `secrets` per the spec; it never shadows the stdlib module because the
package always uses absolute imports.)
"""

from __future__ import annotations

import re
from collections.abc import Callable

from app.detection.rules_common import rule_span
from app.detection.types import Span
from app.detection.validators import shannon_entropy

ENTROPY_GENERIC_MIN = 3.5   # generic key=value secrets
ENTROPY_PREFIXED_MIN = 2.5  # body of a known-prefix key; below this it is a placeholder

# (regex, group holding the secret). Known vendor prefixes.
_PREFIXED: list[tuple[re.Pattern[str], int]] = [
    (re.compile(r"(?<![A-Za-z0-9_-])sk-[A-Za-z0-9_-]{10,}"), 0),          # OpenAI / Anthropic (sk-ant-)
    (re.compile(r"(?<![A-Za-z0-9])AKIA[0-9A-Z]{16}(?![A-Za-z0-9])"), 0),  # AWS access key id
    (re.compile(r"(?<![A-Za-z0-9_-])AIza[0-9A-Za-z_-]{35}"), 0),           # Google API key
    (re.compile(r"(?<![A-Za-z0-9_])gh[po]_[A-Za-z0-9]{20,}"), 0),         # GitHub tokens
    (re.compile(r"(?<![A-Za-z0-9-])xox[bp]-[A-Za-z0-9-]{10,}"), 0),       # Slack tokens
    (re.compile(r"\bBearer[ \t]+([A-Za-z0-9._~+/=-]{16,})"), 1),          # Bearer tokens (span = token)
]
_PLACEHOLDER = re.compile(r"x{4,}|example|dummy|sample|your[_-]?key|changeme", re.I)

_GENERIC = re.compile(r"(?<![A-Za-z0-9])([A-Za-z][A-Za-z0-9_.-]*)[\"']?[ \t]*[:=][ \t]*[\"']?([^\s\"',;]{8,})")
_KEYISH_SUFFIXES = ("key", "token", "secret", "auth", "credential", "credentials", "apikey")


def _is_placeholder(value: str, min_entropy: float) -> bool:
    return bool(_PLACEHOLDER.search(value)) or shannon_entropy(value) < min_entropy


def detect_api_key(text: str) -> list[Span]:
    spans: list[Span] = []
    for pattern, group in _PREFIXED:
        for m in pattern.finditer(text):
            start, end = m.span(group)
            body = m.group(group)
            if body.startswith("sk-"):
                body = body[3:]
            elif body.startswith(("gh", "xox")):
                body = body.split("_", 1)[-1].split("-", 1)[-1]
            valid = not _is_placeholder(body, ENTROPY_PREFIXED_MIN)
            spans.append(rule_span("API_KEY", start, end, text, valid))
    for m in _GENERIC.finditer(text):
        name, value = m.group(1).lower(), m.group(2)
        parts = re.split(r"[_.\-]", name)
        if not any(p.endswith(_KEYISH_SUFFIXES) for p in parts):
            continue
        if value.lower() == "bearer" or shannon_entropy(value) < ENTROPY_GENERIC_MIN:
            continue
        # an obvious placeholder in a generic pair is not worth flagging
        if _PLACEHOLDER.search(value):
            continue
        spans.append(rule_span("API_KEY", m.start(2), m.end(2), text, True))
    return spans


# ---- passwords ---------------------------------------------------------------
_VAL = r"[\"']?(?P<v>[^\s\"',;]+)"
_PASSWORD_PATTERNS: list[tuple[re.Pattern[str], bool]] = [
    # (pattern, needs_secret_look)
    # password: X / pwd=X / pass = X
    (re.compile(rf"\b(?:password|passwd|pwd|pass)\b[ \t]*[:=][ \t]*{_VAL}", re.I), False),
    # my password is X / DB password was X / password is: X
    (re.compile(rf"\b(?:password|passwd|pwd)\b[ \t]+(?:is|was|will[ \t]+be)[ \t]*:?[ \t]*{_VAL}", re.I), False),
    # Hinglish: mera password X hai
    (re.compile(rf"\b(?:password|passwd|pwd)\b[ \t]+(?!(?:is|was|hai|he)\b){_VAL}[\"']?[ \t]+(?:hai|he|hain|tha|thi)\b", re.I), False),
    # Hinglish: password hai X
    (re.compile(rf"\b(?:password|passwd|pwd)\b[ \t]+(?:hai|he)[ \t]+{_VAL}", re.I), False),
    # bare: pwd X / passwd X
    (re.compile(rf"\b(?:pwd|passwd)\b[ \t]+(?!(?:is|was|hai|he)\b){_VAL}", re.I), True),
]
_NOT_A_PASSWORD = {
    "is", "was", "the", "a", "an", "not", "wrong", "incorrect", "correct", "required", "empty",
    "invalid", "expired", "weak", "strong", "reset", "change", "changed", "hidden", "saved", "stored",
    "too", "your", "my", "this", "that", "field", "input", "none", "null", "true", "false", "string",
    "str", "here", "below", "above", "protected", "manager", "policy", "rules", "rule", "and", "or",
    "galat", "sahi", "bhool", "bhul", "kya", "nahi", "yaad", "badlo", "badal", "bata", "batao",
    "daalo", "dalo", "se", "ka", "ki", "ke", "ko", "ne", "mera", "meri", "to", "toh", "bhi", "ab",
    "yeh", "ye", "woh", "wo", "kuch", "koi", "hai", "he", "tha", "thi",
}


def _plausible_password(value: str, needs_secret_look: bool) -> bool:
    v = value.strip(".!?")
    if not v or v.lower() in _NOT_A_PASSWORD:
        return False
    if re.search(r"[()<>{}]|^\[|\]$", v) or v.startswith(("$", "%")):  # code, templates, env refs
        return False
    if needs_secret_look:
        return len(v) >= 4 and (any(c.isdigit() for c in v) or not v.isalnum() or (v != v.lower() and v != v.upper()))
    return True


def detect_password(text: str) -> list[Span]:
    spans: list[Span] = []
    for pattern, needs_look in _PASSWORD_PATTERNS:
        for m in pattern.finditer(text):
            value = m.group("v")
            if not _plausible_password(value, needs_look):
                continue
            start = m.start("v")
            end = start + len(value.rstrip(".!?"))
            if end > start:
                spans.append(rule_span("PASSWORD", start, end, text, True))
    return spans


DETECTORS: list[Callable[[str], list[Span]]] = [detect_api_key, detect_password]
