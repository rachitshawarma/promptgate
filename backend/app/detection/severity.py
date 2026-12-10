"""Default severity per entity type, read from policies.yaml (cached)."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import yaml

from app.config import BACKEND_DIR

# Fallback when policies.yaml is missing/broken (matches CLAUDE.md defaults).
DEFAULT_SEVERITY: dict[str, str] = {
    "AADHAAR": "CRITICAL", "API_KEY": "CRITICAL",
    "PASSWORD": "HIGH", "PAN": "HIGH",
    "GSTIN": "MEDIUM", "UPI_ID": "MEDIUM", "PHONE_IN": "MEDIUM", "EMAIL": "MEDIUM",
    "IP_ADDRESS": "MEDIUM", "PERSON": "MEDIUM",
    "ORG": "LOW", "IFSC": "LOW", "VEHICLE_IN": "LOW", "LOCATION": "LOW",
}
SEVERITY_WEIGHT = {"LOW": 0.20, "MEDIUM": 0.50, "HIGH": 0.80, "CRITICAL": 1.00}


@lru_cache(maxsize=4)
def _load(path: str) -> dict[str, str]:
    severities = dict(DEFAULT_SEVERITY)
    try:
        data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
        for name, cfg in (data.get("entities") or {}).items():
            sev = str((cfg or {}).get("severity", "")).upper()
            if sev in SEVERITY_WEIGHT:
                severities[name] = sev
    except Exception:
        pass
    return severities


# Set by the running app's PolicyStore so detection uses the *active* policy (which may live in
# another file, e.g. a temp copy in tests) instead of re-reading backend/policies.yaml.
_active: dict[str, str] | None = None


def set_active(severities: dict[str, str] | None) -> None:
    global _active
    _active = dict(severities) if severities is not None else None


def severity_for(entity_type: str, policies_path: Path | None = None) -> str:
    if policies_path is None and _active is not None:
        return _active.get(entity_type, "LOW")
    path = str(policies_path or BACKEND_DIR / "policies.yaml")
    return _load(path).get(entity_type, "LOW")


def clear_cache() -> None:
    """Call after policies.yaml changes."""
    _load.cache_clear()
