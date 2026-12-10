"""Hand-verification of the test split by two teammates, plus Cohen's kappa.

    # 1. make one CSV per checker (identical rows, each person fills their own copy)
    backend\\.venv\\Scripts\\python.exe dataset\\verify_tool.py export

    # 2. each person opens verify\\test_checker_A.csv / _B.csv in Excel and fills in:
    #      verdict  -> correct | wrong        (is this labelled span right?)
    #      missing  -> on the FIRST row of a prompt, list sensitive values the labels missed,
    #                  as  TYPE=value; TYPE=value   e.g.  PERSON=Rahul Sharma; PAN=ABCPD1234E
    #    (leave verdict empty to mean "correct" only if you set --empty-is-correct on import)

    # 3. bring the corrections back and get kappa
    backend\\.venv\\Scripts\\python.exe dataset\\verify_tool.py import --a verify\\test_checker_A.csv --b verify\\test_checker_B.csv
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
VERIFY_DIR = ROOT / "verify"
COLUMNS = ["prompt_id", "language", "scenario", "span_id", "type", "span_text", "start", "end",
           "prompt_with_span_marked", "verdict", "missing"]
VERDICTS = {"correct", "wrong"}


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def mark(text: str, start: int, end: int) -> str:
    return f"{text[:start]}[[{text[start:end]}]]{text[end:]}"


# ------------------------------------------------------------------------------ export
def export_rows(prompts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """One row per labelled span; prompts without spans (negatives) get one empty row so the
    checker can still record anything that is missing."""
    rows: list[dict[str, Any]] = []
    for p in prompts:
        base = {"prompt_id": p["id"], "language": p["lang"], "scenario": p["scenario"]}
        if not p["spans"]:
            rows.append({**base, "span_id": "", "type": "", "span_text": "", "start": "", "end": "",
                         "prompt_with_span_marked": p["text"], "verdict": "", "missing": ""})
        for i, s in enumerate(p["spans"]):
            rows.append({**base, "span_id": f"{p['id']}#{i}", "type": s["type"], "span_text": s["text"],
                         "start": s["start"], "end": s["end"],
                         "prompt_with_span_marked": mark(p["text"], s["start"], s["end"]),
                         "verdict": "", "missing": ""})
    return rows


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:  # BOM so Excel reads UTF-8
        w = csv.DictWriter(f, fieldnames=COLUMNS)
        w.writeheader()
        w.writerows(rows)


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def cmd_export(args: argparse.Namespace) -> None:
    rows = export_rows(load_jsonl(args.split))
    for who in ("A", "B"):
        out = args.out_dir / f"test_checker_{who}.csv"
        write_csv(out, rows)
        print(f"wrote {out}  ({len(rows)} rows)")


# ------------------------------------------------------------------------------ kappa
def cohen_kappa(a: list[str], b: list[str]) -> float:
    """Cohen's kappa for two raters over the same items (nominal labels)."""
    if len(a) != len(b):
        raise ValueError("raters must label the same number of items")
    n = len(a)
    if n == 0:
        return float("nan")
    observed = sum(x == y for x, y in zip(a, b)) / n
    ca, cb = Counter(a), Counter(b)
    expected = sum((ca[k] / n) * (cb[k] / n) for k in set(ca) | set(cb))
    if expected == 1.0:
        return 1.0  # both raters used one identical label throughout
    return (observed - expected) / (1 - expected)


def _verdict(row: dict[str, str], empty_is_correct: bool) -> str | None:
    v = (row.get("verdict") or "").strip().lower()
    if v in VERDICTS:
        return v
    return "correct" if (empty_is_correct and not v) else None


_MISSING_ITEM = re.compile(r"\s*([A-Za-z_]+)\s*=\s*(.+?)\s*$")


def parse_missing(cell: str) -> list[tuple[str, str]]:
    """'PERSON=Rahul Sharma; PAN=ABCPD1234E' -> [(type, value), ...]"""
    out = []
    for part in (cell or "").split(";"):
        m = _MISSING_ITEM.match(part)
        if m:
            out.append((m.group(1).upper(), m.group(2)))
    return out


def analyse(rows_a: list[dict[str, str]], rows_b: list[dict[str, str]], empty_is_correct: bool = False) -> dict[str, Any]:
    """Agreement statistics and the per-span / per-prompt decisions of both checkers."""
    if [r["prompt_id"] + r["span_id"] for r in rows_a] != [r["prompt_id"] + r["span_id"] for r in rows_b]:
        raise ValueError("the two CSV files do not contain the same rows in the same order")
    span_a, span_b, items = [], [], []
    miss_a, miss_b = [], []
    seen_prompts: set[str] = set()
    for ra, rb in zip(rows_a, rows_b):
        if ra["span_id"]:
            va, vb = _verdict(ra, empty_is_correct), _verdict(rb, empty_is_correct)
            items.append((ra, va, vb))
            if va and vb:
                span_a.append(va)
                span_b.append(vb)
        if ra["prompt_id"] not in seen_prompts:  # the 'missing' cell lives on a prompt's first row
            seen_prompts.add(ra["prompt_id"])
            miss_a.append("missing" if parse_missing(ra.get("missing", "")) else "none")
            miss_b.append("missing" if parse_missing(rb.get("missing", "")) else "none")
    n_total = sum(1 for r in rows_a if r["span_id"])
    return {
        "spans_total": n_total,
        "spans_rated_by_both": len(span_a),
        "span_agreement": round(sum(x == y for x, y in zip(span_a, span_b)) / len(span_a), 4) if span_a else None,
        "kappa_span_verdict": round(cohen_kappa(span_a, span_b), 4) if span_a else None,
        "kappa_missing_flag": round(cohen_kappa(miss_a, miss_b), 4) if miss_a else None,
        "wrong_by_a": span_a.count("wrong"), "wrong_by_b": span_b.count("wrong"),
        "_items": items,
    }


# ------------------------------------------------------------------------------ import
def apply_corrections(prompts: list[dict[str, Any]], rows_a: list[dict[str, str]], rows_b: list[dict[str, str]],
                      empty_is_correct: bool = False, strict: bool = False) -> tuple[list[dict[str, Any]], dict[str, Any], list[dict[str, str]]]:
    """Returns (verified prompts, report, disagreements).

    A span is dropped when both checkers say 'wrong'. When they disagree it is kept (or dropped
    with `strict`) and listed for discussion. Missing values mentioned by either checker are added
    when they can be located in the prompt text without overlapping an existing span.
    """
    report = analyse(rows_a, rows_b, empty_is_correct)
    verdicts = {r["span_id"]: (va, vb) for r, va, vb in report.pop("_items")}
    disagreements: list[dict[str, str]] = []
    dropped = added = unresolved = 0
    verified: list[dict[str, Any]] = []
    for p in prompts:
        keep = []
        for i, s in enumerate(p["spans"]):
            va, vb = verdicts.get(f"{p['id']}#{i}", (None, None))
            if va == "wrong" and vb == "wrong":
                dropped += 1
                continue
            if va != vb or va is None:  # disagreement or unrated
                unresolved += 1
                disagreements.append({"span_id": f"{p['id']}#{i}", "type": s["type"], "span_text": s["text"],
                                      "checker_A": va or "", "checker_B": vb or "", "prompt": p["text"]})
                if strict:
                    continue
            keep.append(s)
        verified.append({**p, "spans": keep, "verified": True})
    seen: set[str] = set()
    by_id = {v["id"]: v for v in verified}
    for ra, rb in zip(rows_a, rows_b):
        pid = ra["prompt_id"]
        if pid in seen:
            continue
        seen.add(pid)
        prompt = by_id.get(pid)
        if prompt is None:  # a CSV row for a prompt that is not in the jsonl: report, don't crash
            disagreements.append({"span_id": f"{pid}#unknown", "type": "", "span_text": "",
                                  "checker_A": "", "checker_B": "", "prompt": "prompt id not in the dataset"})
            continue
        for etype, value in dict.fromkeys(parse_missing(ra.get("missing", "")) + parse_missing(rb.get("missing", ""))):
            start = prompt["text"].find(value)
            end = start + len(value)
            if start < 0 or any(start < s["end"] and s["start"] < end for s in prompt["spans"]):
                disagreements.append({"span_id": f"{pid}#missing", "type": etype, "span_text": value,
                                      "checker_A": "missing", "checker_B": "missing",
                                      "prompt": "could not locate or overlaps an existing span: " + prompt["text"]})
                continue
            prompt["spans"].append({"start": start, "end": end, "type": etype, "text": value})
            prompt["spans"].sort(key=lambda s: (s["start"], s["end"]))
            prompt["negative"] = False
            added += 1
    report.update({"spans_dropped": dropped, "spans_added": added, "needs_discussion": len(disagreements),
                   "strict": strict})
    return verified, report, disagreements


def cmd_import(args: argparse.Namespace) -> None:
    prompts = load_jsonl(args.split)
    verified, report, disagreements = apply_corrections(
        prompts, read_csv(args.a), read_csv(args.b), args.empty_is_correct, args.strict)
    out = args.split.with_name(args.split.stem + ".verified.jsonl")
    out.write_text("\n".join(json.dumps(p, ensure_ascii=False) for p in verified) + "\n", encoding="utf-8")
    VERIFY_DIR.mkdir(exist_ok=True)
    (VERIFY_DIR / "agreement.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    if disagreements:
        with (VERIFY_DIR / "disagreements.csv").open("w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(disagreements[0]))
            w.writeheader()
            w.writerows(disagreements)
    print(json.dumps(report, indent=2))
    print(f"wrote {out}" + (f" and {VERIFY_DIR / 'disagreements.csv'}" if disagreements else ""))
    kappa = report["kappa_span_verdict"]
    if kappa is not None:
        band = "almost perfect" if kappa > 0.8 else "substantial" if kappa > 0.6 else "moderate" if kappa > 0.4 else "weak"
        print(f"Cohen's kappa (span verdicts) = {kappa:.3f} ({band} agreement)")


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    ex = sub.add_parser("export", help="write the CSVs for the two checkers")
    ex.add_argument("--split", type=Path, default=ROOT / "test.jsonl")
    ex.add_argument("--out-dir", type=Path, default=VERIFY_DIR)
    ex.set_defaults(fn=cmd_export)
    im = sub.add_parser("import", help="read both filled CSVs, write test.verified.jsonl and kappa")
    im.add_argument("--split", type=Path, default=ROOT / "test.jsonl")
    im.add_argument("--a", type=Path, required=True)
    im.add_argument("--b", type=Path, required=True)
    im.add_argument("--empty-is-correct", action="store_true", help="treat an empty verdict as 'correct'")
    im.add_argument("--strict", action="store_true", help="drop spans the checkers disagree on")
    im.set_defaults(fn=cmd_import)
    args = ap.parse_args(argv)
    args.fn(args)


if __name__ == "__main__":
    main(sys.argv[1:])
