from __future__ import annotations

import json
from pathlib import Path

import pytest

import verify_tool as vt

PROMPTS = [
    {"id": "t-1", "lang": "en", "scenario": "x", "text": "Mail Rahul Sharma at rahul@gmail.com now", "negative": False,
     "spans": [{"start": 5, "end": 17, "type": "PERSON", "text": "Rahul Sharma"},
               {"start": 21, "end": 36, "type": "EMAIL", "text": "rahul@gmail.com"}]},
    {"id": "t-2", "lang": "hi", "scenario": "x", "text": "mera PAN ABCPD1234E hai", "negative": False,
     "spans": [{"start": 9, "end": 19, "type": "PAN", "text": "ABCPD1234E"}]},
    {"id": "t-3", "lang": "en", "scenario": "x", "text": "frying pan or tawa?", "negative": True, "spans": []},
]


def test_kappa_known_values() -> None:
    assert vt.cohen_kappa(list("aabb"), list("aabb")) == pytest.approx(1.0)
    assert vt.cohen_kappa(list("aabb"), list("bbaa")) == pytest.approx(-1.0)
    # classic example: 20 agree-yes, 5 yes/no, 10 no/yes, 15 agree-no -> kappa = 0.4
    a = ["y"] * 25 + ["n"] * 25
    b = ["y"] * 20 + ["n"] * 5 + ["y"] * 10 + ["n"] * 15
    assert vt.cohen_kappa(a, b) == pytest.approx(0.4)
    assert vt.cohen_kappa(["x"] * 4, ["x"] * 4) == 1.0


def test_export_has_row_per_span_plus_empty_negative_row(tmp_path: Path) -> None:
    rows = vt.export_rows(PROMPTS)
    assert len(rows) == 4  # 3 spans + 1 negative prompt
    assert "[[Rahul Sharma]]" in rows[0]["prompt_with_span_marked"]
    assert rows[-1]["span_id"] == "" and rows[-1]["prompt_id"] == "t-3"
    path = tmp_path / "a.csv"
    vt.write_csv(path, rows)
    back = vt.read_csv(path)
    assert [r["span_id"] for r in back] == [r["span_id"] for r in rows]


def _checker(verdicts: list[str], missing: dict[int, str] | None = None) -> list[dict[str, str]]:
    rows = [{k: str(v) for k, v in r.items()} for r in vt.export_rows(PROMPTS)]
    for i, r in enumerate(rows):
        if r["span_id"]:
            r["verdict"] = verdicts.pop(0)
        r["missing"] = (missing or {}).get(i, "")
    return rows


def test_parse_missing() -> None:
    assert vt.parse_missing("PERSON=Rahul Sharma; pan=ABCPD1234E") == [("PERSON", "Rahul Sharma"), ("PAN", "ABCPD1234E")]
    assert vt.parse_missing("") == []


def test_apply_corrections_drops_adds_and_flags_disagreements() -> None:
    a = _checker(["correct", "wrong", "correct"], {3: "PERSON=tawa"})
    b = _checker(["correct", "wrong", "wrong"])
    verified, report, disagreements = vt.apply_corrections(PROMPTS, a, b)
    by_id = {p["id"]: p for p in verified}
    assert [s["type"] for s in by_id["t-1"]["spans"]] == ["PERSON"]  # EMAIL: both wrong -> dropped
    assert [s["type"] for s in by_id["t-2"]["spans"]] == ["PAN"]  # disagreement is kept by default
    assert by_id["t-3"]["spans"][0]["text"] == "tawa" and not by_id["t-3"]["negative"]  # missing span added
    assert report["spans_dropped"] == 1 and report["spans_added"] == 1
    assert any(d["span_id"] == "t-2#0" for d in disagreements)
    strict, _, _ = vt.apply_corrections(PROMPTS, a, b, strict=True)
    assert strict[1]["spans"] == []


def test_analyse_reports_kappa() -> None:
    a = _checker(["correct", "correct", "wrong"])
    b = _checker(["correct", "wrong", "wrong"])
    report = vt.analyse(a, b)
    assert report["spans_rated_by_both"] == 3
    assert report["span_agreement"] == pytest.approx(2 / 3, abs=1e-3)
    assert report["kappa_span_verdict"] == pytest.approx(0.4, abs=1e-3)


def test_mismatched_files_are_rejected() -> None:
    a = _checker(["correct"] * 3)
    with pytest.raises(ValueError):
        vt.analyse(a, a[:-1])


def test_cli_round_trip(tmp_path: Path) -> None:
    split = tmp_path / "test.jsonl"
    split.write_text("\n".join(json.dumps(p) for p in PROMPTS), encoding="utf-8")
    vt.main(["export", "--split", str(split), "--out-dir", str(tmp_path)])
    for who in "AB":
        rows = vt.read_csv(tmp_path / f"test_checker_{who}.csv")
        for r in rows:
            if r["span_id"]:
                r["verdict"] = "correct"
        vt.write_csv(tmp_path / f"test_checker_{who}.csv", rows)
    vt.VERIFY_DIR = tmp_path
    vt.main(["import", "--split", str(split), "--a", str(tmp_path / "test_checker_A.csv"), "--b", str(tmp_path / "test_checker_B.csv")])
    out = [json.loads(x) for x in (tmp_path / "test.verified.jsonl").read_text(encoding="utf-8").splitlines()]
    assert out[0]["verified"] and len(out[0]["spans"]) == 2
