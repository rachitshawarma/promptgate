"""Character-level local differential privacy: k-ary randomized response on one span."""

from __future__ import annotations

import math
import random
import secrets
import string

_DIGITS = string.digits
_LOWER = string.ascii_lowercase
_UPPER = string.ascii_uppercase
_ALNUM = _DIGITS + _UPPER + _LOWER


def make_rng(demo_seed: int | None = None) -> random.Random:
    """SystemRandom normally; a seeded Random when demo_seed is set (repeatable demos)."""
    return random.Random(demo_seed) if demo_seed is not None else secrets.SystemRandom()


def keep_probability(epsilon: float, k: int) -> float:
    """p = e^eps / (e^eps + k - 1), written to stay finite for huge epsilon."""
    return 1.0 / (1.0 + (k - 1) * math.exp(-epsilon))


def _span_alphabet(text: str) -> str:
    """digits (k=10) | letters (k=26) | alphanumeric (k=62), chosen from the whole span."""
    chars = [c for c in text if c.isascii() and c.isalnum()]
    has_digit = any(c.isdigit() for c in chars)
    has_alpha = any(c.isalpha() for c in chars)
    if has_digit and has_alpha:
        return "alnum"
    return "digits" if has_digit else "letters"


def perturb_text(text: str, epsilon: float, rng: random.Random) -> str:
    """Keep each alphanumeric char with prob p, else swap it for a different random char of
    the span's alphabet. Spaces, punctuation and non-ASCII characters are kept as they are."""
    kind = _span_alphabet(text)
    k = {"digits": 10, "letters": 26, "alnum": 62}[kind]
    p = keep_probability(epsilon, k)
    out: list[str] = []
    for ch in text:
        if not (ch.isascii() and ch.isalnum()):
            out.append(ch)
            continue
        if rng.random() < p:
            out.append(ch)
            continue
        if kind == "alnum":
            pool = _ALNUM
        elif kind == "digits":
            pool = _DIGITS
        else:
            pool = _UPPER if ch.isupper() else _LOWER  # case kept
        out.append(rng.choice(pool.replace(ch, "")))
    return "".join(out)
