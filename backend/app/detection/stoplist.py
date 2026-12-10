"""Clean up NER-model spans with two word lists in backend/data/ner_stoplist/.

- tech_terms.txt: a model span made only of these words ("Python", "React Native") is dropped.
- hinglish_common.txt: these words are trimmed from the edges of a model span
  ("Bhai Rohan" -> "Rohan"), and the span is dropped if nothing is left.
Only spans from the model itself (source "ner") are touched; rules and the gazetteer are not.
"""

from __future__ import annotations

import re
from dataclasses import replace
from functools import lru_cache
from pathlib import Path

from app.config import BACKEND_DIR
from app.detection.types import Span

STOPLIST_DIR = BACKEND_DIR / "data" / "ner_stoplist"
_WORD = re.compile(r"\S+")
_EDGE_PUNCT = ".,;:!?\"'()[]{}"


def _read(path: Path) -> frozenset[str]:
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return frozenset()
    return frozenset(ln.strip().lower() for ln in lines if ln.strip() and not ln.lstrip().startswith("#"))


@lru_cache(maxsize=1)
def _lists() -> tuple[frozenset[str], frozenset[str]]:
    return _read(STOPLIST_DIR / "tech_terms.txt"), _read(STOPLIST_DIR / "hinglish_common.txt")


def _norm(word: str) -> str:
    return word.strip(_EDGE_PUNCT).lower()


def clean_ner_spans(spans: list[Span], text: str) -> list[Span]:
    tech, common = _lists()
    out: list[Span] = []
    for s in spans:
        if s.source != "ner":
            out.append(s)
            continue
        words = [(m.start() + s.start, m.end() + s.start, _norm(m.group())) for m in _WORD.finditer(s.text)]
        if not words:
            continue
        if s.text.strip().lower() in tech or all(w in tech for _, _, w in words):
            continue
        while words and words[0][2] in common:
            words.pop(0)
        while words and words[-1][2] in common:
            words.pop()
        if not words:
            continue
        start, end = words[0][0], words[-1][1]
        out.append(s if (start, end) == (s.start, s.end) else replace(s, start=start, end=end, text=text[start:end]))
    return out
