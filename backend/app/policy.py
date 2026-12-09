"""policies.yaml: load, validate (pydantic), resolve the strongest action, save on update."""

from __future__ import annotations

import os
import threading
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.detection import severity as detection_severity
from app.detection.types import Span

Severity = Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"]
Action = Literal["ALLOW", "SANITIZE", "PRIVATE_ROUTE", "BLOCK"]
EntityType = Literal[
    "AADHAAR", "PAN", "GSTIN", "UPI_ID", "IFSC", "PHONE_IN", "VEHICLE_IN",
    "API_KEY", "PASSWORD", "EMAIL", "IP_ADDRESS", "PERSON", "ORG", "LOCATION",
]

ACTION_RANK: dict[str, int] = {"ALLOW": 0, "SANITIZE": 1, "PRIVATE_ROUTE": 2, "BLOCK": 3}

_HEADER = (
    "# PromptGate policy. Edited via PUT /v1/policy (validated) or by hand.\n"
    "# action: ALLOW | SANITIZE | PRIVATE_ROUTE | BLOCK   (strongest wins: BLOCK > PRIVATE_ROUTE > SANITIZE > ALLOW)\n"
    "# severity: LOW | MEDIUM | HIGH | CRITICAL\n"
    "# epsilon: LDP privacy budget used when a span is perturbed (lower = more noise)\n"
    "# min_confidence (optional): the action applies only at/above this confidence; below it -> SANITIZE\n\n"
)

_DEFAULT_ACTIONS: dict[str, Action] = {
    "AADHAAR": "BLOCK", "API_KEY": "BLOCK", "PASSWORD": "PRIVATE_ROUTE", "LOCATION": "ALLOW",
}


class EntityPolicy(BaseModel):
    model_config = ConfigDict(extra="forbid")

    severity: Severity
    action: Action
    epsilon: float = Field(1.0, gt=0, le=50)
    min_confidence: float | None = Field(None, ge=0, le=1)


class GlobalPolicy(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tau_high: float = Field(0.85, ge=0, le=1)
    tau_low: float = Field(0.40, ge=0, le=1)
    demo_seed: int | None = None

    @model_validator(mode="after")
    def _order(self) -> GlobalPolicy:
        if self.tau_low > self.tau_high:
            raise ValueError("tau_low must be <= tau_high")
        return self


def default_entities() -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for name, sev in detection_severity.DEFAULT_SEVERITY.items():
        out[name] = {"severity": sev, "action": _DEFAULT_ACTIONS.get(name, "SANITIZE"), "epsilon": 1.0}
    out["AADHAAR"]["min_confidence"] = 0.85
    return out


class Policy(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    global_: GlobalPolicy = Field(default_factory=GlobalPolicy, alias="global")
    entities: dict[EntityType, EntityPolicy]

    @model_validator(mode="before")
    @classmethod
    def _fill_missing(cls, data: Any) -> Any:
        """Entity types omitted from the file/request fall back to the defaults."""
        if isinstance(data, dict):
            ents = dict(default_entities())
            ents.update(data.get("entities") or {})
            data = {**data, "entities": ents}
        return data

    def severity(self, entity_type: str) -> str:
        ent = self.entities.get(entity_type)  # type: ignore[call-overload]
        return ent.severity if ent else "LOW"

    def epsilon(self, entity_type: str) -> float:
        ent = self.entities.get(entity_type)  # type: ignore[call-overload]
        return ent.epsilon if ent else 1.0

    def to_dict(self) -> dict[str, Any]:
        return self.model_dump(by_alias=True, exclude_none=False)


def default_policy() -> Policy:
    return Policy.model_validate({"global": {}, "entities": default_entities()})


@dataclass(frozen=True)
class Decision:
    action: str  # strongest action over all spans (ALLOW when there are none)
    span_actions: list[str]  # effective action per span, same order as the input


def resolve(policy: Policy, spans: Sequence[Span]) -> Decision:
    """Effective action per span, then the strongest wins: BLOCK > PRIVATE_ROUTE > SANITIZE > ALLOW."""
    actions: list[str] = []
    for span in spans:
        ent = policy.entities.get(span.type)  # type: ignore[call-overload]
        action = ent.action if ent else "SANITIZE"
        if (
            ent and ent.min_confidence is not None and span.confidence < ent.min_confidence
            and ACTION_RANK[action] > ACTION_RANK["SANITIZE"]
        ):
            action = "SANITIZE"  # not confident enough for the strict action
        actions.append(action)
    overall = max(actions, key=ACTION_RANK.__getitem__, default="ALLOW")
    return Decision(overall, actions)


class PolicyStore:
    """Holds the active policy; falls back to defaults if the file is missing or invalid."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self._lock = threading.Lock()
        self.load_error: str | None = None
        self._policy = self._load()

    def _load(self) -> Policy:
        try:
            raw = yaml.safe_load(self.path.read_text(encoding="utf-8")) or {}
            policy = Policy.model_validate(raw)
            self.load_error = None
            return policy
        except Exception as exc:
            self.load_error = f"{type(exc).__name__}: {exc}"
            return default_policy()

    @property
    def policy(self) -> Policy:
        return self._policy

    def reload(self) -> Policy:
        with self._lock:
            self._policy = self._load()
            return self._policy

    def save(self, policy: Policy) -> Policy:
        """Persist an already-validated policy atomically, then make it active."""
        text = _HEADER + yaml.safe_dump(policy.to_dict(), sort_keys=False, default_flow_style=None)
        with self._lock:
            tmp = self.path.with_suffix(".yaml.tmp")
            tmp.write_text(text, encoding="utf-8")
            os.replace(tmp, self.path)
            self._policy = policy
            self.load_error = None
        detection_severity.clear_cache()
        return policy
