from __future__ import annotations

import json
from pathlib import Path

import pytest

import run_all as ra
import systems as sy


def test_quick_run_writes_every_result_file(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    ra.main(["--quick", "--limit", "24", "--skip-ldp", "--systems", "pg_full", "abl_regex_val", "pg_keep_uncertain", "--out", str(tmp_path)])
    names = {p.name for p in tmp_path.glob("*.json")}
    assert {"baselines.json", "ablation.json", "language.json", "per_type.json", "run_info.json"} <= names
    assert (tmp_path / "results.md").exists() and (tmp_path / "detail" / "all_systems.json").exists()
    base = json.loads((tmp_path / "baselines.json").read_text(encoding="utf-8"))
    assert base["kind"] == "baselines" and base["rows"][0]["system"] == "PromptGate (full)"
    assert {"precision", "recall", "f1", "leak_rate", "fpr_negative", "latency_median_ms", "latency_p95_ms"} <= set(base["rows"][0])
    lang = json.loads((tmp_path / "language.json").read_text(encoding="utf-8"))
    assert {"english_f1", "hinglish_f1"} <= set(lang["rows"][0])
    info = json.loads((tmp_path / "run_info.json").read_text(encoding="utf-8"))
    assert info["status"] == "PRELIMINARY" and info["n_prompts"] == 24
    md = (tmp_path / "results.md").read_text(encoding="utf-8")
    assert "PRELIMINARY" in md and "Table 1" in md and "hand-verified" in md


def test_ldp_files_use_the_epsilon_sweep_shape() -> None:
    result = {"pg_full": {"info": sy.SystemInfo("pg_full", "PromptGate (full)", "", "both"), "summary": _summary()}}
    ldp = {"runs": [{"route": "gemini", "model": "m", "n_prompts": 4, "llm_errors": 0, "aborted": None,
                     "points": [{"epsilon": 2, "selective_sensitive_recon_rate": 0.1, "whole_sensitive_recon_rate": 0.0, "n_fp_spans": 3,
                                 "selective_bertscore_f1": None}]}], "skipped": {}, "subset": {}}
    ldp["subset"] = {"prompts": 4, "english": 2, "hinglish": 2, "negatives": 1}
    md = ra.results_md(result, {"note": "n", "status": "PRELIMINARY", "generated_at": "now", "mode": "quick", "n_prompts": 4,
                                "n_negative": 1, "n_gold_spans": 3, "dataset_seed": 42}, ldp, {"llm_guard": "not installed"})
    assert "Table 5" in md and "ε = 2" in md and "llm_guard" in md and "Reconstruction model: gemini / m" in md
    files = ra.build_files(result, {"note": "n", "status": "PRELIMINARY"}, ldp)
    sweep = files["ldp_gemini.json"]
    assert sweep["kind"] == "epsilon_sweep" and sweep["points"][0]["epsilon"] == 2
    assert "selective_bertscore_f1" not in sweep["points"][0]  # null values are dropped


def _summary() -> dict:
    block = {"overall": {"precision": 1.0, "recall": 1.0, "f1": 1.0}, "per_type": {"PAN": {"precision": 1.0, "recall": 1.0, "f1": 1.0, "support": 3}}}
    return {"exact": block, "partial": block, "language": {"en_exact_f1": 1.0, "hi_exact_f1": 0.9, "en_partial_f1": 1.0, "hi_partial_f1": 1.0},
            "leak_rate": 0.0, "prompt_leak_rate": 0.0, "fpr_negative": 0.0, "fp_spans_per_negative": 0.0,
            "latency_median_ms": 1.0, "latency_p95_ms": 2.0}


def test_verified_file_is_preferred(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "test.jsonl").write_text(json.dumps({"id": "a", "lang": "en", "negative": True, "spans": [], "text": "x"}) + "\n", encoding="utf-8")
    monkeypatch.setattr(ra, "DATASET", tmp_path)
    assert ra.load_test(False, None)[1] is False
    (tmp_path / "test.verified.jsonl").write_text(json.dumps({"id": "b", "lang": "en", "negative": True, "spans": [], "text": "y"}) + "\n", encoding="utf-8")
    rows, verified = ra.load_test(False, None)
    assert verified and rows[0]["id"] == "b"


def test_quick_sample_is_seeded() -> None:
    a, _ = ra.load_test(True, None)
    b, _ = ra.load_test(True, None)
    assert len(a) == 50 and [r["id"] for r in a] == [r["id"] for r in b]


def test_ner_comparison_table_only_when_muril_ran() -> None:
    meta = {"note": "n", "status": "PRELIMINARY", "generated_at": "now", "mode": "quick", "n_prompts": 4,
            "n_negative": 1, "n_gold_spans": 3, "dataset_seed": 42}
    spacy = {"pg_full": {"info": sy.SystemInfo("pg_full", "PromptGate (full)", "", "both", "spacy"), "summary": _summary()}}
    assert "Table 2b" not in ra.results_md(spacy, meta, None, {})
    both = {**spacy, "pg_full_muril": {"info": sy.SystemInfo("pg_full_muril", "PromptGate (full, MuRIL)", "", "both", "muril"),
                                       "summary": _summary()}}
    md = ra.results_md(both, meta, None, {})
    assert "Table 2b" in md and "| PromptGate (full, MuRIL) | muril |" in md
