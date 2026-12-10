"""End-to-end check of a running PromptGate: every endpoint and every Playground example.

    backend\\.venv\\Scripts\\python.exe tests\\e2e_check.py            # against http://127.0.0.1:8000
    backend\\.venv\\Scripts\\python.exe tests\\e2e_check.py --spawn    # starts its own demo-mode backend

If nothing answers on --base, a temporary backend is started automatically (demo mode, temporary
audit database, port 8765) and stopped at the end. Against a live backend the check never deletes
seeded demo rows (it only calls the clear endpoint when there are none).

Prints PASS / FAIL / SKIP per check and exits with code 1 if anything FAILED.
Only the Python standard library is used. Every identifier below is generated and fake.
"""

from __future__ import annotations

import argparse
import ast
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
BACKEND = ROOT / "backend"
EXAMPLES_TS = ROOT / "frontend" / "src" / "lib" / "examples.ts"
ROUTE_BADGE = ROOT / "frontend" / "src" / "components" / "chat" / "RouteBadge.tsx"
CHAT_TURN = ROOT / "frontend" / "src" / "components" / "chat" / "ChatTurnView.tsx"
POLICIES = BACKEND / "policies.yaml"
PLACEHOLDER = re.compile(r"\[[A-Z_]+_\d+\]")
SPAWN_PORT = 8765

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
except Exception:
    pass


# ------------------------------------------------------------------------------ helpers
class Report:
    def __init__(self) -> None:
        self.rows: list[tuple[str, str, str]] = []

    def add(self, status: str, name: str, detail: str = "") -> None:
        self.rows.append((status, name, detail))
        color = {"PASS": "\033[32m", "FAIL": "\033[31m", "SKIP": "\033[33m"}[status]
        print(f"{color}{status}\033[0m  {name}" + (f"  - {detail}" if detail else ""), flush=True)

    def check(self, name: str, ok: bool, detail: str = "") -> bool:
        self.add("PASS" if ok else "FAIL", name, detail)
        return ok

    @property
    def failed(self) -> int:
        return sum(1 for s, _, _ in self.rows if s == "FAIL")


def http(method: str, url: str, body: Any = None, timeout: float = 90,
         headers: dict[str, str] | None = None) -> tuple[int, Any, dict[str, str]]:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={"Content-Type": "application/json", **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", "replace")
            status, hdrs = resp.status, dict(resp.headers)
    except urllib.error.HTTPError as err:
        raw = err.read().decode("utf-8", "replace")
        status, hdrs = err.code, dict(err.headers)
    try:
        parsed: Any = json.loads(raw)
    except ValueError:
        parsed = raw
    return status, parsed, {k.lower(): v for k, v in hdrs.items()}


def reachable(url: str) -> bool:
    try:
        return http("GET", url, timeout=3)[0] == 200
    except Exception:
        return False


def verhoeff_valid_aadhaar(seed: int) -> str:
    """A fake 12-digit number starting 2-9 whose Verhoeff check digit is correct."""
    d = [[0, 1, 2, 3, 4, 5, 6, 7, 8, 9], [1, 2, 3, 4, 0, 6, 7, 8, 9, 5], [2, 3, 4, 0, 1, 7, 8, 9, 5, 6],
         [3, 4, 0, 1, 2, 8, 9, 5, 6, 7], [4, 0, 1, 2, 3, 9, 5, 6, 7, 8], [5, 9, 8, 7, 6, 0, 4, 3, 2, 1],
         [6, 5, 9, 8, 7, 1, 0, 4, 3, 2], [7, 6, 5, 9, 8, 2, 1, 0, 4, 3], [8, 7, 6, 5, 9, 3, 2, 1, 0, 4],
         [9, 8, 7, 6, 5, 4, 3, 2, 1, 0]]
    p = [[0, 1, 2, 3, 4, 5, 6, 7, 8, 9], [1, 5, 7, 6, 2, 8, 3, 0, 9, 4], [5, 8, 0, 3, 7, 9, 6, 1, 4, 2],
         [8, 9, 1, 6, 0, 4, 3, 5, 2, 7], [9, 4, 5, 3, 1, 2, 6, 8, 7, 0], [4, 2, 8, 6, 5, 7, 3, 9, 0, 1],
         [2, 7, 9, 3, 8, 0, 6, 4, 1, 5], [7, 0, 4, 6, 9, 1, 3, 2, 5, 8]]
    inv = [0, 4, 3, 2, 1, 5, 6, 7, 8, 9]
    body = str(2 + seed % 8) + f"{(seed * 7919 + 12345) % 10**10:010d}"
    c = 0
    for i, ch in enumerate(reversed(body)):
        c = d[c][p[(i + 1) % 8][int(ch)]]
    return body + str(inv[c])


def load_examples() -> list[dict[str, Any]]:
    """Read the Playground examples straight from the frontend source, so this check and the UI agree."""
    src = EXAMPLES_TS.read_text(encoding="utf-8")
    block = src[src.index("EXAMPLES"):src.index("CHAT_SUGGESTIONS")]
    pattern = re.compile(
        r"id:\s*'(?P<id>[^']+)',\s*label:\s*'(?P<label>[^']+)',\s*"
        r"text:\s*(?P<text>'(?:[^'\\]|\\.)*'|\"(?:[^\"\\]|\\.)*\"),\s*expected:\s*\[(?P<exp>[^\]]*)\]",
        re.S,
    )
    out = []
    for m in pattern.finditer(block):
        out.append({"id": m["id"], "label": m["label"], "text": ast.literal_eval(m["text"]),
                    "expected": re.findall(r"'(\w+)'", m["exp"])})
    return out


def spawn_backend(port: int) -> tuple[subprocess.Popen[bytes], Path]:
    tmp = Path(tempfile.mkdtemp(prefix="promptgate-e2e-"))
    env = {**os.environ, "PROMPTGATE_DEMO_MODE": "true", "PROMPTGATE_DB": str(tmp / "audit.db")}
    py = BACKEND / ".venv" / "Scripts" / "python.exe"
    if not py.exists():
        py = Path(sys.executable)
    proc = subprocess.Popen(
        [str(py), "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(port)],
        cwd=BACKEND, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    return proc, tmp


# ------------------------------------------------------------------------------ checks
def check_health(r: Report, base: str) -> dict[str, Any]:
    t0 = time.perf_counter()
    status, h, hdrs = http("GET", f"{base}/health", headers={"Origin": "http://localhost:5173"})
    ms = (time.perf_counter() - t0) * 1000
    ok = status == 200 and isinstance(h, dict) and h.get("status") == "ok"
    r.check("GET /health", ok and {"ner", "gemini", "ollama", "demo_mode", "policy", "warmup_ms"} <= set(h),
            f"{ms:.0f} ms" if ok else f"HTTP {status}")
    if not ok:
        return {}
    r.check("CORS allows the frontend origin", hdrs.get("access-control-allow-origin") == "http://localhost:5173")
    r.check("NER model loaded", bool(h["ner"]["loaded"]), f"{h['ner']['backend']} ({h['ner']['model']})")
    r.check("Startup warm-up ran", h.get("warmup_ms") is not None, f"{h.get('warmup_ms')} ms at startup")
    r.check("Policy file valid", bool(h["policy"]["valid"]), h["policy"].get("error") or "policies.yaml")
    print(f"      cloud: {'Gemini ' + h['gemini']['model'] if h['gemini'].get('active') else 'mock'}"
          f" | local: {'Ollama ' + h['ollama']['model'] if h['ollama'].get('active') else 'fallback'}"
          f" | demo mode: {h['demo_mode']}")
    return h


def check_policy(r: Report, base: str) -> None:
    before = POLICIES.read_bytes()
    status, pol, _ = http("GET", f"{base}/v1/policy")
    r.check("GET /v1/policy", status == 200 and len(pol.get("entities", {})) == 14 and "tau_high" in pol["global"])
    status, saved, _ = http("PUT", f"{base}/v1/policy", pol)
    r.check("PUT /v1/policy (same policy round-trip)", status == 200 and saved == pol)
    r.check("Saving an unchanged policy leaves policies.yaml identical", POLICIES.read_bytes() == before)
    bad = json.loads(json.dumps(pol))
    bad["global"]["tau_low"], bad["global"]["tau_high"] = 0.9, 0.2
    status, _, _ = http("PUT", f"{base}/v1/policy", bad)
    r.check("PUT /v1/policy rejects an invalid policy (422)", status == 422)
    r.check("Invalid policy did not change the active policy", http("GET", f"{base}/v1/policy")[1] == pol)


def check_badge_source(r: Report, ui: str | None) -> None:
    src = ROUTE_BADGE.read_text(encoding="utf-8")
    m = re.search(r"PRIVATE_FALLBACK_LABEL = '([^']+)'", src)
    label = m.group(1) if m else ""
    wired = 'data-testid="route-badge"' in src and "<RouteBadge" in CHAT_TURN.read_text(encoding="utf-8")
    r.check("Private-route fallback badge exists in the chat UI", bool(label) and wired, f'"{label}"')
    if ui:
        status, body, _ = http("GET", f"{ui}/src/components/chat/RouteBadge.tsx", timeout=20)
        r.check("Running frontend serves the fallback badge", status == 200 and label in str(body))


def check_examples(r: Report, base: str, health: dict[str, Any], ui: str | None) -> list[str]:
    examples = load_examples()
    r.check("Playground examples found in frontend/src/lib/examples.ts", len(examples) >= 5, f"{len(examples)} examples")
    secrets: list[str] = []
    badge_checked = False
    for ex in examples:
        name = f"[{ex['label']}]"
        status, s, _ = http("POST", f"{base}/v1/scan", {"text": ex["text"]})
        if not r.check(f"{name} scan -> {' or '.join(ex['expected'])}",
                       status == 200 and s["action"] in ex["expected"],
                       f"got {s.get('action') if isinstance(s, dict) else status}, risk {s.get('risk_level', '?')}, "
                       f"{s.get('latency_ms', 0):.0f} ms" if isinstance(s, dict) else ""):
            continue
        redacted = [sp["text"] for sp in s["spans"] if sp["treatment"] == "redacted"]
        secrets += [sp["text"] for sp in s["spans"] if sp["type"] not in {"LOCATION", "ORG"}]
        r.check(f"{name} scan is fast", s["latency_ms"] < 1500, f"{s['latency_ms']:.0f} ms")
        if redacted:
            r.check(f"{name} redacted values are not in the protected text",
                    not any(v in s["protected_text"] for v in redacted), f"{len(redacted)} placeholder(s)")

        status, c, _ = http("POST", f"{base}/v1/chat", {"messages": [{"role": "user", "content": ex["text"]}]})
        if not r.check(f"{name} chat answered", status == 200 and c["action"] == s["action"],
                       f"route {c.get('route')} / {c.get('model')}" if isinstance(c, dict) else f"HTTP {status}"):
            continue
        action = c["action"]
        if action == "BLOCK":
            r.check(f"{name} BLOCK sends nothing", c["route"] == "none" and c["sent_text"] is None and c["reply"] is None)
        elif action == "PRIVATE_ROUTE":
            if c["route"] == "ollama":
                r.check(f"{name} PRIVATE_ROUTE answered by the local model", bool(c["reply"]), c["model"])
            else:
                clean = (c["route"] == "mock" and bool(c["fallback_reason"]) and bool(c["reply"])
                         and not health.get("ollama", {}).get("active", False))
                r.check(f"{name} PRIVATE_ROUTE clean local fallback (Ollama not used)", clean,
                        c.get("fallback_reason") or "")
                if not badge_checked:
                    check_badge_source(r, ui)
                    badge_checked = True
            r.check(f"{name} PRIVATE_ROUTE never goes to the cloud", c["route"] != "gemini")
        else:
            r.check(f"{name} goes to the cloud route", c["route"] in {"gemini", "mock"},
                    c.get("fallback_reason") or c.get("model") or "")
            if any(sp["treatment"] == "perturbed" for sp in c["spans"]):
                r.check(f"{name} LDP noise is sent with the system note", bool(c.get("system_note")))
            if redacted:
                r.check(f"{name} sent text hides every redacted value", not any(v in c["sent_text"] for v in redacted))
                restored = c.get("restored_reply") or ""
                leftovers = [p for p in PLACEHOLDER.findall(restored) if p in (c["sent_text"] or "")]
                ok = not leftovers and (c["route"] != "mock" or all(v in restored for v in redacted))
                r.check(f"{name} placeholders restored in the reply", ok, ", ".join(leftovers))
    if not badge_checked:
        check_badge_source(r, ui)
    return secrets


def check_extra_detection(r: Report, base: str) -> None:
    a = verhoeff_valid_aadhaar(4242)
    s = http("POST", f"{base}/v1/scan", {"text": f"Let me demo this: my aadhaar is {a}"})[1]
    r.check('A real Aadhaar is BLOCKed even next to the word "demo"', s.get("action") == "BLOCK",
            f"got {s.get('action')}")
    r.check("Empty request body is rejected (422)", http("POST", f"{base}/v1/scan", {})[0] == 422)
    r.check("Oversized prompt is rejected (422), not crashing",
            http("POST", f"{base}/v1/scan", {"text": "a" * 20_001})[0] == 422)
    status, body, _ = http("GET", f"{base}/v1/does-not-exist")
    r.check("Unknown path returns a JSON 404", status == 404 and isinstance(body, dict))


def check_audit(r: Report, base: str, secrets: list[str], spawned: bool, tmp: Path | None) -> None:
    status, rows, _ = http("GET", f"{base}/v1/audit?limit=50")
    keys = {"id", "timestamp", "risk_score", "risk_level", "action", "entity_counts", "treatment_counts",
            "epsilon_used", "route", "model", "prompt_length", "latency_ms", "source", "is_demo"}
    r.check("GET /v1/audit", status == 200 and isinstance(rows, list) and bool(rows) and set(rows[0]) == keys,
            f"{len(rows) if isinstance(rows, list) else 0} rows")
    dump = json.dumps(rows)
    leaked = [v for v in secrets if len(v) >= 4 and v in dump]
    r.check("Audit log holds metadata only (no prompt text or values)", not leaked, ", ".join(leaked[:3]))

    status, st, _ = http("GET", f"{base}/v1/stats")
    r.check("GET /v1/stats", status == 200 and st.get("total", 0) >= 1 and len(st.get("over_time", [])) == 7,
            f"{st.get('total')} requests, avg {st.get('avg_latency_ms')} ms")

    if spawned and tmp is not None:
        py = BACKEND / ".venv" / "Scripts" / "python.exe"
        seed = subprocess.run([str(py if py.exists() else sys.executable), str(ROOT / "scripts" / "seed_demo.py"),
                               "--db", str(tmp / "audit.db"), "-n", "40", "--seed", "1"], capture_output=True, text=True)
        st = http("GET", f"{base}/v1/stats")[1]
        r.check("scripts/seed_demo.py adds demo rows", seed.returncode == 0 and st.get("demo_rows") == 40,
                f"{st.get('demo_rows')} demo rows")
        status, body, _ = http("DELETE", f"{base}/v1/audit/demo")
        st2 = http("GET", f"{base}/v1/stats")[1]
        r.check("DELETE /v1/audit/demo removes only demo rows",
                status == 200 and body.get("deleted") == 40 and st2.get("demo_rows") == 0
                and st2.get("total") == st.get("total", 0) - 40)
    else:
        demo = http("GET", f"{base}/v1/stats")[1].get("demo_rows", 0)
        if demo:
            r.add("SKIP", "DELETE /v1/audit/demo", f"left your {demo} seeded demo rows alone (use --spawn to test it)")
        else:
            status, body, _ = http("DELETE", f"{base}/v1/audit/demo")
            r.check("DELETE /v1/audit/demo", status == 200 and body == {"deleted": 0})


def check_results(r: Report, base: str) -> None:
    status, body, _ = http("GET", f"{base}/v1/results")
    files = [f["file"] for f in body.get("results", [])] if isinstance(body, dict) else []
    r.check("GET /v1/results", status == 200 and isinstance(files, list), f"{len(files)} result files")


def check_frontend(r: Report, ui: str | None) -> None:
    if not ui:
        r.add("SKIP", "Frontend checks", "frontend not running on http://localhost:5173 (start it with scripts\\start.ps1)")
        return
    status, html, _ = http("GET", ui, timeout=20)
    r.check("Frontend serves the app", status == 200 and "<title>PromptGate" in str(html))
    status, svg, _ = http("GET", f"{ui}/favicon.svg", timeout=20)
    r.check("PromptGate favicon (not the Vite default)", status == 200 and "<svg" in str(svg) and "#863bff" not in str(svg))
    for page in ("playground", "chat", "audit", "policy", "results"):
        status, _, _ = http("GET", f"{ui}/{page}", timeout=20)
        r.check(f"Frontend route /{page}", status == 200)


# ------------------------------------------------------------------------------ main
def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--base", default="http://127.0.0.1:8000", help="backend URL")
    ap.add_argument("--ui", default="http://localhost:5173", help="frontend URL")
    ap.add_argument("--spawn", action="store_true", help="always start a temporary demo-mode backend")
    args = ap.parse_args(argv)

    report = Report()
    proc: subprocess.Popen[bytes] | None = None
    tmp: Path | None = None
    base = args.base.rstrip("/")
    try:
        if args.spawn or not reachable(f"{base}/health"):
            base = f"http://127.0.0.1:{SPAWN_PORT}"
            print(f"Starting a temporary demo-mode backend on {base} ...", flush=True)
            proc, tmp = spawn_backend(SPAWN_PORT)
            deadline = time.time() + 240
            while time.time() < deadline and not reachable(f"{base}/health"):
                if proc.poll() is not None:
                    break
                time.sleep(1)
        else:
            print(f"Using the running backend at {base}", flush=True)
        ui = args.ui.rstrip("/") if reachable(args.ui) else None

        health = check_health(report, base)
        if health:
            check_policy(report, base)
            secrets = check_examples(report, base, health, ui)
            check_extra_detection(report, base)
            check_audit(report, base, secrets, proc is not None, tmp)
            check_results(report, base)
        check_frontend(report, ui)
    finally:
        if proc is not None:
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()

    passed = sum(1 for s, _, _ in report.rows if s == "PASS")
    skipped = sum(1 for s, _, _ in report.rows if s == "SKIP")
    print()
    print(f"{passed} passed, {report.failed} failed, {skipped} skipped")
    return 1 if report.failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
