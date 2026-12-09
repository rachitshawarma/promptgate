"""Indian-name gazetteer: finds names (any case) in Hinglish text.

Confidence is 0.60 for gazetteer-only matches (spec). Rules:
  * first name followed by surname/first name  -> PERSON (any case)
  * single capitalised first name              -> PERSON
  * single lowercase first name                -> PERSON only next to a cue word
    (title before, or ko/se/ne/ji/... after) so "kiran" the word is not over-flagged
  * surname alone                              -> PERSON only with a title before or ji/sir after
"""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

from app.config import BACKEND_DIR
from app.detection.severity import severity_for
from app.detection.types import Span

GAZETTEER_DIR = BACKEND_DIR / "data" / "gazetteer"
GAZETTEER_CONFIDENCE = 0.60

_TITLES_BEFORE = {
    "mr", "mrs", "ms", "dr", "shri", "shree", "sri", "smt", "miss", "prof", "dear", "hi", "hello",
    "namaste", "dost", "bhai", "didi", "uncle", "aunty", "sir", "madam", "to", "tell",
}
_CUES_AFTER = {
    "ko", "se", "ne", "ka", "ki", "ke", "ji", "bhai", "bhaiya", "sir", "madam", "saab", "sahab",
    "didi", "mam", "maam",
}
_SURNAME_CUES_AFTER = {"ji", "sir", "saab", "sahab", "madam", "mam", "maam", "bhai"}
_WORD = re.compile(r"[A-Za-z]+")


@lru_cache(maxsize=1)
def load_names(directory: Path = GAZETTEER_DIR) -> tuple[frozenset[str], frozenset[str]]:
    """(first_names, surnames), lowercase. Missing files give empty sets."""
    def read(name: str) -> frozenset[str]:
        try:
            lines = (directory / name).read_text(encoding="utf-8").splitlines()
            return frozenset(x.strip().lower() for x in lines if x.strip() and not x.startswith("#"))
        except OSError:
            return frozenset()

    return read("indian_first_names.txt"), read("indian_surnames.txt")


@lru_cache(maxsize=1)
def load_places(directory: Path = GAZETTEER_DIR) -> frozenset[str]:
    try:
        lines = (directory / "indian_places.txt").read_text(encoding="utf-8").splitlines()
        return frozenset(x.strip().lower() for x in lines if x.strip())
    except OSError:
        return frozenset()


@lru_cache(maxsize=1)
def _place_regex() -> re.Pattern[str] | None:
    places = load_places()
    if not places:
        return None
    alt = "|".join(re.escape(p).replace(r"\ ", r"\s+") for p in sorted(places, key=len, reverse=True))
    return re.compile(rf"(?<![A-Za-z0-9@._-])(?:{alt})(?![A-Za-z0-9@_]|\.\w)", re.I)


def is_known_place(name: str) -> bool:
    return " ".join(name.lower().split()) in load_places()


def detect_places(text: str) -> list[Span]:
    """Capitalised Indian city/state names, gazetteer-only confidence."""
    rx = _place_regex()
    if rx is None:
        return []
    return [
        Span("LOCATION", m.start(), m.end(), m.group(), GAZETTEER_CONFIDENCE,
             severity_for("LOCATION"), "gazetteer")
        for m in rx.finditer(text)
        if m.group()[0].isupper()
    ]


def _prev_word(text: str, start: int) -> str:
    m = re.search(r"([A-Za-z]+)\.?\s*$", text[:start])
    return m.group(1).lower() if m else ""


def _next_word(text: str, end: int) -> str:
    m = re.match(r"\s*([A-Za-z]+)", text[end:])
    return m.group(1).lower() if m else ""


def detect_names(text: str) -> list[Span]:
    first, surnames = load_names()
    if not first and not surnames:
        return []
    tokens = [(m.start(), m.end(), m.group()) for m in _WORD.finditer(text)]
    # Group consecutive name-ish tokens separated only by a single space.
    runs: list[list[tuple[int, int, str]]] = []
    for tok in tokens:
        low = tok[2].lower()
        if low in first or low in surnames:
            if runs and text[runs[-1][-1][1]:tok[0]] == " ":
                runs[-1].append(tok)
            else:
                runs.append([tok])
    spans: list[Span] = []
    for run in runs:
        start, end = run[0][0], run[-1][1]
        # names glued to emails/identifiers (priya.k@..., rohit_99) are not prose names
        if (start > 0 and text[start - 1] in "@_./-0123456789") or re.match(r"[@_\d]|\.\w", text[end:end + 2]):
            continue
        lows = [t[2].lower() for t in run]
        has_first = any(w in first for w in lows)
        prev, nxt = _prev_word(text, start), _next_word(text, end)
        ok = False
        if len(run) >= 2:
            ok = has_first or prev in _TITLES_BEFORE or nxt in _SURNAME_CUES_AFTER
        elif lows[0] in first:
            capitalised = run[0][2][0].isupper()
            ok = capitalised or prev in _TITLES_BEFORE or nxt in _CUES_AFTER
        else:  # lone surname
            ok = prev in _TITLES_BEFORE or nxt in _SURNAME_CUES_AFTER
        if ok:
            spans.append(Span("PERSON", start, end, text[start:end], GAZETTEER_CONFIDENCE,
                              severity_for("PERSON"), "gazetteer"))
    return spans
