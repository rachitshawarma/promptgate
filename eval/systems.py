"""System adapters: one interface for PromptGate, its ablations and the baselines.

Every system turns a prompt into a `Prediction`: the spans it flags, the text that would be
sent to the cloud LLM, and the latency. `get_systems()` returns the adapters that could be set up;
the rest are reported as skipped with the reason (e.g. llm-guard not installable on Windows).

`ner_backend` ("spacy" | "muril") picks the NER behind the PromptGate systems, so results compare
spaCy+gazetteer against MuRIL+gazetteer. MuRIL systems are skipped when backend/models/muril-ner
is missing.
"""

from __future__ import annotations

import logging
import random
import re
import sys
import time
import zlib
from abc import ABC, abstractmethod
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / "backend"))

from app.detection import detect, indian_ids, secrets  # noqa: E402
from app.detection.context import adjust_confidence  # noqa: E402
from app.detection.merge import merge_spans  # noqa: E402
from app.detection.ner import _LABELS, NERBackend, SpacyNER  # noqa: E402
from app.detection.ner_muril import MurilNER  # noqa: E402
from app.detection.normalise import normalise  # noqa: E402
from app.detection.types import Span  # noqa: E402
from app.policy import Policy, PolicyStore, resolve  # noqa: E402
from app.protect import apply_gate  # noqa: E402
from app.config import BACKEND_DIR  # noqa: E402

EVAL_SEED = 1234
NER_BACKENDS = ("spacy", "muril")
MURIL_DIR = BACKEND_DIR / "models" / "muril-ner"
_ner_cache: dict[str, NERBackend] = {}


def ner_for(name: str) -> NERBackend:
    """One shared instance per NER backend, loaded on first use."""
    if name not in NER_BACKENDS:
        raise ValueError(f"unknown ner_backend {name!r}; expected one of {NER_BACKENDS}")
    if name not in _ner_cache:
        _ner_cache[name] = SpacyNER(lazy=False) if name == "spacy" else MurilNER(MURIL_DIR, lazy=False)
    return _ner_cache[name]


def _ner_skip_reason(name: str) -> str | None:
    backend = ner_for(name)
    if backend.available:
        return None
    return ("spaCy model unavailable" if name == "spacy" else "MuRIL model unavailable") + f": {backend.error}"


@dataclass
class Prediction:
    spans: list[dict[str, Any]]  # flagged spans: start, end, type, confidence (original offsets)
    sent_text: str  # what reaches the cloud LLM ("" when blocked or kept on the local model)
    blocked: bool = False
    action: str | None = None
    latency_ms: float = 0.0


@dataclass
class SystemInfo:
    key: str
    name: str
    description: str
    group: str  # "baseline" | "ablation" | "both"
    ner_backend: str | None = None  # "spacy" | "muril" for PromptGate systems that use NER


class System(ABC):
    info: SystemInfo

    def setup(self) -> str | None:
        """Load models. Return None when ready, or the reason the system must be skipped."""
        return None

    @abstractmethod
    def run(self, text: str, key: str) -> Prediction:
        """`key` is the prompt id (used to make any randomness reproducible)."""


# ---------------------------------------------------------------------------------- helpers
def _span_dict(s: Span) -> dict[str, Any]:
    return {"start": s.start, "end": s.end, "type": s.type, "confidence": round(s.confidence, 3)}


def redact_text(text: str, spans: list[dict[str, Any]]) -> str:
    """Replace flagged spans with typed placeholders (what a plain anonymiser would send)."""
    out, pos = [], 0
    for s in sorted(spans, key=lambda x: (x["start"], x["end"])):
        if s["start"] < pos:
            continue
        out.append(text[pos:s["start"]])
        out.append(f"[{s['type']}]")
        pos = s["end"]
    out.append(text[pos:])
    return "".join(out)


def _timed(fn: Any) -> tuple[Any, float]:
    t = time.perf_counter()
    result = fn()
    return result, (time.perf_counter() - t) * 1000


_BASE_POLICY: Policy | None = None


def _base_policy() -> Policy:
    """policies.yaml, read once per run (it was re-read and re-validated for every prompt)."""
    global _BASE_POLICY
    if _BASE_POLICY is None:
        _BASE_POLICY = PolicyStore(BACKEND_DIR / "policies.yaml").policy
    return _BASE_POLICY


def _policy() -> Policy:
    """A private copy that a system may modify (e.g. the ablations change tau)."""
    return _base_policy().model_copy(deep=True)


def _spacy_only(text: str) -> list[Span]:
    """spaCy entities without the Indian-name gazetteer (for the 'regex + validation + spaCy' ablation)."""
    backend = ner_for("spacy")
    if not isinstance(backend, SpacyNER) or not backend.available:
        return []
    from app.detection.severity import severity_for

    spans = []
    for ent in backend._nlp(text).ents:  # type: ignore[misc]
        mapped = _LABELS.get(ent.label_)
        if not mapped or re.search(r"\d", ent.text) or not ent.text[0].isupper():
            continue
        etype, conf = mapped
        spans.append(Span(etype, ent.start_char, ent.end_char, ent.text, conf, severity_for(etype), "ner"))
    return spans


def custom_detect(text: str, *, rules: bool, ner: str | None, validated_only: bool, tau_low: float, tau_high: float,
                  ner_backend: str = "spacy") -> list[Span]:
    """Rebuild of detect() with parts switched off. ner: None | 'full' (backend + gazetteer) | 'spacy'."""
    norm = normalise(text)
    cands: list[Span] = []
    if rules:
        for det in (*indian_ids.DETECTORS, *secrets.DETECTORS):
            for s in det(norm.text):
                if validated_only:  # keep validated rule matches that survive the context check
                    s = replace(s, confidence=adjust_confidence(norm.text, s.start, s.end, s.confidence))
                    if not s.validated or s.confidence < tau_high:
                        continue
                cands.append(s)
    backend = ner_for(ner_backend) if ner == "full" else ner_for("spacy")
    if ner == "full":
        cands.extend(backend.detect(norm.text))
    elif ner == "spacy":
        cands.extend(_spacy_only(norm.text))
    if ner:
        cands = [s for s in cands if s.source == "rule" or s.confidence >= tau_low]
    out = []
    for s in merge_spans(cands, agreement_bonus=backend.agreement_bonus, prefer_model_bounds=backend.prefer_model_bounds):
        start, end = norm.to_original(s.start, s.end)
        out.append(replace(s, start=start, end=end, text=text[start:end]))
    return out


# ---------------------------------------------------------------------------------- PromptGate
class PromptGateSystem(System):
    """The real pipeline: detect -> policy -> gate. `uncertain` picks the treatment of the
    uncertain band (tau_low <= confidence < tau_high): 'ldp' (full), 'redact' or 'keep'."""

    def __init__(self, key: str, name: str, uncertain: str, group: str, ner_backend: str = "spacy") -> None:
        label = "spaCy + gazetteer" if ner_backend == "spacy" else "MuRIL + gazetteer"
        self.info = SystemInfo(key, name, f"PromptGate ({label} NER), uncertain spans: {uncertain}", group, ner_backend)
        self.uncertain = uncertain
        self.ner_backend = ner_backend
        self.policy = _policy()
        g = self.policy.global_
        if uncertain == "redact":  # no uncertain band: everything >= tau_low is redacted
            self.policy = self.policy.model_copy(deep=True)
            self.policy.global_.tau_high = g.tau_low
        elif uncertain == "keep":  # no uncertain band: only >= tau_high is protected
            self.policy = self.policy.model_copy(deep=True)
            self.policy.global_.tau_low = g.tau_high

    def setup(self) -> str | None:
        return _ner_skip_reason(self.ner_backend)

    def run(self, text: str, key: str) -> Prediction:
        t0 = time.perf_counter()
        spans = detect(text, ner=ner_for(self.ner_backend)).spans
        decision = resolve(self.policy, spans)
        rng = random.Random(zlib.crc32(f"{EVAL_SEED}-{key}".encode()))
        gate = apply_gate(text, spans, decision.span_actions, decision.action, self.policy, rng)
        latency = (time.perf_counter() - t0) * 1000
        tau_low = _base_policy().global_.tau_low
        flagged = [_span_dict(s) for s in spans if s.confidence >= tau_low]
        blocked = decision.action in {"BLOCK", "PRIVATE_ROUTE"}  # nothing reaches the cloud LLM
        return Prediction(flagged, "" if blocked else gate.protected_text, blocked, decision.action, latency)


class PartsSystem(System):
    """Detection-only ablations (no policy): flagged spans are redacted with typed placeholders."""

    def __init__(self, key: str, name: str, description: str, *, rules: bool, ner: str | None, validated_only: bool,
                 ner_backend: str = "spacy") -> None:
        backend = (ner_backend if ner == "full" else "spacy") if ner else None
        self.info = SystemInfo(key, name, description, "ablation", backend)
        self.kw: dict[str, Any] = {"rules": rules, "ner": ner, "validated_only": validated_only, "ner_backend": backend or "spacy"}
        g = _base_policy().global_
        self.kw.update(tau_low=g.tau_low, tau_high=g.tau_high)

    def setup(self) -> str | None:
        if self.kw["ner"]:
            return _ner_skip_reason(self.kw["ner_backend"])
        return None

    def run(self, text: str, key: str) -> Prediction:
        spans, ms = _timed(lambda: custom_detect(text, **self.kw))
        flagged = [_span_dict(s) for s in spans]
        return Prediction(flagged, redact_text(text, flagged), False, None, ms)


# ---------------------------------------------------------------------------------- Presidio
_PRESIDIO_MAP = {
    "PERSON": "PERSON", "LOCATION": "LOCATION", "ORGANIZATION": "ORG", "EMAIL_ADDRESS": "EMAIL",
    "PHONE_NUMBER": "PHONE_IN", "IP_ADDRESS": "IP_ADDRESS", "IN_AADHAAR": "AADHAAR", "IN_PAN": "PAN",
    "IN_VEHICLE_REGISTRATION": "VEHICLE_IN", "IN_GSTIN": "GSTIN",
}
_INDIAN_RULES = (indian_ids.detect_aadhaar, indian_ids.detect_pan, indian_ids.detect_gstin, indian_ids.detect_upi,
                 indian_ids.detect_ifsc, indian_ids.detect_phone, indian_ids.detect_vehicle)

_analyzer: Any = None
logging.getLogger("presidio-analyzer").setLevel(logging.ERROR)  # "Entity CUSTOM doesn't have a recognizer" spam


def _presidio() -> Any:
    """Presidio's default analyzer, run on the same small spaCy model as PromptGate."""
    global _analyzer
    if _analyzer is None:
        from presidio_analyzer import AnalyzerEngine
        from presidio_analyzer.nlp_engine import NlpEngineProvider

        nlp = NlpEngineProvider(nlp_configuration={
            "nlp_engine_name": "spacy", "models": [{"lang_code": "en", "model_name": "en_core_web_sm"}],
        }).create_engine()
        _analyzer = AnalyzerEngine(nlp_engine=nlp, supported_languages=["en"])
    return _analyzer


def presidio_spans(text: str) -> list[dict[str, Any]]:
    results = _presidio().analyze(text=text, language="en", entities=list(_PRESIDIO_MAP))
    return [
        {"start": r.start, "end": r.end, "type": _PRESIDIO_MAP[r.entity_type], "confidence": round(float(r.score), 3)}
        for r in results
    ]


def indian_regex_spans(text: str) -> list[dict[str, Any]]:
    """Our Indian-identifier regexes, every format match accepted (no checksum validation)."""
    norm = normalise(text)
    out = []
    for det in _INDIAN_RULES:
        for s in det(norm.text):
            start, end = norm.to_original(s.start, s.end)
            out.append({"start": start, "end": end, "type": s.type, "confidence": 0.9})
    return out


def _union_prefer_first(first: list[dict[str, Any]], second: list[dict[str, Any]]) -> list[dict[str, Any]]:
    merged = list(first)
    for s in second:
        if not any(s["start"] < f["end"] and f["start"] < s["end"] for f in first):
            merged.append(s)
    return sorted(merged, key=lambda x: (x["start"], x["end"]))


class PresidioSystem(System):
    def __init__(self, with_regex: bool) -> None:
        self.with_regex = with_regex
        self.info = SystemInfo(
            "presidio_regex" if with_regex else "presidio_default",
            "Presidio + Indian regex (no validation)" if with_regex else "Presidio (default)",
            "Presidio analyzer" + (" plus our Indian-identifier regexes without checksum validation" if with_regex else " with default recognizers"),
            "baseline",
        )

    def setup(self) -> str | None:
        try:
            _presidio()
        except Exception as exc:  # missing package or spaCy model
            return f"{type(exc).__name__}: {exc}"[:200]
        return None

    def run(self, text: str, key: str) -> Prediction:
        def work() -> list[dict[str, Any]]:
            spans = presidio_spans(text)
            return _union_prefer_first(indian_regex_spans(text), spans) if self.with_regex else spans

        spans, ms = _timed(work)
        return Prediction(spans, redact_text(text, spans), False, None, ms)


# ---------------------------------------------------------------------------------- LLM Guard
_LLMGUARD_MAP = {"EMAIL_ADDRESS": "EMAIL", "PHONE_NUMBER": "PHONE_IN", "PERSON": "PERSON", "IP_ADDRESS": "IP_ADDRESS",
                 "LOCATION": "LOCATION", "ORGANIZATION": "ORG"}
_REDACTED = re.compile(r"\[REDACTED_([A-Z_]+?)_\d+\]")


class LLMGuardSystem(System):
    """LLM Guard's Anonymize input scanner. It returns only sanitised text, so spans are recovered
    by aligning the placeholders against the original prompt."""

    info = SystemInfo("llm_guard", "LLM Guard (Anonymize)", "llm-guard Anonymize input scanner", "baseline")

    def __init__(self) -> None:
        self.scanner: Any = None

    def setup(self) -> str | None:
        try:
            from llm_guard.input_scanners import Anonymize
            from llm_guard.util import configure_logger
            from llm_guard.input_scanners.anonymize_helpers import BERT_BASE_NER_CONF
            from llm_guard.vault import Vault

            configure_logger("ERROR")  # llm-guard logs every detection at debug/warning level
            self.vault = Vault()
            self.scanner = Anonymize(self.vault, recognizer_conf=BERT_BASE_NER_CONF, use_faker=False)
        except Exception as exc:
            return f"llm-guard unavailable ({type(exc).__name__}: {str(exc)[:150]})"
        return None

    def _align(self, text: str, sanitized: str) -> list[dict[str, Any]]:
        parts, pos, kinds = [], 0, []
        for m in _REDACTED.finditer(sanitized):
            literal = sanitized[pos:m.start()]
            if not literal and kinds and kinds[-1] == m.group(1):
                pos = m.end()  # the NER model split one entity into word pieces: one span, not two
                continue
            parts.append(re.escape(literal))
            parts.append("(.+?)")
            kinds.append(m.group(1))
            pos = m.end()
        parts.append(re.escape(sanitized[pos:]))
        match = re.fullmatch("".join(parts), text, flags=re.S)
        if not match:
            return []
        return [
            {"start": match.start(i + 1), "end": match.end(i + 1), "type": _LLMGUARD_MAP.get(k, k), "confidence": 0.8}
            for i, k in enumerate(kinds)
        ]

    def run(self, text: str, key: str) -> Prediction:
        self.vault._tuples.clear() if hasattr(self.vault, "_tuples") else None  # fresh placeholders per prompt
        (sanitized, _, _), ms = _timed(lambda: self.scanner.scan(text))
        return Prediction(self._align(text, sanitized), sanitized, False, None, ms)


# ---------------------------------------------------------------------------------- registry
def all_systems() -> list[System]:
    return [
        PromptGateSystem("pg_full", "PromptGate (full)", "ldp", "both"),
        PromptGateSystem("pg_full_muril", "PromptGate (full, MuRIL)", "ldp", "both", ner_backend="muril"),
        PresidioSystem(with_regex=False),
        PresidioSystem(with_regex=True),
        LLMGuardSystem(),
        PartsSystem("abl_regex_noval", "Regex only (no validation)", "All rule detectors, every format match accepted",
                    rules=True, ner=None, validated_only=False),
        PartsSystem("abl_regex_val", "Regex + validation", "Rule detectors, only validated matches at confidence >= tau_high",
                    rules=True, ner=None, validated_only=True),
        PartsSystem("abl_ner_only", "NER only (spaCy + gazetteer)", "No rules; spaCy NER plus Indian-name gazetteer",
                    rules=False, ner="full", validated_only=False),
        PartsSystem("abl_ner_only_muril", "NER only (MuRIL + gazetteer)", "No rules; fine-tuned MuRIL NER plus Indian-name gazetteer",
                    rules=False, ner="full", validated_only=False, ner_backend="muril"),
        PartsSystem("abl_regex_val_spacy", "Regex + validation + spaCy only", "Validated rules plus spaCy NER, no gazetteer",
                    rules=True, ner="spacy", validated_only=True),
        PromptGateSystem("pg_redact_uncertain", "PromptGate: uncertain redacted", "redact", "ablation"),
        PromptGateSystem("pg_keep_uncertain", "PromptGate: uncertain unchanged", "keep", "ablation"),
    ]


def get_systems(only: list[str] | None = None, ner_backend: str = "both") -> tuple[list[System], dict[str, str]]:
    """Set up every system; returns (ready systems, {key: skip reason}).

    ner_backend: "both" (default) | "spacy" | "muril" keeps only PromptGate systems with that NER
    (systems without NER, like the baselines, are always kept)."""
    ready: list[System] = []
    skipped: dict[str, str] = {}
    for system in all_systems():
        if only and system.info.key not in only:
            continue
        if ner_backend != "both" and system.info.ner_backend not in {None, ner_backend}:
            continue
        reason = system.setup()
        if reason:
            skipped[system.info.key] = f"{system.info.name}: {reason}"
        else:
            ready.append(system)
    return ready, skipped
