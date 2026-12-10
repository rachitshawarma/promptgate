"""Run the whole evaluation and write eval/results/*.json (read by GET /v1/results) and results.md.

    backend\\.venv\\Scripts\\python.exe eval\\run_all.py --quick     # 50 prompts, 2 epsilons (minutes)
    backend\\.venv\\Scripts\\python.exe eval\\run_all.py             # full test split, 5 epsilons, 200-prompt LDP subset

Final paper numbers must come from the HAND-VERIFIED test set (dataset/test.verified.jsonl, made by
dataset/verify_tool.py). Until that file exists every result is labelled preliminary.
"""

from __future__ import annotations

import argparse
import json
import random
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parent / "backend"))

import ldp_experiment  # noqa: E402
import metrics  # noqa: E402
import systems as systems_mod  # noqa: E402

DATASET = ROOT.parent / "dataset"
RESULTS = ROOT / "results"
QUICK_PROMPTS = 50
QUICK_EPSILONS = [2, 6]
FULL_EPSILONS = ldp_experiment.DEFAULT_EPSILONS
QUICK_LDP_PROMPTS = 20
SAMPLE_SEED = 11


# ------------------------------------------------------------------------------ data
def load_test(quick: bool, limit: int | None) -> tuple[list[dict[str, Any]], bool]:
    """(prompts, verified?). Prefers the hand-verified file; a quick run takes a seeded sample."""
    verified_path = DATASET / "test.verified.jsonl"
    path = verified_path if verified_path.exists() else DATASET / "test.jsonl"
    rows = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]
    n = limit or (QUICK_PROMPTS if quick else None)
    if n and n < len(rows):
        rows = random.Random(SAMPLE_SEED).sample(rows, n)  # keeps the ~20% negative share
    return rows, verified_path.exists()


# ------------------------------------------------------------------------------ evaluation
def evaluate_system(system: systems_mod.System, rows: list[dict[str, Any]], log: Any = print) -> list[dict[str, Any]]:
    system.run("Warm-up: please summarise this short note.", "warmup")  # lazy model loads are not latency
    records = []
    for n, row in enumerate(rows, 1):
        pred = system.run(row["text"], row["id"])
        records.append({
            "id": row["id"], "lang": row["lang"], "negative": row["negative"], "gold": row["spans"],
            "pred": pred.spans, "latency_ms": pred.latency_ms, "action": pred.action,
            "leaked": [g["text"] in pred.sent_text for g in row["spans"]],
        })
        if n % 100 == 0:
            log(f"    {system.info.key}: {n}/{len(rows)}")
    return records


def evaluate_all(rows: list[dict[str, Any]], only: list[str] | None, log: Any = print,
                 ner_backend: str = "both") -> tuple[dict[str, dict[str, Any]], dict[str, str], dict[str, Any]]:
    ready, skipped = systems_mod.get_systems(only, ner_backend)
    out: dict[str, dict[str, Any]] = {}
    pg_actions: dict[str, int] = {}
    for system in ready:
        t = time.perf_counter()
        records = evaluate_system(system, rows, log)
        summary = metrics.summarise(records)
        out[system.info.key] = {"info": system.info, "summary": summary}
        if system.info.key == "pg_full":
            for r in records:
                pg_actions[r["action"] or "NONE"] = pg_actions.get(r["action"] or "NONE", 0) + 1
        o = summary["exact"]["overall"]
        log(f"  {system.info.name:42s} P={o['precision']:.3f} R={o['recall']:.3f} F1={o['f1']:.3f} "
            f"leak={summary['leak_rate']:.3f} FPR={summary['fpr_negative']:.3f} ({time.perf_counter() - t:.0f}s)")
    return out, skipped, {"pg_actions": pg_actions}


# ------------------------------------------------------------------------------ result files
def _row(info: systems_mod.SystemInfo, s: dict[str, Any]) -> dict[str, Any]:
    ex, pa = s["exact"]["overall"], s["partial"]["overall"]
    return {
        "system": info.name,
        "precision": ex["precision"], "recall": ex["recall"], "f1": ex["f1"],
        "partial_precision": pa["precision"], "partial_recall": pa["recall"], "partial_f1": pa["f1"],
        "leak_rate": s["leak_rate"], "fpr_negative": s["fpr_negative"],
        "latency_median_ms": s["latency_median_ms"], "latency_p95_ms": s["latency_p95_ms"],
    }


def build_files(results: dict[str, dict[str, Any]], meta: dict[str, Any], ldp: dict[str, Any] | None) -> dict[str, Any]:
    """The eval/results/*.json payloads, in the shapes the Results page understands."""
    note = meta["note"]
    base = [r for r in results.values() if r["info"].group in {"baseline", "both"}]
    abl = [r for r in results.values() if r["info"].group in {"ablation", "both"}]
    files: dict[str, Any] = {
        "baselines.json": {"kind": "baselines", "title": "span detection, exact match", "note": note,
                           "rows": [_row(r["info"], r["summary"]) for r in base]},
        "ablation.json": {"kind": "ablation", "title": "PromptGate ablations", "note": note,
                          "rows": [_row(r["info"], r["summary"]) for r in abl]},
        "language.json": {"kind": "language", "title": "exact-match F1 by language", "note": note,
                          "rows": [{"system": r["info"].name, "english_f1": r["summary"]["language"]["en_exact_f1"],
                                    "hinglish_f1": r["summary"]["language"]["hi_exact_f1"]} for r in results.values()]},
    }
    pg = results.get("pg_full")
    if pg:
        pt_exact, pt_part = pg["summary"]["exact"]["per_type"], pg["summary"]["partial"]["per_type"]
        files["per_type.json"] = {
            "kind": "per_type", "title": "PromptGate (full) per entity type", "note": note,
            "rows": [{"system": t, "precision": m["precision"], "recall": m["recall"], "f1": m["f1"],
                      "partial_f1": pt_part.get(t, {}).get("f1", 0.0), "support": m["support"]}
                     for t, m in pt_exact.items()],
        }
    for run in (ldp or {}).get("runs", []):
        if not run["points"]:
            continue
        files[f"ldp_{run['route']}.json"] = {
            "kind": "epsilon_sweep", "title": f"selective vs whole-prompt LDP, reconstruction by {run['route']} ({run['model']})",
            "note": f"{note} {run['n_prompts']} prompts; LLM errors: {run['llm_errors']}"
                    + (f"; sweep aborted early: {run['aborted']}" if run["aborted"] else ""),
            "points": [{k: v for k, v in p.items() if v is not None} for p in run["points"]],
        }
    files["run_info.json"] = {"kind": "run_info", "title": "how this run was made", **meta}
    return files


def _pct(x: float | None) -> str:
    if x is None:
        return "n/a"
    return str(x) if isinstance(x, int) else f"{x:.3f}"


def results_md(results: dict[str, dict[str, Any]], meta: dict[str, Any], ldp: dict[str, Any] | None, skipped: dict[str, str]) -> str:
    L: list[str] = ["# PromptGate evaluation results", ""]
    L.append(f"> **{meta['status']}**  ")
    L.append(f"> {meta['note']}")
    L += ["", f"Generated {meta['generated_at']} · mode `{meta['mode']}` · {meta['n_prompts']} test prompts "
          f"({meta['n_negative']} negatives, {meta['n_gold_spans']} gold spans) · dataset seed {meta['dataset_seed']}", ""]

    def table(rows: list[dict[str, Any]], cols: list[tuple[str, str]], first: str = "System") -> None:
        L.append("| " + " | ".join([first] + [c[1] for c in cols]) + " |")
        L.append("|" + "---|" * (len(cols) + 1))
        for r in rows:
            L.append("| " + " | ".join([str(r["system"])] + [_pct(r.get(c[0])) if isinstance(r.get(c[0]), (int, float, type(None))) else str(r.get(c[0])) for c in cols]) + " |")
        L.append("")

    main_cols = [("precision", "P (exact)"), ("recall", "R (exact)"), ("f1", "F1 (exact)"), ("partial_f1", "F1 (partial)"),
                 ("leak_rate", "Leak rate"), ("fpr_negative", "FPR (neg.)"), ("latency_median_ms", "Median ms"), ("latency_p95_ms", "p95 ms")]
    base = [_row(r["info"], r["summary"]) for r in results.values() if r["info"].group in {"baseline", "both"}]
    abl = [_row(r["info"], r["summary"]) for r in results.values() if r["info"].group in {"ablation", "both"}]
    L += ["## Table 1 · PromptGate vs baselines", ""]
    table(base, main_cols)
    L += ["*Leak rate* = share of gold sensitive spans whose exact value still reaches the cloud LLM in the text "
          "that system would send (BLOCK and PRIVATE_ROUTE prompts send nothing to the cloud; LOCATION is ALLOWed by the default policy, "
          "so it counts as leaked for PromptGate). *FPR (neg.)* = share of negative prompts with at least one flagged span.", ""]
    L += ["## Table 2 · Ablations", ""]
    table(abl, main_cols)
    L += ["The three spaCy-based PromptGate rows (full / uncertain redacted / uncertain unchanged) detect identically; they differ "
          "in how the uncertain band (0.40 ≤ confidence < 0.85) is treated, which shows up in the leak rate "
          "(redact < selective LDP < unchanged).", ""]
    ner_table(L, results, table)
    L += ["## Table 3 · English vs Hinglish (exact-match F1; partial in brackets)", ""]
    lang_rows = [{"system": r["info"].name,
                  "en": f"{r['summary']['language']['en_exact_f1']:.3f} ({r['summary']['language']['en_partial_f1']:.3f})",
                  "hi": f"{r['summary']['language']['hi_exact_f1']:.3f} ({r['summary']['language']['hi_partial_f1']:.3f})"}
                 for r in results.values()]
    table(lang_rows, [("en", "English"), ("hi", "Hinglish")])
    pg = results.get("pg_full")
    if pg:
        L += ["## Table 4 · PromptGate (full) per entity type", ""]
        rows = [{"system": t, "p": m["precision"], "r": m["recall"], "f1": m["f1"],
                 "pf1": pg["summary"]["partial"]["per_type"].get(t, {}).get("f1"), "n": m["support"]}
                for t, m in pg["summary"]["exact"]["per_type"].items()]
        table(rows, [("p", "P"), ("r", "R"), ("f1", "F1 (exact)"), ("pf1", "F1 (partial)"), ("n", "Support")], first="Entity")
        L += ["### F1 (exact) per entity type, all systems", ""]
        types = sorted(pg["summary"]["exact"]["per_type"])
        L.append("| System | " + " | ".join(types) + " |")
        L.append("|" + "---|" * (len(types) + 1))
        for r in results.values():
            per = r["summary"]["exact"]["per_type"]
            L.append(f"| {r['info'].name} | " + " | ".join(f"{per[t]['f1']:.2f}" if t in per else "0.00" for t in types) + " |")
        L.append("")
    if ldp and ldp["runs"]:
        L += ["## Table 5 · Selective vs whole-prompt LDP", ""]
        sub = ldp["subset"]
        L += [f"{sub['prompts']} prompts with uncertain-band spans ({sub['english']} English, {sub['hinglish']} Hinglish, "
              f"{sub['negatives']} negatives that supply the false-positive spans). *Sensitive reconstruction* = share of true-entity "
              "uncertain spans the model restored exactly (lower is more private); *FP recovery* = share of non-sensitive "
              "false-alarm spans restored exactly (higher is better utility); *BERTScore* = answer vs answer to the original prompt.", ""]
        for run in ldp["runs"]:
            L += [f"### Reconstruction model: {run['route']} / {run['model']}", ""]
            cols = [("selective_sensitive_recon_rate", "Sens. recon, selective"), ("whole_sensitive_recon_rate", "Sens. recon, whole"),
                    ("selective_fp_recovery_rate", "FP recovery, selective"), ("whole_fp_recovery_rate", "FP recovery, whole"),
                    ("selective_bertscore_f1", "BERTScore, selective"), ("whole_bertscore_f1", "BERTScore, whole"),
                    ("selective_token_f1", "Token F1, selective"), ("whole_token_f1", "Token F1, whole")]
            rows = [{"system": f"ε = {p['epsilon']:g}", **p} for p in run["points"]]
            table(rows, cols, first="ε")
            if run["points"]:
                p0 = run["points"][0]
                L.append(f"n = {p0.get('n_sensitive_spans', 0)} sensitive and {p0.get('n_fp_spans', 0)} false-positive uncertain spans. "
                         f"LLM errors: {run['llm_errors']}." + (f" **Sweep aborted early:** {run['aborted']}" if run["aborted"] else ""))
                L.append("")
        if len(ldp["runs"]) < 2:
            L.append("_Only one reconstruction model was available, so there is no cloud-vs-local comparison in this run._")
            L.append("")
    if skipped or (ldp and ldp.get("skipped")):
        L += ["## Skipped", ""]
        for k, v in {**skipped, **{f"ldp:{k}": v for k, v in (ldp or {}).get("skipped", {}).items()}}.items():
            L.append(f"- `{k}`: {v}")
        L.append("")
    L += ["## Caveats", "",
          "- Templates, gazetteers and detectors were written by the same team; the held-out test split uses fresh fake values but "
          "the same template families, so scores are optimistic compared with real-world prompts.",
          "- Unvalidated numbers must not go in the paper: regenerate after the test set has been hand-verified "
          "(`dataset/verify_tool.py`) and run the full (non-`--quick`) mode.", ""]
    return "\n".join(L)


NER_PAIRS = [("pg_full", "pg_full_muril"), ("abl_ner_only", "abl_ner_only_muril")]
NER_TYPES = ("PERSON", "ORG", "LOCATION")


def ner_table(L: list[str], results: dict[str, dict[str, Any]], table: Any) -> None:
    """spaCy+gazetteer vs MuRIL+gazetteer, only when at least one MuRIL system ran."""
    pairs = [(a, b) for a, b in NER_PAIRS if a in results and b in results]
    if not pairs:
        return
    rows = []
    for key in [k for pair in pairs for k in pair]:
        r = results[key]
        per = r["summary"]["exact"]["per_type"]
        rows.append({"system": r["info"].name, "ner": r["info"].ner_backend,
                     **{t: per.get(t, {}).get("f1", 0.0) for t in NER_TYPES},
                     "f1": r["summary"]["exact"]["overall"]["f1"],
                     "en": r["summary"]["language"]["en_exact_f1"], "hi": r["summary"]["language"]["hi_exact_f1"]})
    L += ["## Table 2b · NER backend: spaCy + gazetteer vs MuRIL + gazetteer (exact-match F1)", ""]
    table(rows, [("ner", "NER"), *[(t, t) for t in NER_TYPES], ("f1", "All types"), ("en", "English"), ("hi", "Hinglish")])


# ------------------------------------------------------------------------------ main
def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--quick", action="store_true", help=f"{QUICK_PROMPTS} prompts, {len(QUICK_EPSILONS)} epsilons, small LDP subset")
    ap.add_argument("--limit", type=int, default=None, help="number of test prompts (overrides --quick's 50)")
    ap.add_argument("--ldp-limit", type=int, default=None, help="prompts in the LDP experiment (default 200; 20 with --quick)")
    ap.add_argument("--epsilons", type=float, nargs="+", default=None)
    ap.add_argument("--systems", nargs="+", default=None, help="only these system keys")
    ap.add_argument("--ner-backend", choices=["both", "spacy", "muril"], default="both",
                    help="NER behind the PromptGate systems: compare both (default), or only one. "
                         "MuRIL systems are skipped when backend/models/muril-ner is missing")
    ap.add_argument("--skip-ldp", action="store_true", help="detection metrics only")
    ap.add_argument("--no-ollama", action="store_true", help="skip the local-model LDP comparison")
    ap.add_argument("--delay", type=float, default=4.5, help="seconds between uncached Gemini calls")
    ap.add_argument("--gemini-model", default=None, help="default: EVAL_GEMINI_MODEL or gemini-flash-lite-latest")
    ap.add_argument("--out", type=Path, default=RESULTS)
    args = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)

    t0 = time.perf_counter()
    rows, verified = load_test(args.quick, args.limit)
    print(f"Evaluating {len(rows)} test prompts ({'hand-verified' if verified else 'NOT yet hand-verified'})")
    results, skipped, extra = evaluate_all(rows, args.systems, ner_backend=args.ner_backend)

    ldp: dict[str, Any] | None = None
    if not args.skip_ldp:
        epsilons = args.epsilons or (QUICK_EPSILONS if args.quick else FULL_EPSILONS)
        ldp_limit = args.ldp_limit if args.ldp_limit is not None else (QUICK_LDP_PROMPTS if args.quick else None)
        ldp = ldp_experiment.run(ldp_limit, epsilons, not args.no_ollama, args.delay, args.gemini_model)

    mode = "quick" if args.quick else "full"
    status = "PRELIMINARY" if (args.quick or not verified) else "FINAL (hand-verified test set)"
    note = ("Preliminary numbers: " if status == "PRELIMINARY" else "") + (
        "quick run on a sample of the test split; " if args.quick else "") + (
        "test set is NOT yet hand-verified." if not verified else "test set hand-verified.")
    meta = {
        "status": status, "note": note, "mode": mode, "verified_test_set": verified,
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "n_prompts": len(rows), "n_negative": sum(r["negative"] for r in rows),
        "n_gold_spans": sum(len(r["spans"]) for r in rows), "dataset_seed": 42,
        "systems": [r["info"].name for r in results.values()], "ner_backend_flag": args.ner_backend,
        "ner_backends": {r["info"].name: r["info"].ner_backend for r in results.values() if r["info"].ner_backend}, "skipped": {**skipped, **(ldp or {}).get("skipped", {})},
        "promptgate_actions": extra["pg_actions"], "runtime_s": round(time.perf_counter() - t0),
    }
    files = build_files(results, meta, ldp)
    args.out.mkdir(parents=True, exist_ok=True)
    if ldp is not None:  # only an LDP run replaces LDP files; --skip-ldp keeps the previous ones
        for stale in args.out.glob("ldp_*.json"):
            stale.unlink()  # a route skipped in this run must not leave an old file behind
    for name, payload in files.items():
        (args.out / name).write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    detail = args.out / "detail"
    detail.mkdir(exist_ok=True)
    (detail / "all_systems.json").write_text(json.dumps(
        {k: {"name": v["info"].name, "description": v["info"].description, "ner_backend": v["info"].ner_backend,
             **v["summary"]} for k, v in results.items()},
        indent=2), encoding="utf-8")
    md = results_md(results, meta, ldp, skipped)
    (args.out / "results.md").write_text(md, encoding="utf-8")
    print(f"\nWrote {len(files)} result files + results.md to {args.out}")
    print(md)


if __name__ == "__main__":
    main()
