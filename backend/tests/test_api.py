"""API tests in demo mode (mock LLM). All identifiers are generated fake values."""

from __future__ import annotations

import json
import sqlite3

from app.router import LDP_NOTE, mock_reply, send
from app.config import get_settings
from dataclasses import replace
from tests.test_detection import make_aadhaar

AADHAAR = make_aadhaar(7)
KEY = "sk-proj-9f8Ah2LmQ7xTz4Kd1Rp0Wb3Ys6Nc"
PAN = "ABCPE1234F"


def chat(client, *texts):
    return client.post("/v1/chat", json={"messages": [{"role": "user", "content": t} for t in texts]})


def test_health_in_demo_mode(client):
    body = client.get("/health").json()
    assert body["demo_mode"] is True and body["ollama"]["active"] is False
    assert body["gemini"]["active"] is False and body["warmup_ms"] is not None
    assert {"ner", "gemini", "ollama", "demo_mode"} <= set(body)


def test_scan_shape_and_block(client):
    r = client.post("/v1/scan", json={"text": f"mera aadhaar {AADHAAR} hai"})
    assert r.status_code == 200
    b = r.json()
    assert b["action"] == "BLOCK" and b["risk_level"] == "CRITICAL" and b["risk_score"] >= 0.9
    assert b["original"] == f"mera aadhaar {AADHAAR} hai" and b["latency_ms"] >= 0
    s = next(x for x in b["spans"] if x["type"] == "AADHAAR")
    assert set(s) == {"start", "end", "type", "text", "confidence", "severity", "source", "treatment"}
    assert s["text"] == AADHAAR and s["severity"] == "CRITICAL"
    assert "Validated Aadhaar number (CRITICAL) -> BLOCK" in b["reasons"]


def test_scan_sanitize_redacts_and_allow_is_untouched(client):
    b = client.post("/v1/scan", json={"text": f"PAN {PAN} please check"}).json()
    assert b["action"] == "SANITIZE" and "[PAN_1]" in b["protected_text"] and PAN not in b["protected_text"]
    assert next(x for x in b["spans"] if x["type"] == "PAN")["treatment"] == "redacted"
    ok = client.post("/v1/scan", json={"text": "Explain how recursion works"}).json()
    assert ok["action"] == "ALLOW" and ok["protected_text"] == ok["original"] and ok["risk_score"] == 0


def test_chat_allow(client):
    b = chat(client, "Explain recursion simply?").json()
    assert b["action"] == "ALLOW" and b["route"] == "mock" and b["reply"]
    assert b["sent_text"] == "Explain recursion simply?" and "demo mode" in b["fallback_reason"]


def test_chat_sanitize_restores_reply(client):
    b = chat(client, f"Please draft an email about my PAN {PAN}").json()
    assert b["action"] == "SANITIZE" and b["route"] == "mock"
    assert PAN not in b["sent_text"] and "[PAN_1]" in b["sent_text"]
    assert "[PAN_1]" in b["reply"] and PAN in b["restored_reply"] and "[PAN_1]" not in b["restored_reply"]


def test_chat_private_route(client):
    b = chat(client, "mera password Summer@2026 hai, help me log in").json()
    assert b["action"] == "PRIVATE_ROUTE" and b["route"] == "mock" and b["model"] == "mock-local"
    assert "stayed on this machine" in b["reply"]
    assert b["sent_text"] == b["original"]  # not sanitised: it stays on the local route


def test_chat_block_sends_nothing(client):
    b = chat(client, f"My aadhaar is {AADHAAR}, summarise it").json()
    assert b["action"] == "BLOCK" and b["route"] == "none" and b["model"] is None
    assert b["sent_text"] is None and b["reply"] is None and b["restored_reply"] is None


def test_chat_multi_message_protects_history(client):
    r = client.post("/v1/chat", json={"messages": [
        {"role": "user", "content": f"my PAN is {PAN}"},
        {"role": "assistant", "content": "Noted."},
        {"role": "user", "content": "thanks"},
    ]})
    b = r.json()
    assert b["action"] == "SANITIZE" and PAN not in b["sent_text"]
    assert b["sent_text"].count("\n\n") == 2


def test_validation_errors_are_422(client):
    assert client.post("/v1/chat", json={"messages": []}).status_code == 422
    assert client.post("/v1/scan", json={}).status_code == 422


def test_audit_has_metadata_only(client, tmp_path):
    secret_texts = [f"my aadhaar {AADHAAR}", f"password: hunter2xyz9 and key {KEY}", f"PAN {PAN} Rahul Sharma"]
    for t in secret_texts:
        chat(client, t)
    client.post("/v1/scan", json={"text": secret_texts[0]})
    rows = client.get("/v1/audit?limit=10").json()
    assert len(rows) == 4 and rows[0]["source"] == "scan" and rows[0]["route"] == "none"
    assert set(rows[0]) == {"id", "timestamp", "risk_score", "risk_level", "action", "entity_counts",
                            "treatment_counts", "epsilon_used", "route", "model", "prompt_length", "latency_ms",
                            "source", "is_demo"}
    rows = rows[1:]
    blob = json.dumps(rows) + json.dumps(client.get("/v1/stats").json())
    raw = sqlite3.connect(tmp_path / "t.db")
    dump = "\n".join(str(row) for row in raw.execute("SELECT * FROM audit"))
    for needle in (AADHAAR, "hunter2xyz9", KEY, PAN, "Rahul", "Sharma", "aadhaar"):
        assert needle not in blob and needle not in dump
    assert rows[0]["prompt_length"] == len(secret_texts[-1])


def test_stats(client):
    chat(client, "hello there?")
    chat(client, f"PAN {PAN}")
    chat(client, f"aadhaar {AADHAAR}")
    s = client.get("/v1/stats").json()
    assert s["total"] == 3 and s["by_action"] == {"ALLOW": 1, "SANITIZE": 1, "BLOCK": 1}
    assert s["by_entity_type"]["PAN"] == 1 and s["avg_latency_ms"] >= 0
    assert sum(p["count"] for p in s["over_time"]) == 3 and "by_risk_level" in s
    assert len(s["over_time"]) == 7 and s["over_time"][-1]["by_action"]["BLOCK"] == 1
    assert s["demo_rows"] == 0


def test_policy_roundtrip_and_effect(client):
    pol = client.get("/v1/policy").json()
    assert pol["global"]["tau_high"] == 0.85 and pol["entities"]["PAN"]["action"] == "SANITIZE"
    pol["entities"]["PAN"]["action"] = "BLOCK"
    pol["global"]["demo_seed"] = 123
    put = client.put("/v1/policy", json=pol)
    assert put.status_code == 200
    assert client.get("/v1/policy").json() == put.json() == pol
    assert client.post("/v1/scan", json={"text": f"PAN {PAN}"}).json()["action"] == "BLOCK"


def test_policy_update_is_validated(client):
    pol = client.get("/v1/policy").json()
    pol["global"]["tau_low"], pol["global"]["tau_high"] = 0.9, 0.2
    assert client.put("/v1/policy", json=pol).status_code == 422
    pol = client.get("/v1/policy").json()
    pol["entities"]["PAN"]["action"] = "EXPLODE"
    assert client.put("/v1/policy", json=pol).status_code == 422
    assert client.get("/v1/policy").json()["entities"]["PAN"]["action"] == "SANITIZE"  # unchanged


def test_perturbed_span_with_seed_is_repeatable_and_adds_note(client):
    pol = client.get("/v1/policy").json()
    pol["global"]["demo_seed"] = 99
    client.put("/v1/policy", json=pol)
    text = "Mera order number 598259791904 hai"
    a = client.post("/v1/scan", json={"text": text}).json()
    b = client.post("/v1/scan", json={"text": text}).json()
    assert a["protected_text"] == b["protected_text"]
    assert next(s for s in a["spans"] if s["type"] == "AADHAAR")["treatment"] == "perturbed"
    c = chat(client, text).json()
    assert c["system_note"] == LDP_NOTE and c["sent_text"] == a["protected_text"]
    assert chat(client, "hello there?").json()["system_note"] is None


def test_ldp_note_added_only_when_perturbed():
    msgs = [{"role": "user", "content": "hi"}]
    from app.router import with_ldp_note

    assert with_ldp_note(msgs, False) == msgs
    noted = with_ldp_note(msgs, True)
    assert noted[0] == {"role": "system", "content": LDP_NOTE} and noted[1:] == msgs


def test_results_endpoint(client, tmp_path):
    assert client.get("/v1/results").json() == {"results": []}
    folder = tmp_path / "results"
    folder.mkdir()
    (folder / "a.json").write_text('{"f1": 0.9}', encoding="utf-8")
    (folder / "bad.json").write_text("{nope", encoding="utf-8")
    assert client.get("/v1/results").json() == {"results": [{"file": "a.json", "data": {"f1": 0.9}}]}


# ---- router fallbacks ---------------------------------------------------------------
def test_router_falls_back_to_mock_with_reason():
    base = replace(get_settings(), demo_mode=False, gemini_api_key="", ollama_url="http://127.0.0.1:9")
    msgs = [{"role": "user", "content": "hello [PERSON_1]"}]
    r = send("SANITIZE", msgs, False, base)
    assert r.route == "mock" and r.fallback_reason == "GEMINI_API_KEY not set"
    r = send("PRIVATE_ROUTE", msgs, False, base)  # nothing listens on port 9
    assert r.route == "mock" and r.fallback_reason.startswith("Ollama not reachable")
    assert "[PERSON_1]" in r.reply
    r = send("ALLOW", msgs, False, replace(base, gemini_api_key="fake-key-123"))
    assert r.route == "mock" and r.fallback_reason.startswith("gemini failed")
    assert "fake-key-123" not in r.fallback_reason


def test_mock_reply_variants():
    assert "summary" in mock_reply([{"role": "user", "content": "please summarise this"}])
    assert "draft" in mock_reply([{"role": "user", "content": "write an email"}])


def test_chat_outgoing_payload_never_contains_pan(client, monkeypatch):
    """Exactly what the router receives: the PAN must be a placeholder in every message, including a
    follow-up turn whose history carries the restored reply (which contains the real PAN again)."""
    import app.main as main_mod

    seen: list[list[dict[str, str]]] = []
    real_send = main_mod.llm_router.send

    def spy(action, messages, perturbed, settings):
        seen.append([dict(m) for m in messages])
        return real_send(action, messages, perturbed, settings)

    monkeypatch.setattr(main_mod.llm_router, "send", spy)
    pan = "ABCPS1234K"
    first = chat(client, f"Mera PAN {pan} hai, ITR filing ke liye kaunse documents chahiye?").json()
    assert first["action"] == "SANITIZE" and pan in first["restored_reply"]
    follow = client.post("/v1/chat", json={"messages": [
        {"role": "user", "content": f"Mera PAN {pan} hai, ITR filing ke liye kaunse documents chahiye?"},
        {"role": "assistant", "content": first["restored_reply"]},
        {"role": "user", "content": "Aur Form 16 kahan milega?"},
    ]}).json()
    assert follow["action"] == "SANITIZE"
    assert len(seen) == 2
    for messages in seen:
        for m in messages:
            assert pan not in m["content"]
    assert "[PAN_1]" in seen[0][0]["content"] and "[PAN_1]" in seen[1][1]["content"]
