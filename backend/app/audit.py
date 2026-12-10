"""SQLite audit log. Metadata only: NEVER prompt text, detected values or replies."""

from __future__ import annotations

import json
import sqlite3
import threading
from collections import Counter
from collections.abc import Mapping
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

_SCHEMA = """
CREATE TABLE IF NOT EXISTS audit (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp TEXT NOT NULL,
    risk_score REAL NOT NULL,
    risk_level TEXT NOT NULL,
    action TEXT NOT NULL,
    entity_counts TEXT NOT NULL,
    treatment_counts TEXT NOT NULL,
    epsilon_used REAL,
    route TEXT NOT NULL,
    model TEXT,
    prompt_length INTEGER NOT NULL,
    latency_ms REAL NOT NULL,
    source TEXT NOT NULL DEFAULT 'chat',
    is_demo INTEGER NOT NULL DEFAULT 0
)
"""
# Columns added after the first release; older databases are migrated on open.
_MIGRATIONS = {
    "source": "ALTER TABLE audit ADD COLUMN source TEXT NOT NULL DEFAULT 'chat'",
    "is_demo": "ALTER TABLE audit ADD COLUMN is_demo INTEGER NOT NULL DEFAULT 0",
}
_COLUMNS = ("id", "timestamp", "risk_score", "risk_level", "action", "entity_counts",
            "treatment_counts", "epsilon_used", "route", "model", "prompt_length", "latency_ms",
            "source", "is_demo")
STATS_DAYS = 7


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _json_dict(raw: str | None) -> dict[str, int]:
    try:
        data = json.loads(raw or "{}")
        return {str(k): int(v) for k, v in data.items()} if isinstance(data, dict) else {}
    except (ValueError, TypeError):
        return {}


class AuditLog:
    def __init__(self, path: Path | str) -> None:
        self.path = str(path)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(self.path, check_same_thread=False, timeout=5.0)
        self._conn.row_factory = sqlite3.Row
        with self._lock, self._conn:
            self._conn.execute(_SCHEMA)
            have = {r["name"] for r in self._conn.execute("PRAGMA table_info(audit)")}
            for col, sql in _MIGRATIONS.items():
                if col not in have:
                    self._conn.execute(sql)

    def close(self) -> None:
        self._conn.close()

    def record(
        self,
        *,
        risk_score: float,
        risk_level: str,
        action: str,
        entity_counts: Mapping[str, int],
        treatment_counts: Mapping[str, int],
        epsilon_used: float | None,
        route: str,
        model: str | None,
        prompt_length: int,
        latency_ms: float,
        source: str = "chat",
        is_demo: bool = False,
        timestamp: datetime | None = None,
    ) -> int:
        ts = (timestamp or _now()).astimezone(timezone.utc).isoformat(timespec="seconds")
        with self._lock, self._conn:
            cur = self._conn.execute(
                "INSERT INTO audit (timestamp, risk_score, risk_level, action, entity_counts,"
                " treatment_counts, epsilon_used, route, model, prompt_length, latency_ms, source, is_demo)"
                " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (ts, risk_score, risk_level, action, json.dumps(dict(entity_counts)),
                 json.dumps(dict(treatment_counts)), epsilon_used, route, model, prompt_length,
                 latency_ms, source, int(is_demo)),
            )
            return int(cur.lastrowid or 0)

    def recent(self, limit: int = 100) -> list[dict[str, Any]]:
        limit = max(1, min(int(limit), 1000))
        with self._lock:
            rows = self._conn.execute(
                f"SELECT {', '.join(_COLUMNS)} FROM audit ORDER BY timestamp DESC, id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        out = []
        for row in rows:
            item = dict(row)
            item["entity_counts"] = _json_dict(item["entity_counts"])
            item["treatment_counts"] = _json_dict(item["treatment_counts"])
            item["is_demo"] = bool(item["is_demo"])
            out.append(item)
        return out

    def count_demo(self) -> int:
        with self._lock:
            return int(self._conn.execute("SELECT COUNT(*) FROM audit WHERE is_demo = 1").fetchone()[0])

    def delete_demo(self) -> int:
        """Remove seeded demo rows only. Real audit rows are never touched."""
        with self._lock, self._conn:
            return int(self._conn.execute("DELETE FROM audit WHERE is_demo = 1").rowcount)

    def stats(self, days: int = STATS_DAYS) -> dict[str, Any]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT timestamp, risk_level, action, entity_counts, treatment_counts, latency_ms,"
                " is_demo FROM audit"
            ).fetchall()
        by_action: Counter[str] = Counter()
        by_level: Counter[str] = Counter()
        by_entity: Counter[str] = Counter()
        by_treatment: Counter[str] = Counter()
        # Daily buckets (UTC) for the last `days` days, zero-filled so the chart never has gaps.
        today = _now().date()
        day_keys = [(today - timedelta(days=i)).isoformat() for i in range(days - 1, -1, -1)]
        per_day: dict[str, Counter[str]] = {k: Counter() for k in day_keys}
        total_latency = 0.0
        demo_rows = 0
        for r in rows:
            by_action[r["action"]] += 1
            by_level[r["risk_level"]] += 1
            by_entity.update(_json_dict(r["entity_counts"]))
            by_treatment.update(_json_dict(r["treatment_counts"]))
            day = str(r["timestamp"])[:10]
            if day in per_day:
                per_day[day][r["action"]] += 1
            total_latency += float(r["latency_ms"] or 0)
            demo_rows += int(r["is_demo"] or 0)
        n = len(rows)
        return {
            "total": n,
            "demo_rows": demo_rows,
            "by_action": dict(by_action),
            "by_entity_type": dict(by_entity),
            "by_risk_level": dict(by_level),
            "by_treatment": dict(by_treatment),
            "avg_latency_ms": round(total_latency / n, 2) if n else 0.0,
            "over_time": [
                {"time": k, "count": sum(c.values()), "by_action": dict(c)} for k, c in per_day.items()
            ],
        }
