"""SQLite audit log. Metadata only: NEVER prompt text, detected values or replies."""

from __future__ import annotations

import json
import sqlite3
import threading
from collections import Counter
from collections.abc import Mapping
from datetime import datetime, timezone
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
    latency_ms REAL NOT NULL
)
"""
_COLUMNS = ("id", "timestamp", "risk_score", "risk_level", "action", "entity_counts",
            "treatment_counts", "epsilon_used", "route", "model", "prompt_length", "latency_ms")


class AuditLog:
    def __init__(self, path: Path | str) -> None:
        self.path = str(path)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(self.path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        with self._lock, self._conn:
            self._conn.execute(_SCHEMA)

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
    ) -> int:
        with self._lock, self._conn:
            cur = self._conn.execute(
                "INSERT INTO audit (timestamp, risk_score, risk_level, action, entity_counts,"
                " treatment_counts, epsilon_used, route, model, prompt_length, latency_ms)"
                " VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (datetime.now(timezone.utc).isoformat(timespec="seconds"), risk_score, risk_level,
                 action, json.dumps(dict(entity_counts)), json.dumps(dict(treatment_counts)),
                 epsilon_used, route, model, prompt_length, latency_ms),
            )
            return int(cur.lastrowid or 0)

    def recent(self, limit: int = 100) -> list[dict[str, Any]]:
        limit = max(1, min(int(limit), 1000))
        with self._lock:
            rows = self._conn.execute(
                f"SELECT {', '.join(_COLUMNS)} FROM audit ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        out = []
        for row in rows:
            item = dict(row)
            item["entity_counts"] = json.loads(item["entity_counts"])
            item["treatment_counts"] = json.loads(item["treatment_counts"])
            out.append(item)
        return out

    def stats(self) -> dict[str, Any]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT timestamp, risk_level, action, entity_counts, treatment_counts, latency_ms FROM audit"
            ).fetchall()
        by_action: Counter[str] = Counter()
        by_level: Counter[str] = Counter()
        by_entity: Counter[str] = Counter()
        by_treatment: Counter[str] = Counter()
        over_time: Counter[str] = Counter()
        total_latency = 0.0
        for r in rows:
            by_action[r["action"]] += 1
            by_level[r["risk_level"]] += 1
            by_entity.update(json.loads(r["entity_counts"]))
            by_treatment.update(json.loads(r["treatment_counts"]))
            over_time[r["timestamp"][:13] + ":00"] += 1  # hourly buckets (UTC)
            total_latency += r["latency_ms"]
        n = len(rows)
        return {
            "total": n,
            "by_action": dict(by_action),
            "by_entity_type": dict(by_entity),
            "by_risk_level": dict(by_level),
            "by_treatment": dict(by_treatment),
            "avg_latency_ms": round(total_latency / n, 2) if n else 0.0,
            "over_time": [{"time": k, "count": v} for k, v in sorted(over_time.items())],
        }
