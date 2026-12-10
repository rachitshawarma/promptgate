"""Fill the audit database with ~200 realistic demo rows spread over the last 7 days.

The rows are METADATA ONLY (like every audit row) and are marked is_demo=1, so the Audit page
can show a "Demo data" badge and remove exactly these rows with its "Clear demo data" button.

    backend\\.venv\\Scripts\\python.exe scripts\\seed_demo.py            # add ~200 demo rows
    backend\\.venv\\Scripts\\python.exe scripts\\seed_demo.py --clear    # remove all demo rows
    backend\\.venv\\Scripts\\python.exe scripts\\seed_demo.py --force    # add more even if some exist

The backend does not need to be running (it writes backend/promptgate.db directly; SQLite
handles the running server reading at the same time).
"""

from __future__ import annotations

import argparse
import random
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent / "backend"
sys.path.insert(0, str(BACKEND))

from app.audit import AuditLog  # noqa: E402
from app.config import get_settings  # noqa: E402

WEIGHT = {"LOW": 0.20, "MEDIUM": 0.50, "HIGH": 0.80, "CRITICAL": 1.00}
SEVERITY = {
    "AADHAAR": "CRITICAL", "API_KEY": "CRITICAL", "PASSWORD": "HIGH", "PAN": "HIGH",
    "GSTIN": "MEDIUM", "UPI_ID": "MEDIUM", "PHONE_IN": "MEDIUM", "EMAIL": "MEDIUM",
    "IP_ADDRESS": "MEDIUM", "PERSON": "MEDIUM", "ORG": "LOW", "IFSC": "LOW",
    "VEHICLE_IN": "LOW", "LOCATION": "LOW",
}

# Prompt "situations": (weight, action, entity choices, route) — mirrors what users typically send.
SCENARIOS: list[tuple[float, str, list[list[str]], str]] = [
    (25, "ALLOW", [[], [], ["LOCATION"], ["ORG"], ["ORG", "LOCATION"]], "cloud"),
    (20, "SANITIZE", [["PERSON", "UPI_ID", "PHONE_IN"], ["PERSON", "PAN"], ["UPI_ID"],
                      ["PERSON", "UPI_ID", "PAN", "PHONE_IN"]], "cloud"),
    (14, "SANITIZE", [["PERSON", "EMAIL", "PHONE_IN"], ["PERSON", "ORG", "LOCATION"],
                      ["EMAIL"], ["PERSON", "PERSON", "ORG"]], "cloud"),
    (8, "SANITIZE", [["GSTIN", "ORG"], ["IFSC", "PERSON"], ["VEHICLE_IN"], ["IP_ADDRESS"]], "cloud"),
    (5, "SANITIZE", [["AADHAAR"], ["AADHAAR", "PERSON"]], "cloud-ldp"),  # look-alikes -> LDP
    (9, "BLOCK", [["API_KEY"], ["API_KEY", "IP_ADDRESS"], ["API_KEY", "EMAIL"]], "none"),
    (6, "BLOCK", [["AADHAAR"], ["AADHAAR", "PERSON", "PHONE_IN"]], "none"),
    (13, "PRIVATE_ROUTE", [["PASSWORD"], ["PASSWORD", "EMAIL"], ["PASSWORD", "IP_ADDRESS"]], "local"),
]


def _risk(entities: list[str], rng: random.Random) -> tuple[float, str]:
    keep = 1.0
    for e in entities:
        keep *= 1 - WEIGHT[SEVERITY[e]] * rng.uniform(0.75, 0.99)
    score = round(1 - keep, 4)
    level = "LOW" if score < 0.5 else "MEDIUM" if score < 0.75 else "HIGH" if score < 0.9 else "CRITICAL"
    return score, level


# Requests per UTC hour: India's working day (09:00-19:00 IST is about 03:30-13:30 UTC) is busiest.
_HOUR_WEIGHTS_UTC = [8, 9, 10, 11, 12, 11, 10, 11, 11, 10, 9, 8, 7, 6, 5, 4, 3, 2, 1, 1, 1, 1, 2, 4]


def _timestamp(rng: random.Random, now: datetime) -> datetime:
    """More traffic on weekdays, recent days and working hours; always inside the last 7 UTC days
    (the Audit chart's buckets) and never in the future."""
    while True:
        day = rng.choices(range(7), weights=[3, 3, 4, 4, 4, 5, 6])[0]  # recent days busier
        date = (now - timedelta(days=6 - day)).date()
        if date.weekday() >= 5 and rng.random() < 0.55:
            continue
        hour = rng.choices(range(24), weights=_HOUR_WEIGHTS_UTC)[0]
        ts = datetime(date.year, date.month, date.day, hour, rng.randrange(60), rng.randrange(60),
                      tzinfo=timezone.utc)
        if ts <= now:
            return ts


def make_rows(n: int, seed: int | None = None, now: datetime | None = None) -> list[dict]:
    rng = random.Random(seed)
    now = now or datetime.now(timezone.utc)
    settings = get_settings()
    rows = []
    for _ in range(n):
        _, action, choices, route_kind = rng.choices(SCENARIOS, weights=[s[0] for s in SCENARIOS])[0]
        entities = list(rng.choice(choices))
        counts: dict[str, int] = {}
        for e in entities:
            counts[e] = counts.get(e, 0) + 1
        score, level = _risk(entities, rng)
        treatments: dict[str, int] = {}
        epsilon = None
        if action == "SANITIZE":
            for e in entities:
                if SEVERITY[e] == "LOW" and e == "LOCATION":
                    t = "kept"
                elif route_kind == "cloud-ldp" and e == "AADHAAR":
                    t, epsilon = "perturbed", 1.0
                else:
                    t = "redacted"
                treatments[t] = treatments.get(t, 0) + 1
        elif entities:
            treatments["kept"] = len(entities)
        if route_kind == "none":
            route, model = "none", None
        elif route_kind == "local":
            route, model = ("ollama", settings.ollama_model) if rng.random() < 0.7 else ("mock", "mock-local")
        else:
            route, model = ("gemini", settings.gemini_model) if rng.random() < 0.85 else ("mock", "mock-cloud")
        rows.append(dict(
            timestamp=_timestamp(rng, now), risk_score=score, risk_level=level, action=action,
            entity_counts=counts, treatment_counts=treatments, epsilon_used=epsilon, route=route,
            model=model, prompt_length=rng.randint(40, 600), latency_ms=round(rng.uniform(4, 38), 2),
            source=rng.choice(["chat", "chat", "chat", "scan"]), is_demo=True,
        ))
    rows.sort(key=lambda r: r["timestamp"])
    return rows


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("-n", type=int, default=200, help="number of rows (default 200)")
    ap.add_argument("--clear", action="store_true", help="remove all demo rows and exit")
    ap.add_argument("--force", action="store_true", help="add rows even if demo rows already exist")
    ap.add_argument("--seed", type=int, default=None, help="random seed (repeatable output)")
    ap.add_argument("--db", type=Path, default=None, help="database file (default backend/promptgate.db)")
    args = ap.parse_args(argv)

    log = AuditLog(args.db or get_settings().db_path)
    try:
        if args.clear:
            print(f"Removed {log.delete_demo()} demo rows. Real audit rows were kept.")
            return 0
        existing = log.count_demo()
        if existing and not args.force:
            print(f"{existing} demo rows already exist; nothing added. Use --clear first, or --force.")
            return 0
        for row in make_rows(args.n, args.seed):
            log.record(**row)
        print(f"Added {args.n} demo rows over the last 7 days (marked as demo data).")
        return 0
    finally:
        log.close()


if __name__ == "__main__":
    raise SystemExit(main())
