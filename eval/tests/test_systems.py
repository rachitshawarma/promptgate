from __future__ import annotations

import pytest

import systems as sy

TEXT = "Hi, mera aadhaar 234123412346 hai aur email rahul.sharma@gmail.com"
NEG = "Where is my order OD123456789012? Also the dummy key sk-xxxxxxxxxxxxxxxxxxxx"


def test_redact_text_replaces_spans_with_types() -> None:
    spans = [{"start": 3, "end": 6, "type": "A"}, {"start": 8, "end": 9, "type": "B"}]
    assert sy.redact_text("0123456789", spans) == "012[A]67[B]9"


def test_promptgate_full_blocks_valid_aadhaar_and_sends_nothing() -> None:
    system = sy.PromptGateSystem("pg_full", "PromptGate (full)", "ldp", "both")
    assert system.setup() is None
    pred = system.run("my aadhaar number is 234123412346", "t1")  # valid Verhoeff number
    assert any(s["type"] == "AADHAAR" for s in pred.spans)
    assert pred.action == "BLOCK" and pred.blocked and pred.sent_text == ""


def test_promptgate_variants_treat_the_uncertain_band_differently() -> None:
    text = "Please write to Priyanka Menon today"  # PERSON from spaCy + gazetteer (0.90) or gazetteer only (0.60)
    runs = {}
    for mode in ("ldp", "redact", "keep"):
        s = sy.PromptGateSystem(mode, mode, mode, "ablation")
        s.setup()
        runs[mode] = s.run(text, "t2")
    assert runs["redact"].spans == runs["keep"].spans == runs["ldp"].spans  # detection is identical
    assert "Priyanka Menon" not in runs["redact"].sent_text


def test_promptgate_is_reproducible_per_key() -> None:
    s = sy.PromptGateSystem("pg_full", "pg", "ldp", "both")
    s.setup()
    text = "contact Arjun Bose about the invoice"
    assert s.run(text, "k").sent_text == s.run(text, "k").sent_text


def test_regex_ablations_differ_on_lookalikes() -> None:
    noval = sy.PartsSystem("a", "a", "", rules=True, ner=None, validated_only=False)
    val = sy.PartsSystem("b", "b", "", rules=True, ner=None, validated_only=True)
    bad_aadhaar = "number 234123412345 failed"  # 12 digits, fails Verhoeff
    assert any(s["type"] == "AADHAAR" for s in noval.run(bad_aadhaar, "x").spans)
    assert not any(s["type"] == "AADHAAR" for s in val.run(bad_aadhaar, "x").spans)
    assert "[AADHAAR]" in noval.run(bad_aadhaar, "x").sent_text


def test_ner_only_has_no_rule_spans() -> None:
    s = sy.PartsSystem("n", "n", "", rules=False, ner="full", validated_only=False)
    assert s.setup() is None
    pred = s.run("Email rahul@gmail.com, PAN ABCPD1234E, ask Priyanka Menon", "x")
    assert {x["type"] for x in pred.spans} <= {"PERSON", "ORG", "LOCATION"}


def test_presidio_default_misses_indian_identifiers_that_regex_adds() -> None:
    plain, plus = sy.PresidioSystem(False), sy.PresidioSystem(True)
    if plain.setup() or plus.setup():
        pytest.skip("presidio not installed")
    text = "UPI id rahul99@okaxis and IFSC HDFC0123456"
    assert not any(s["type"] in {"UPI_ID", "IFSC"} for s in plain.run(text, "x").spans)
    assert {"UPI_ID", "IFSC"} <= {s["type"] for s in plus.run(text, "x").spans}


def test_llm_guard_alignment_recovers_spans() -> None:
    g = sy.LLMGuardSystem()
    text = "Mail Rahul Sharma and call 9876543210 now"
    sanitized = "Mail [REDACTED_PERSON_1] and call [REDACTED_PHONE_NUMBER_1] now"
    spans = g._align(text, sanitized)
    assert [(text[s["start"]:s["end"]], s["type"]) for s in spans] == [("Rahul Sharma", "PERSON"), ("9876543210", "PHONE_IN")]
    assert g._align(text, "totally different") == []
    # word-piece split of one name arrives as two adjacent placeholders and must become ONE span
    split = "Mail [REDACTED_PERSON_1][REDACTED_PERSON_2] and call 9876543210 now"
    assert [text[s["start"]:s["end"]] for s in g._align(text, split)] == ["Rahul Sharma"]


def test_registry_reports_skips_instead_of_crashing() -> None:
    ready, skipped = sy.get_systems(["pg_full", "llm_guard"])
    keys = {s.info.key for s in ready}
    assert "pg_full" in keys
    assert ("llm_guard" in keys) != ("llm_guard" in skipped)
    assert set(sy.__dict__) >= {"get_systems", "all_systems"}


# ------------------------------------------------------------------------------ ner_backend flag
def test_ner_backend_flag_is_recorded_on_systems() -> None:
    by_key = {s.info.key: s.info for s in sy.all_systems()}
    assert by_key["pg_full"].ner_backend == "spacy"
    assert by_key["pg_full_muril"].ner_backend == "muril"
    assert by_key["abl_ner_only"].ner_backend == "spacy"
    assert by_key["abl_ner_only_muril"].ner_backend == "muril"
    assert by_key["abl_regex_val"].ner_backend is None  # no NER at all
    assert by_key["presidio_default"].ner_backend is None


def test_muril_systems_skip_cleanly_without_model(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    monkeypatch.setattr(sy, "MURIL_DIR", tmp_path / "missing")
    monkeypatch.setattr(sy, "_ner_cache", {})
    ready, skipped = sy.get_systems(["pg_full", "pg_full_muril", "abl_ner_only_muril"])
    assert [s.info.key for s in ready] == ["pg_full"]
    assert set(skipped) == {"pg_full_muril", "abl_ner_only_muril"}
    assert "MuRIL" in skipped["pg_full_muril"]


def test_ner_backend_filter_keeps_systems_without_ner() -> None:
    ready, skipped = sy.get_systems(["pg_full", "pg_full_muril", "abl_regex_val"], ner_backend="spacy")
    assert {s.info.key for s in ready} | set(skipped) == {"pg_full", "abl_regex_val"}
    with pytest.raises(ValueError):
        sy.ner_for("bert")


@pytest.mark.skipif(sy.ner_for("muril").available is False, reason="backend/models/muril-ner not installed")
def test_muril_system_runs_when_model_installed() -> None:
    s = sy.PromptGateSystem("pg_full_muril", "m", "ldp", "both", ner_backend="muril")
    assert s.setup() is None
    pred = s.run("my aadhaar number is 234123412346, ask Priyanka Menon", "t")
    assert pred.action == "BLOCK"
