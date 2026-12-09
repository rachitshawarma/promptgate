"""NER behind a swappable interface.

`NERBackend` is the interface. Implementations:
  * `SpacyNER`  (this file): en_core_web_sm + the Indian-name gazetteer
  * `MurilNER`  (ner_muril.py): fine-tuned MuRIL + the gazetteer
Both return model spans (source "ner") together with gazetteer spans (source "gazetteer");
merge.py combines the two when they agree.
"""

from __future__ import annotations

import re
from abc import ABC, abstractmethod
from typing import Any

from app.config import get_settings
from app.detection.gazetteer import detect_names, detect_places, is_known_place
from app.detection.severity import severity_for
from app.detection.types import Span


class NERBackend(ABC):
    """Interface: PERSON / ORG / LOCATION detection on (normalised) text."""

    name: str = "base"
    model: str = ""  # what /health shows as the model in use
    # merge.py: bonus when this backend and the gazetteer flag the same entity, and whose bounds win
    agreement_bonus: float = 0.10
    prefer_model_bounds: bool = False

    @property
    @abstractmethod
    def available(self) -> bool:
        """False when the backend could not load (it must then return [] from detect)."""

    @abstractmethod
    def detect(self, text: str) -> list[Span]:
        ...

    @property
    def error(self) -> str | None:
        return None


# spaCy's small model exposes no probability, so each label gets a fixed prior.
_LABELS = {"PERSON": ("PERSON", 0.80), "ORG": ("ORG", 0.70), "GPE": ("LOCATION", 0.80),
           "LOC": ("LOCATION", 0.75), "FAC": ("LOCATION", 0.65)}


class SpacyNER(NERBackend):
    name = "spacy+gazetteer"

    def __init__(self, model_name: str | None = None, lazy: bool = True) -> None:
        self.model_name = model_name or get_settings().spacy_model
        self.model = self.model_name
        self._nlp: Any | None = None
        self._error: str | None = None
        self._tried = False
        if not lazy:
            self._load()

    def _load(self) -> None:
        if self._tried:
            return
        self._tried = True
        try:
            import spacy

            self._nlp = spacy.load(self.model_name, disable=["lemmatizer"])
        except Exception as exc:  # missing package or model must never crash the API
            self._nlp, self._error = None, f"{type(exc).__name__}: {exc}"

    @property
    def available(self) -> bool:
        self._load()
        return self._nlp is not None

    @property
    def error(self) -> str | None:
        self._load()
        return self._error

    def detect(self, text: str) -> list[Span]:
        spans = detect_names(text) + detect_places(text)  # gazetteer works even if spaCy is missing
        if not self.available or not text.strip():
            return spans
        try:
            doc = self._nlp(text)  # type: ignore[misc]
        except Exception as exc:
            self._error = f"{type(exc).__name__}: {exc}"
            return spans
        for ent in doc.ents:
            mapped = _LABELS.get(ent.label_)
            if not mapped or re.search(r"\d", ent.text):
                continue
            etype, conf = mapped
            if is_known_place(ent.text):
                etype, conf = "LOCATION", 0.80  # the small model often calls Indian cities ORG
            elif not ent.text[0].isupper():
                continue  # lowercase Hinglish words ("bhai mera aadhaar") are not NER entities
            spans.append(Span(etype, ent.start_char, ent.end_char, ent.text, conf,
                              severity_for(etype), "ner"))
        return spans


_backend: NERBackend | None = None


def get_backend() -> NERBackend:
    """Process-wide backend, created lazily once (loads the model on first use)."""
    global _backend
    if _backend is None:
        _backend = SpacyNER()
    return _backend


def set_backend(backend: NERBackend | None) -> None:
    """Swap the NER implementation (main.py picks spaCy or MuRIL at startup)."""
    global _backend
    _backend = backend
