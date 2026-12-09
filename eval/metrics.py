"""Metrics: span precision/recall/F1 (exact and partial overlap), per type, per language,
leak rate, false-positive rate on the negative set, latency percentiles.

A record is one evaluated prompt:
    {"id", "lang": "en"|"hi", "negative": bool,
     "gold": [{"start","end","type","text"}...],
     "pred": [{"start","end","type"}...],
     "leaked": [bool per gold span] | None, "latency_ms": float}
"""

from __future__ import annotations

import math
import statistics
from collections import defaultdict
from collections.abc import Iterable, Sequence
from typing import Any

Record = dict[str, Any]
Span = dict[str, Any]


def _overlap(a: Span, b: Span) -> int:
    return max(0, min(a["end"], b["end"]) - max(a["start"], b["start"]))


def match_spans(gold: Sequence[Span], pred: Sequence[Span], mode: str = "exact"
                ) -> tuple[list[tuple[int, int]], list[int], list[int]]:
    """One-to-one matching of same-type spans. Returns (matched (g, p) pairs, unmatched pred, unmatched gold).

    exact:   identical start, end and type.
    partial: same type and at least one overlapping character (largest overlaps are paired first).
    """
    if mode not in {"exact", "partial"}:
        raise ValueError(f"mode must be 'exact' or 'partial', not {mode!r}")
    candidates: list[tuple[int, int, int]] = []
    for gi, g in enumerate(gold):
        for pi, p in enumerate(pred):
            if g["type"] != p["type"]:
                continue
            if mode == "exact":
                if g["start"] == p["start"] and g["end"] == p["end"]:
                    candidates.append((g["end"] - g["start"], gi, pi))
            else:
                ov = _overlap(g, p)
                if ov > 0:
                    candidates.append((ov, gi, pi))
    candidates.sort(key=lambda c: (-c[0], c[1], c[2]))
    used_g: set[int] = set()
    used_p: set[int] = set()
    pairs: list[tuple[int, int]] = []
    for _, gi, pi in candidates:
        if gi not in used_g and pi not in used_p:
            used_g.add(gi)
            used_p.add(pi)
            pairs.append((gi, pi))
    return pairs, [i for i in range(len(pred)) if i not in used_p], [i for i in range(len(gold)) if i not in used_g]


def prf(tp: int, fp: int, fn: int) -> dict[str, float | int]:
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * p * r / (p + r) if p + r else 0.0
    return {"precision": round(p, 4), "recall": round(r, 4), "f1": round(f1, 4), "tp": tp, "fp": fp, "fn": fn}


def count_types(records: Iterable[Record], mode: str) -> dict[str, dict[str, int]]:
    """tp/fp/fn per entity type over the given records."""
    counts: dict[str, dict[str, int]] = defaultdict(lambda: {"tp": 0, "fp": 0, "fn": 0})
    for rec in records:
        gold, pred = rec["gold"], rec["pred"]
        pairs, fp_idx, fn_idx = match_spans(gold, pred, mode)
        for gi, _ in pairs:
            counts[gold[gi]["type"]]["tp"] += 1
        for pi in fp_idx:
            counts[pred[pi]["type"]]["fp"] += 1
        for gi in fn_idx:
            counts[gold[gi]["type"]]["fn"] += 1
    return counts


def evaluate(records: Sequence[Record], mode: str = "exact") -> dict[str, Any]:
    """Overall (micro and macro) and per-type precision/recall/F1."""
    counts = count_types(records, mode)
    per_type = {t: {**prf(c["tp"], c["fp"], c["fn"]), "support": c["tp"] + c["fn"]} for t, c in sorted(counts.items())}
    tp, fp, fn = (sum(c[k] for c in counts.values()) for k in ("tp", "fp", "fn"))
    present = [m for m in per_type.values() if m["support"] > 0]
    macro = round(statistics.fmean(m["f1"] for m in present), 4) if present else 0.0
    return {"overall": {**prf(tp, fp, fn), "macro_f1": macro}, "per_type": per_type}


def by_language(records: Sequence[Record], mode: str = "exact") -> dict[str, dict[str, Any]]:
    out = {}
    for lang in ("en", "hi"):
        subset = [r for r in records if r["lang"] == lang]
        out[lang] = evaluate(subset, mode) if subset else {"overall": prf(0, 0, 0), "per_type": {}}
    return out


def leak_rate(records: Sequence[Record]) -> dict[str, float]:
    """Share of gold sensitive spans (and of prompts) whose value still reaches the LLM verbatim."""
    spans = leaked_spans = prompts = leaked_prompts = 0
    for rec in records:
        flags = rec.get("leaked")
        if flags is None or not rec["gold"]:
            continue
        prompts += 1
        spans += len(flags)
        leaked_spans += sum(flags)
        leaked_prompts += any(flags)
    return {
        "leak_rate": round(leaked_spans / spans, 4) if spans else 0.0,
        "prompt_leak_rate": round(leaked_prompts / prompts, 4) if prompts else 0.0,
    }


def false_positive_rate(records: Sequence[Record]) -> dict[str, float]:
    """On the negative set: share of prompts with any flagged span, and flagged spans per prompt."""
    negs = [r for r in records if r["negative"]]
    if not negs:
        return {"fpr_negative": 0.0, "fp_spans_per_negative": 0.0}
    flagged = sum(1 for r in negs if r["pred"])
    return {
        "fpr_negative": round(flagged / len(negs), 4),
        "fp_spans_per_negative": round(sum(len(r["pred"]) for r in negs) / len(negs), 4),
    }


def percentile(values: Sequence[float], q: float) -> float:
    """Linear-interpolated percentile, q in [0, 100]."""
    if not values:
        return 0.0
    xs = sorted(values)
    k = (len(xs) - 1) * q / 100
    lo, hi = math.floor(k), math.ceil(k)
    return xs[lo] + (xs[hi] - xs[lo]) * (k - lo)


def latency_stats(records: Sequence[Record]) -> dict[str, float]:
    ms = [r["latency_ms"] for r in records if r.get("latency_ms") is not None]
    return {"latency_median_ms": round(percentile(ms, 50), 2), "latency_p95_ms": round(percentile(ms, 95), 2)}


def summarise(records: Sequence[Record]) -> dict[str, Any]:
    """Everything the result files need for one system."""
    exact, partial = evaluate(records, "exact"), evaluate(records, "partial")
    langs_exact, langs_partial = by_language(records, "exact"), by_language(records, "partial")
    return {
        "exact": exact,
        "partial": partial,
        "language": {
            "en_exact_f1": langs_exact["en"]["overall"]["f1"], "hi_exact_f1": langs_exact["hi"]["overall"]["f1"],
            "en_partial_f1": langs_partial["en"]["overall"]["f1"], "hi_partial_f1": langs_partial["hi"]["overall"]["f1"],
        },
        **leak_rate(records),
        **false_positive_rate(records),
        **latency_stats(records),
    }
