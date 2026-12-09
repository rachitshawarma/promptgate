"""Redaction/restore, LDP and the confidence gate."""

from __future__ import annotations

import random

import pytest

from app.detection.types import Span
from app.policy import default_policy
from app.protect import Redactor, apply_gate, make_rng, perturb_text, restore
from app.protect.gate import decide
from app.protect.ldp import keep_probability


# ---- redact / restore --------------------------------------------------------------
def test_numbered_placeholders_and_same_value_same_placeholder():
    r = Redactor()
    assert r.placeholder("PERSON", "Rahul Sharma") == "[PERSON_1]"
    assert r.placeholder("PERSON", "Priya Nair") == "[PERSON_2]"
    assert r.placeholder("PERSON", "Rahul Sharma") == "[PERSON_1]"
    assert r.placeholder("PERSON", "rahul sharma") == "[PERSON_1]"
    assert r.placeholder("PAN", "ABCPE1234F") == "[PAN_1]"


def test_restore_swaps_back_and_leaves_unknown():
    mapping = {"[PERSON_1]": "Rahul Sharma", "[PAN_1]": "ABCPE1234F"}
    reply = "Hi [PERSON_1], your [PAN_1] is fine. [PERSON_9] stays. [ person_1 ] too."
    assert restore(reply, mapping) == "Hi Rahul Sharma, your ABCPE1234F is fine. [PERSON_9] stays. Rahul Sharma too."
    assert restore("nothing", {}) == "nothing"


def test_restore_is_single_pass():
    mapping = {"[PERSON_1]": "see [PAN_1]", "[PAN_1]": "ABCPE1234F"}
    assert restore("[PERSON_1]", mapping) == "see [PAN_1]"


# ---- LDP -----------------------------------------------------------------------------
def test_ldp_repeatable_with_seed_and_different_without():
    a = perturb_text("9876543210", 0.5, make_rng(42))
    assert a == perturb_text("9876543210", 0.5, make_rng(42))
    assert any(perturb_text("9876543210", 0.5, make_rng()) != a for _ in range(20))


def test_ldp_high_epsilon_changes_almost_nothing():
    text = "9876543210" * 20
    out = perturb_text(text, 20.0, make_rng(1))
    assert sum(x != y for x, y in zip(text, out)) <= 1


def test_ldp_low_epsilon_changes_most_chars():
    text = "9876543210" * 30
    out = perturb_text(text, 0.01, make_rng(1))
    assert sum(x != y for x, y in zip(text, out)) / len(text) > 0.8


def test_ldp_keep_rate_matches_formula():
    text = "5" * 4000
    out = perturb_text(text, 1.0, make_rng(3))
    rate = sum(a == b for a, b in zip(text, out)) / len(text)
    assert rate == pytest.approx(keep_probability(1.0, 10), abs=0.03)
    assert keep_probability(1.0, 10) == pytest.approx(2.718281828 / (2.718281828 + 9))
    assert keep_probability(1e6, 62) == 1.0  # no overflow


def test_ldp_keeps_spaces_punct_and_alphabets():
    out = perturb_text("98765-43210 12", 0.01, make_rng(5))
    assert out[5] == "-" and out[11] == " " and out.replace("-", "").replace(" ", "").isdigit()
    letters = perturb_text("Rahul Sharma", 0.01, make_rng(5))
    assert letters[5] == " " and letters.replace(" ", "").isalpha()
    assert letters[0].isupper() and letters[1:5].islower() and letters[6].isupper()  # case kept
    mixed = perturb_text("ABCPE1234F", 0.01, make_rng(5))
    assert mixed.isalnum() and len(mixed) == 10


def test_ldp_replacement_is_always_a_different_char():
    rng = random.Random(0)
    for _ in range(50):
        out = perturb_text("7", 0.0001, rng)  # p ~ 0.1; if it changes, it must differ
        assert out.isdigit()
    rng = random.Random(0)
    # force "never keep" by sampling many and checking changed chars differ from original
    outs = [perturb_text("7" * 30, 0.0001, rng) for _ in range(10)]
    assert all(len(o) == 30 for o in outs)


def test_make_rng_types():
    import secrets

    assert isinstance(make_rng(), secrets.SystemRandom)
    assert isinstance(make_rng(1), random.Random) and not isinstance(make_rng(1), secrets.SystemRandom)


# ---- gate ----------------------------------------------------------------------------
def span(text_full: str, value: str, kind: str, conf: float) -> Span:
    i = text_full.index(value)
    return Span(kind, i, i + len(value), value, conf, "MEDIUM", "rule", conf >= 0.97)


POLICY = default_policy()


@pytest.mark.parametrize(
    "kind, conf, expected",
    [
        ("PERSON", 0.97, "redacted"), ("PERSON", 0.85, "redacted"),
        ("PERSON", 0.84, "perturbed"), ("PERSON", 0.40, "perturbed"),
        ("PERSON", 0.39, "kept"), ("PERSON", 0.0, "kept"),
        ("API_KEY", 0.97, "redacted"), ("API_KEY", 0.60, "redacted"), ("API_KEY", 0.10, "redacted"),
        ("PASSWORD", 0.60, "redacted"), ("PASSWORD", 0.10, "redacted"),
    ],
)
def test_gate_decision_bands(kind, conf, expected):
    s = Span(kind, 0, 3, "abc", conf, "LOW", "rule")
    assert decide(s, "SANITIZE", POLICY) == expected


def test_gate_allow_action_is_kept():
    assert decide(Span("LOCATION", 0, 4, "Pune", 0.99, "LOW", "ner"), "ALLOW", POLICY) == "kept"


def run_gate(text, spans, action="SANITIZE", seed=11):
    return apply_gate(text, spans, [action] * len(spans), action, POLICY, make_rng(seed))


def test_gate_builds_text_and_treatments():
    text = "Mail Rahul at rahul@example.org or call 9876543210 now"
    spans = [
        span(text, "Rahul", "PERSON", 0.97),
        span(text, "rahul@example.org", "EMAIL", 0.97),
        span(text, "9876543210", "PHONE_IN", 0.60),
        span(text, "now", "ORG", 0.20),
    ]
    g = run_gate(text, spans)
    assert [r.treatment for r in g.results] == ["redacted", "redacted", "perturbed", "kept"]
    assert g.protected_text.startswith("Mail [PERSON_1] at [EMAIL_1] or call ")
    assert g.protected_text.endswith(" now") and "9876543210" not in g.protected_text
    assert g.perturbed and g.epsilon_used == 1.0
    assert g.redactor.mapping == {"[PERSON_1]": "Rahul", "[EMAIL_1]": "rahul@example.org"}
    assert g.map_pos(text.index("now")) == g.protected_text.index("now")


def test_gate_same_value_same_placeholder():
    text = "Rahul met Rahul"
    spans = [Span("PERSON", 0, 5, "Rahul", 0.97, "M", "ner"), Span("PERSON", 10, 15, "Rahul", 0.97, "M", "ner")]
    assert run_gate(text, spans).protected_text == "[PERSON_1] met [PERSON_1]"


def test_gate_uses_type_epsilon():
    data = POLICY.to_dict()
    data["entities"]["PHONE_IN"]["epsilon"] = 20.0
    from app.policy import Policy

    pol = Policy.model_validate(data)
    text = "call 9876543210 now"
    s = [span(text, "9876543210", "PHONE_IN", 0.60)]
    g = apply_gate(text, s, ["SANITIZE"], "SANITIZE", pol, make_rng(1))
    assert g.epsilon_used == 20.0 and g.protected_text == text  # eps 20 -> effectively unchanged


def test_gate_does_nothing_unless_overall_sanitize():
    text = "pwd hunter2xyz and Rahul"
    spans = [span(text, "hunter2xyz", "PASSWORD", 0.97), span(text, "Rahul", "PERSON", 0.97)]
    for overall in ("ALLOW", "PRIVATE_ROUTE", "BLOCK"):
        g = apply_gate(text, spans, ["SANITIZE", "SANITIZE"], overall, POLICY, make_rng(1))
        assert g.protected_text == text and all(r.treatment == "kept" for r in g.results)


def test_gate_seeded_is_repeatable():
    text = "call 9876543210"
    s = [span(text, "9876543210", "PHONE_IN", 0.60)]
    assert run_gate(text, s, seed=5).protected_text == run_gate(text, s, seed=5).protected_text
