"""AuditLog: metadata-only storage, migration of old databases, demo rows, daily stats."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.audit import AuditLog


def _row(log: AuditLog, **kw) -> int:
    base = dict(risk_score=0.5, risk_level="MEDIUM", action="SANITIZE", entity_counts={"PAN": 1},
                treatment_counts={"redacted": 1}, epsilon_used=None, route="mock", model="m",
                prompt_length=10, latency_ms=5.0)
    base.update(kw)
    return log.record(**base)


def test_old_database_is_migrated(tmp_path: Path) -> None:
    db = tmp_path / "old.db"
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE audit (id INTEGER PRIMARY KEY AUTOINCREMENT, timestamp TEXT NOT NULL,"
                " risk_score REAL NOT NULL, risk_level TEXT NOT NULL, action TEXT NOT NULL,"
                " entity_counts TEXT NOT NULL, treatment_counts TEXT NOT NULL, epsilon_used REAL,"
                " route TEXT NOT NULL, model TEXT, prompt_length INTEGER NOT NULL, latency_ms REAL NOT NULL)")
    con.execute("INSERT INTO audit (timestamp, risk_score, risk_level, action, entity_counts, treatment_counts,"
                " route, prompt_length, latency_ms) VALUES ('2026-01-01T00:00:00+00:00', 0, 'LOW', 'ALLOW',"
                " '{}', '{}', 'mock', 3, 1)")
    con.commit()
    con.close()
    log = AuditLog(db)
    rows = log.recent()
    assert rows[0]["source"] == "chat" and rows[0]["is_demo"] is False
    AuditLog(db).close()  # opening twice must not fail


def test_demo_rows_are_counted_and_deleted_alone(tmp_path: Path) -> None:
    log = AuditLog(tmp_path / "a.db")
    _row(log)
    for _ in range(3):
        _row(log, is_demo=True)
    assert log.count_demo() == 3 and log.stats()["demo_rows"] == 3
    assert log.delete_demo() == 3
    assert log.count_demo() == 0 and log.stats()["total"] == 1


def test_stats_daily_buckets_cover_seven_days(tmp_path: Path) -> None:
    log = AuditLog(tmp_path / "a.db")
    now = datetime.now(timezone.utc)
    _row(log, timestamp=now, action="BLOCK")
    _row(log, timestamp=now - timedelta(days=3), action="ALLOW")
    _row(log, timestamp=now - timedelta(days=30))  # outside the chart window, still counted in totals
    s = log.stats()
    assert len(s["over_time"]) == 7 and s["total"] == 3
    assert s["over_time"][-1]["by_action"] == {"BLOCK": 1}
    assert s["over_time"][-4]["count"] == 1
    assert sum(d["count"] for d in s["over_time"]) == 2


def test_recent_is_newest_first_and_tolerates_bad_json(tmp_path: Path) -> None:
    log = AuditLog(tmp_path / "a.db")
    now = datetime.now(timezone.utc)
    _row(log, timestamp=now - timedelta(days=1), prompt_length=1)
    _row(log, timestamp=now, prompt_length=2)
    log._conn.execute("UPDATE audit SET entity_counts = 'not json' WHERE prompt_length = 1")
    rows = log.recent()
    assert [r["prompt_length"] for r in rows] == [2, 1] and rows[1]["entity_counts"] == {}
    assert log.stats()["by_entity_type"] == {"PAN": 1}
