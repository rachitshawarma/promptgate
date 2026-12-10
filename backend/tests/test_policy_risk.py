"""Policy loading/validation/precedence and risk scoring."""

from __future__ import annotations

import pytest
import yaml
from pydantic import ValidationError

from app.detection.types import Span
from app.policy import Policy, PolicyStore, default_policy, resolve
from app.risk import build_reasons, risk_level, risk_score


def sp(kind: str, conf: float = 0.97, validated: bool = True, start: int = 0) -> Span:
    return Span(kind, start, start + 5, "x" * 5, conf, "LOW", "rule", validated)


def test_default_policy_matches_spec():
    p = default_policy()
    assert len(p.entities) == 14
    assert (p.global_.tau_high, p.global_.tau_low, p.global_.demo_seed) == (0.85, 0.40, None)
    assert p.entities["AADHAAR"].action == "BLOCK" and p.entities["AADHAAR"].min_confidence == 0.85
    assert p.entities["API_KEY"].action == "BLOCK"
    assert p.entities["PASSWORD"].action == "PRIVATE_ROUTE"
    assert p.entities["LOCATION"].action == "ALLOW"
    assert p.entities["PAN"].action == "SANITIZE" and p.entities["PAN"].severity == "HIGH"


def test_shipped_policies_yaml_is_valid_and_equals_defaults(tmp_path):
    from app.config import BACKEND_DIR

    store = PolicyStore(BACKEND_DIR / "policies.yaml")
    assert store.load_error is None
    assert store.policy.to_dict() == default_policy().to_dict()


@pytest.mark.parametrize(
    "kinds, expected",
    [
        ([], "ALLOW"),
        (["LOCATION"], "ALLOW"),
        (["LOCATION", "PAN"], "SANITIZE"),
        (["PAN", "PASSWORD"], "PRIVATE_ROUTE"),
        (["PASSWORD", "API_KEY", "PAN"], "BLOCK"),
        (["AADHAAR"], "BLOCK"),
    ],
)
def test_strongest_action_wins(kinds, expected):
    assert resolve(default_policy(), [sp(k) for k in kinds]).action == expected


def test_low_confidence_aadhaar_is_only_sanitized():
    d = resolve(default_policy(), [sp("AADHAAR", conf=0.55, validated=False)])
    assert d.action == "SANITIZE" and d.span_actions == ["SANITIZE"]


def test_missing_entities_fall_back_to_defaults():
    p = Policy.model_validate({"entities": {"PAN": {"severity": "LOW", "action": "ALLOW"}}})
    assert p.entities["PAN"].action == "ALLOW" and p.entities["AADHAAR"].action == "BLOCK"


@pytest.mark.parametrize(
    "patch",
    [
        {"global": {"tau_low": 0.9, "tau_high": 0.5}},
        {"global": {"tau_high": 1.5}},
        {"entities": {"PAN": {"severity": "EXTREME", "action": "BLOCK"}}},
        {"entities": {"PAN": {"severity": "LOW", "action": "DELETE"}}},
        {"entities": {"PAN": {"severity": "LOW", "action": "ALLOW", "epsilon": 0}}},
        {"entities": {"NOT_A_TYPE": {"severity": "LOW", "action": "ALLOW"}}},
    ],
)
def test_invalid_policies_are_rejected(patch):
    with pytest.raises(ValidationError):
        Policy.model_validate(patch)


def test_store_save_and_reload_roundtrip(tmp_path):
    path = tmp_path / "policies.yaml"
    store = PolicyStore(path)  # missing file -> defaults, error recorded
    assert store.load_error is not None and store.policy.entities["PAN"].action == "SANITIZE"
    data = default_policy().to_dict()
    data["entities"]["PAN"]["action"] = "BLOCK"
    data["global"]["demo_seed"] = 7
    store.save(Policy.model_validate(data))
    assert store.load_error is None
    fresh = PolicyStore(path)
    assert fresh.policy.entities["PAN"].action == "BLOCK" and fresh.policy.global_.demo_seed == 7
    assert yaml.safe_load(path.read_text(encoding="utf-8"))["global"]["demo_seed"] == 7


def test_broken_yaml_falls_back_to_defaults(tmp_path):
    path = tmp_path / "policies.yaml"
    path.write_text("global: [unclosed", encoding="utf-8")
    store = PolicyStore(path)
    assert store.load_error and store.policy.entities["AADHAAR"].action == "BLOCK"


# ---- risk ------------------------------------------------------------------------
def test_risk_formula_and_bands():
    p = default_policy()
    assert risk_score([], p) == 0.0
    assert risk_score([sp("AADHAAR", 0.97)], p) == 0.97
    # 1 - (1-0.5*0.8)(1-0.8*1.0) = 1 - 0.6*0.2 = 0.88
    assert risk_score([sp("EMAIL", 0.8), sp("PAN", 1.0)], p) == pytest.approx(0.88)
    assert [risk_level(x) for x in (0.0, 0.49, 0.5, 0.74, 0.75, 0.89, 0.9, 1.0)] == [
        "LOW", "LOW", "MEDIUM", "MEDIUM", "HIGH", "HIGH", "CRITICAL", "CRITICAL"]


def test_severity_comes_from_policy():
    data = default_policy().to_dict()
    data["entities"]["EMAIL"]["severity"] = "CRITICAL"
    assert risk_score([sp("EMAIL", 1.0)], Policy.model_validate(data)) == 1.0


def test_reasons_are_readable():
    p = default_policy()
    spans = [sp("AADHAAR"), sp("PERSON", 0.8, validated=False, start=10)]
    d = resolve(p, spans)
    reasons = build_reasons(spans, p, d, risk_score(spans, p))
    assert reasons[0] == "Validated Aadhaar number (CRITICAL) -> BLOCK"
    assert reasons[1] == "Possible person name (MEDIUM, confidence 0.80) -> SANITIZE"
    assert "strongest action: BLOCK" in reasons[-1]
    assert build_reasons([], p, resolve(p, []), 0.0) == ["No sensitive entities detected -> ALLOW"]


def test_policy_save_failure_is_reported_not_crashing(tmp_path, monkeypatch) -> None:
    import os

    import pytest

    from app.policy import PolicySaveError, PolicyStore, default_policy

    store = PolicyStore(tmp_path / "p.yaml")

    def locked(*_a, **_k):
        raise PermissionError("locked")

    monkeypatch.setattr(os, "replace", locked)
    with pytest.raises(PolicySaveError):
        store.save(default_policy())
    assert not (tmp_path / "p.yaml.tmp").exists()


def test_active_policy_severity_drives_detection(tmp_path) -> None:
    from app.detection.severity import severity_for
    from app.policy import PolicyStore, default_policy

    store = PolicyStore(tmp_path / "p.yaml")
    pol = default_policy()
    pol.entities["IFSC"].severity = "HIGH"
    store.save(pol)
    assert severity_for("IFSC") == "HIGH"
    pol.entities["IFSC"].severity = "LOW"
    store.save(pol)
    assert severity_for("IFSC") == "LOW"


def test_saving_unchanged_policy_keeps_file_identical(tmp_path) -> None:
    import shutil

    from app.config import BACKEND_DIR
    from app.policy import PolicyStore

    target = tmp_path / "policies.yaml"
    shutil.copy(BACKEND_DIR / "policies.yaml", target)
    before = target.read_bytes()
    store = PolicyStore(target)
    store.save(store.policy)
    assert target.read_bytes() == before
    assert PolicyStore(target).policy == store.policy
