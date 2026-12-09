from __future__ import annotations

import re
from collections import Counter

import pytest

import generator
from app.detection.validators import aadhaar_valid, gstin_valid, pan_valid, verhoeff_valid


@pytest.fixture(scope="module")
def splits() -> dict[str, list[generator.Prompt]]:
    return generator.generate(42)


def test_split_sizes_and_balance(splits: dict[str, list[generator.Prompt]]) -> None:
    assert {k: len(v) for k, v in splits.items()} == {"train": 2000, "val": 300, "test": 500}
    test = splits["test"]
    assert sum(p.negative for p in test) == 100
    assert Counter(p.lang for p in test) == {"en": 250, "hi": 250}
    assert Counter(p.lang for p in splits["train"]) == {"en": 1000, "hi": 1000}


def test_offsets_are_exact_and_negatives_unlabelled(splits: dict[str, list[generator.Prompt]]) -> None:
    for prompts in splits.values():
        generator.check(prompts)
        for p in prompts:
            for s in p.spans:
                assert p.text[s["start"]:s["end"]] == s["text"]
            if p.negative:
                assert p.spans == []
            else:
                assert p.spans, p.id


def test_deterministic_and_texts_unique(splits: dict[str, list[generator.Prompt]]) -> None:
    again = generator.generate(42)
    assert [p.text for p in again["test"]] == [p.text for p in splits["test"]]
    texts = [p.text for ps in splits.values() for p in ps]
    assert len(texts) == len(set(texts)), "a prompt appears twice (train/test leakage)"
    assert generator.generate(7)["test"][0].text != splits["test"][0].text


def test_identifier_values_are_valid(splits: dict[str, list[generator.Prompt]]) -> None:
    for p in splits["test"] + splits["val"]:
        for s in p.spans:
            digits = re.sub(r"\D", "", s["text"])
            if s["type"] == "AADHAAR":
                assert aadhaar_valid(digits) and verhoeff_valid(digits)
            elif s["type"] == "PAN":
                assert pan_valid(s["text"].upper())
            elif s["type"] == "GSTIN":
                assert gstin_valid(s["text"])


def test_negative_decoys_fail_validation(splits: dict[str, list[generator.Prompt]]) -> None:
    twelve = [m for p in splits["train"] if p.negative for m in re.findall(r"(?<!\d)[2-9]\d{3} ?\d{4} ?\d{4}(?!\d)", p.text)]
    assert twelve, "expected 12-digit look-alikes in the negative set"
    assert not any(verhoeff_valid(re.sub(r"\D", "", n)) for n in twelve)


def test_both_languages_cover_all_scenarios(splits: dict[str, list[generator.Prompt]]) -> None:
    seen = Counter((p.scenario, p.lang) for p in splits["train"] if not p.negative)
    assert {s for s, _ in seen} == {"coding", "hr", "banking", "support", "business", "personal"}
    assert all(c > 50 for c in seen.values())


def test_template_count() -> None:
    positives, negatives = generator.load_templates()
    assert 140 <= len(positives) <= 170
    assert len(negatives) >= 30
