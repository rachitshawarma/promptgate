"""scripts/seed_demo.py: realistic metadata rows, marked as demo, idempotent, clearable."""

from __future__ import annotations

import importlib.util
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.audit import AuditLog

_SPEC = importlib.util.spec_from_file_location(
    "seed_demo", Path(__file__).resolve().parents[2] / "scripts" / "seed_demo.py")
seed_demo = importlib.util.module_from_spec(_SPEC)  # type: ignore[arg-type]
_SPEC.loader.exec_module(seed_demo)  # type: ignore[union-attr]


def test_rows_are_realistic_and_inside_last_week() -> None:
    now = datetime.now(timezone.utc)
    rows = seed_demo.make_rows(200, seed=1, now=now)
    assert len(rows) == 200 and all(r["is_demo"] for r in rows)
    first_day = (now - timedelta(days=6)).date()
    assert all(first_day <= r["timestamp"].date() and r["timestamp"] <= now for r in rows)
    actions = {r["action"] for r in rows}
    assert actions == {"ALLOW", "SANITIZE", "BLOCK", "PRIVATE_ROUTE"}
    for r in rows:
        assert 0 <= r["risk_score"] <= 1
        if r["action"] == "BLOCK":
            assert r["route"] == "none" and r["model"] is None
        if r["action"] == "PRIVATE_ROUTE":
            assert r["route"] in {"ollama", "mock"}
        assert "text" not in r and "prompt" not in r  # metadata only
    assert len({r["timestamp"].date() for r in rows}) >= 5


def test_main_seeds_once_then_clears(tmp_path: Path, capsys) -> None:
    db = tmp_path / "a.db"
    log = AuditLog(db)
    log.record(risk_score=0, risk_level="LOW", action="ALLOW", entity_counts={}, treatment_counts={},
               epsilon_used=None, route="mock", model=None, prompt_length=1, latency_ms=1)
    log.close()
    assert seed_demo.main(["--db", str(db), "-n", "50", "--seed", "3"]) == 0
    assert seed_demo.main(["--db", str(db), "-n", "50"]) == 0  # second run adds nothing
    assert "already exist" in capsys.readouterr().out
    log = AuditLog(db)
    assert log.count_demo() == 50 and log.stats()["total"] == 51
    log.close()
    seed_demo.main(["--db", str(db), "--clear"])
    log = AuditLog(db)
    assert log.count_demo() == 0 and log.stats()["total"] == 1
    log.close()
