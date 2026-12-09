"""Fine-tuned MuRIL NER (PERSON / ORG / LOCATION) behind the `NERBackend` interface.

The model comes from notebooks/muril_ner_finetune.ipynb and lives in backend/models/muril-ner/:
    config.json, model.safetensors, tokenizer files   (Hugging Face format)
    temperature.json                                   ({"temperature": T}, fitted on val)

* Loaded once (main.py lifespan), on CPU, in eval mode. torch/transformers are imported only here,
  so the API still starts when they are missing; `available` is then False and `error` says why.
* Text is split into words with the SAME regex the notebook used for training, then tokenised
  with `is_split_into_words=True`. Each word is labelled from its first sub-word token.
* Long prompts are cut into overlapping windows (max_length / stride) and run in small batches;
  a word seen in several windows gets the average of its probabilities.
* Probabilities are softmax(logits / T): temperature scaling makes the confidences calibrated,
  which matters because the confidence gate (tau_low / tau_high) decides redact vs LDP vs keep.
"""

from __future__ import annotations

import json
import math
import re
import threading
from pathlib import Path
from typing import Any

from app.detection.gazetteer import detect_names, detect_places
from app.detection.ner import NERBackend
from app.detection.severity import severity_for
from app.detection.types import Span

# Runs of characters that are not whitespace / ASCII punctuation, or one ASCII punctuation mark.
# MUST match WORD_RE in notebooks/muril_ner_finetune.ipynb (training and inference split alike).
WORD_RE = re.compile(r"[^\s\x21-\x2f\x3a-\x40\x5b-\x60\x7b-\x7e]+|[\x21-\x2f\x3a-\x40\x5b-\x60\x7b-\x7e]")
ENTITY_TYPES = {"PERSON": "PERSON", "PER": "PERSON", "ORG": "ORG", "LOCATION": "LOCATION", "LOC": "LOCATION"}
DEFAULT_MAX_LENGTH = 256
DEFAULT_STRIDE = 32
DEFAULT_BATCH_SIZE = 8


# ------------------------------------------------------------------------------ pure helpers
def split_words(text: str) -> list[tuple[int, int]]:
    """(start, end) of every word, same splitting as in training."""
    return [(m.start(), m.end()) for m in WORD_RE.finditer(text)]


def resolve_model_dir(path: Path) -> Path | None:
    """The folder holding config.json: `path` itself, or one nested folder (a common unzip mistake)."""
    if (path / "config.json").is_file():
        return path
    if path.is_dir():
        nested = [p for p in path.iterdir() if p.is_dir() and (p / "config.json").is_file()]
        if len(nested) == 1:
            return nested[0]
    return None


def read_temperature(model_dir: Path) -> float:
    """T from temperature.json; 1.0 (no scaling) when missing or invalid."""
    try:
        t = float(json.loads((model_dir / "temperature.json").read_text(encoding="utf-8"))["temperature"])
    except Exception:
        return 1.0
    return t if math.isfinite(t) and 0.05 <= t <= 20 else 1.0


def softmax(logits: list[float], temperature: float = 1.0) -> list[float]:
    scaled = [x / temperature for x in logits]
    top = max(scaled)
    exps = [math.exp(x - top) for x in scaled]
    total = sum(exps)
    return [e / total for e in exps]


def decode_bio(words: list[tuple[int, int]], labels: list[str], probs: list[float]) -> list[tuple[str, int, int, float]]:
    """Word-level BIO tags -> (type, start, end, confidence). Confidence = mean word probability.

    Lenient like seqeval's default: an I- tag without a matching open entity starts a new one.
    """
    out: list[tuple[str, int, int, float]] = []
    cur: list[Any] | None = None  # [type, start, end, [probs]]

    def close() -> None:
        nonlocal cur
        if cur:
            out.append((cur[0], cur[1], cur[2], sum(cur[3]) / len(cur[3])))
        cur = None

    for (start, end), label, p in zip(words, labels, probs):
        prefix, _, raw = label.partition("-")
        etype = ENTITY_TYPES.get(raw)
        if prefix not in {"B", "I"} or etype is None:
            close()
            continue
        if prefix == "I" and cur and cur[0] == etype:
            cur[2] = end
            cur[3].append(p)
        else:
            close()
            cur = [etype, start, end, [p]]
    close()
    return out


# ------------------------------------------------------------------------------ backend
class MurilNER(NERBackend):
    name = "muril+gazetteer"
    agreement_bonus = 0.05  # MuRIL is calibrated, so agreement with the gazetteer only nudges it up
    prefer_model_bounds = True  # trained on BIO spans: its bounds beat the gazetteer's word lists

    def __init__(self, model_dir: Path, *, lazy: bool = True, max_length: int = DEFAULT_MAX_LENGTH,
                 stride: int = DEFAULT_STRIDE, batch_size: int = DEFAULT_BATCH_SIZE) -> None:
        self.model_dir = Path(model_dir)
        self.model = f"muril-ner ({self.model_dir.name})"
        self.max_length, self.stride, self.batch_size = max_length, stride, batch_size
        self.temperature = 1.0
        self._tok: Any = None
        self._net: Any = None
        self._id2label: dict[int, str] = {}
        self._error: str | None = None
        self._tried = False
        self._lock = threading.Lock()  # FastAPI runs sync endpoints in a thread pool
        if not lazy:
            self._load()

    # -- loading ------------------------------------------------------------------------------
    def _load(self) -> None:
        if self._tried:
            return
        self._tried = True
        folder = resolve_model_dir(self.model_dir)
        if folder is None:
            self._error = f"model folder not found: {self.model_dir} (needs config.json)"
            return
        try:
            import torch
            from transformers import AutoModelForTokenClassification, AutoTokenizer

            tok = AutoTokenizer.from_pretrained(str(folder), use_fast=True)
            if not tok.is_fast:
                raise RuntimeError("a fast tokenizer is required (tokenizer.json missing)")
            net = AutoModelForTokenClassification.from_pretrained(str(folder), torch_dtype=torch.float32)
            net.to("cpu").eval()
            id2label = {int(k): str(v) for k, v in net.config.id2label.items()}
            if not any(ENTITY_TYPES.get(v.partition("-")[2]) for v in id2label.values()):
                raise RuntimeError(f"no PERSON/ORG/LOCATION labels in config: {sorted(id2label.values())}")
            self._tok, self._net, self._id2label = tok, net, id2label
            self.temperature = read_temperature(folder)
            self.model = f"muril-ner ({folder.name}, T={self.temperature:.2f})"
        except Exception as exc:  # missing torch/transformers, corrupt files: never crash the API
            self._tok = self._net = None
            self._error = f"{type(exc).__name__}: {exc}"[:300]

    @property
    def available(self) -> bool:
        self._load()
        return self._net is not None

    @property
    def error(self) -> str | None:
        self._load()
        return self._error

    # -- inference ----------------------------------------------------------------------------
    def word_probabilities(self, words: list[str]) -> list[list[float]]:
        """Calibrated label probabilities per word (first sub-word, averaged over windows)."""
        import torch

        enc = self._tok(
            words, is_split_into_words=True, truncation=True, max_length=self.max_length,
            stride=self.stride, return_overflowing_tokens=True, return_offsets_mapping=True,
            padding=True, return_tensors="pt",
        )
        n_windows = enc["input_ids"].shape[0]
        n_labels = len(self._id2label)
        sums = [[0.0] * n_labels for _ in words]
        counts = [0] * len(words)
        inputs = {k: v for k, v in enc.items() if k in {"input_ids", "attention_mask", "token_type_ids"}}
        with torch.inference_mode():
            for lo in range(0, n_windows, self.batch_size):
                batch = {k: v[lo:lo + self.batch_size] for k, v in inputs.items()}
                probs = torch.softmax(self._net(**batch).logits.float() / self.temperature, dim=-1).tolist()
                for b, window_probs in enumerate(probs):
                    w = lo + b
                    word_ids = enc.word_ids(w)
                    offsets = enc["offset_mapping"][w].tolist()
                    for t, wid in enumerate(word_ids):
                        if wid is None or offsets[t][0] != 0:
                            continue  # special/padding token, or not the word's first sub-word
                        row = sums[wid]
                        for j, p in enumerate(window_probs[t]):
                            row[j] += p
                        counts[wid] += 1
        out = []
        for row, c in zip(sums, counts):
            if c:
                out.append([x / c for x in row])
            else:  # should not happen; treat as "O" with no evidence
                out.append([1.0 if self._id2label.get(j) == "O" else 0.0 for j in range(n_labels)])
        return out

    def model_spans(self, text: str) -> list[Span]:
        words = split_words(text)
        if not words or not self.available:
            return []
        with self._lock:
            word_probs = self.word_probabilities([text[s:e] for s, e in words])
        labels, probs = [], []
        for row in word_probs:
            j = max(range(len(row)), key=row.__getitem__)
            labels.append(self._id2label.get(j, "O"))
            probs.append(row[j])
        spans = []
        for etype, start, end, conf in decode_bio(words, labels, probs):
            piece = text[start:end]
            if not any(ch.isalpha() for ch in piece):
                continue
            spans.append(Span(etype, start, end, piece, round(min(1.0, max(0.0, conf)), 4),
                              severity_for(etype), "ner"))
        return spans

    def detect(self, text: str) -> list[Span]:
        spans = detect_names(text) + detect_places(text)  # gazetteer works even without the model
        if not self.available or not text.strip():
            return spans
        try:
            spans.extend(self.model_spans(text))
        except Exception as exc:
            self._error = f"{type(exc).__name__}: {exc}"[:300]
        return spans
