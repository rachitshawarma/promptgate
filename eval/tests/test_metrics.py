from __future__ import annotations

import pytest

import metrics as m


def sp(start: int, end: int, typ: str = "PAN") -> dict:
    return {"start": start, "end": end, "type": typ}


def test_exact_vs_partial_matching() -> None:
    gold = [sp(0, 10), sp(20, 30, "EMAIL")]
    pred = [sp(0, 9), sp(20, 30, "EMAIL"), sp(40, 45)]
    pairs, fp, fn = m.match_spans(gold, pred, "exact")
    assert pairs == [(1, 1)] and fp == [0, 2] and fn == [0]
    pairs, fp, fn = m.match_spans(gold, pred, "partial")
    assert sorted(pairs) == [(0, 0), (1, 1)] and fp == [2] and fn == []


def test_type_must_match_and_matching_is_one_to_one() -> None:
    assert m.match_spans([sp(0, 5, "PERSON")], [sp(0, 5, "ORG")], "partial")[0] == []
    pairs, fp, _ = m.match_spans([sp(0, 10)], [sp(0, 5), sp(5, 10)], "partial")
    assert len(pairs) == 1 and len(fp) == 1
    with pytest.raises(ValueError):
        m.match_spans([], [], "fuzzy")


def test_prf_and_zero_division() -> None:
    assert m.prf(8, 2, 2)["f1"] == pytest.approx(0.8)
    assert m.prf(0, 0, 0) == {"precision": 0.0, "recall": 0.0, "f1": 0.0, "tp": 0, "fp": 0, "fn": 0}


def rec(lang: str, gold: list, pred: list, negative: bool = False, **kw) -> dict:
    return {"id": "x", "lang": lang, "negative": negative, "gold": gold, "pred": pred, **kw}


def test_evaluate_per_type_overall_and_language() -> None:
    records = [
        rec("en", [sp(0, 10), sp(12, 20, "EMAIL")], [sp(0, 10), sp(12, 20, "EMAIL")]),
        rec("hi", [sp(0, 10)], [sp(1, 10)]),  # partial only
        rec("hi", [], [sp(0, 4, "PERSON")], negative=True),
    ]
    ex = m.evaluate(records, "exact")
    assert ex["per_type"]["PAN"]["tp"] == 1 and ex["per_type"]["PAN"]["fn"] == 1
    assert ex["per_type"]["PERSON"]["fp"] == 1
    assert ex["overall"]["tp"] == 2
    assert m.evaluate(records, "partial")["overall"]["tp"] == 3
    langs = m.by_language(records, "exact")
    assert langs["en"]["overall"]["f1"] == 1.0 and langs["hi"]["overall"]["f1"] == 0.0


def test_leak_rate() -> None:
    records = [
        rec("en", [sp(0, 1), sp(2, 3)], [], leaked=[True, False]),
        rec("en", [sp(0, 1)], [], leaked=[False]),
        rec("en", [], [], negative=True, leaked=[]),
    ]
    out = m.leak_rate(records)
    assert out["leak_rate"] == pytest.approx(1 / 3, abs=1e-3)
    assert out["prompt_leak_rate"] == 0.5


def test_false_positive_rate_on_negatives_only() -> None:
    records = [
        rec("en", [], [sp(0, 3), sp(4, 8)], negative=True),
        rec("en", [], [], negative=True),
        rec("en", [sp(0, 1)], [sp(5, 9)]),  # a positive prompt never counts here
    ]
    assert m.false_positive_rate(records) == {"fpr_negative": 0.5, "fp_spans_per_negative": 1.0}
    assert m.false_positive_rate([rec("en", [sp(0, 1)], [])])["fpr_negative"] == 0.0


def test_latency_percentiles() -> None:
    records = [{"latency_ms": float(x)} for x in range(1, 101)]
    stats = m.latency_stats(records)
    assert stats["latency_median_ms"] == pytest.approx(50.5)
    assert stats["latency_p95_ms"] == pytest.approx(95.05)
    assert m.percentile([], 95) == 0.0


def test_summarise_has_every_reported_metric() -> None:
    s = m.summarise([rec("en", [sp(0, 10)], [sp(0, 10)], leaked=[False], latency_ms=3.0)])
    for key in ("exact", "partial", "language", "leak_rate", "prompt_leak_rate", "fpr_negative", "latency_median_ms", "latency_p95_ms"):
        assert key in s
