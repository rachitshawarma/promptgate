"""Router: route choice, Ollama probe, fallbacks never raise."""

from __future__ import annotations

from dataclasses import replace

import app.router as router
from app.config import get_settings


def _settings(**kw):
    base = replace(get_settings(), demo_mode=False, gemini_api_key="", ollama_url="http://127.0.0.1:9")
    return replace(base, **kw)


def test_demo_mode_forces_mock_everywhere() -> None:
    s = _settings(demo_mode=True, gemini_api_key="k")
    for action in ("ALLOW", "SANITIZE", "PRIVATE_ROUTE"):
        r = router.send(action, [{"role": "user", "content": "hi"}], False, s)
        assert r.route == "mock" and r.fallback_reason == "demo mode: mock forced"


def test_private_route_skips_unreachable_ollama_quickly() -> None:
    r = router.send("PRIVATE_ROUTE", [{"role": "user", "content": "pwd x"}], False, _settings())
    assert r.route == "mock" and r.model == "mock-local" and r.latency_ms < 3000
    assert "Ollama not reachable" in (r.fallback_reason or "")


def test_private_route_uses_ollama_when_reachable(monkeypatch) -> None:
    monkeypatch.setattr(router, "ollama_reachable", lambda url: True)
    monkeypatch.setattr(router, "_ollama", lambda msgs, s: "local answer")
    r = router.send("PRIVATE_ROUTE", [{"role": "user", "content": "pwd x"}], False, _settings())
    assert (r.route, r.reply, r.fallback_reason) == ("ollama", "local answer", None)


def test_gemini_success_and_note(monkeypatch) -> None:
    seen = {}

    def fake(msgs, s):
        seen["msgs"] = msgs
        return "cloud answer"

    monkeypatch.setattr(router, "_gemini", fake)
    r = router.send("SANITIZE", [{"role": "user", "content": "hi"}], True, _settings(gemini_api_key="k"))
    assert r.route == "gemini" and r.reply == "cloud answer"
    assert seen["msgs"][0] == {"role": "system", "content": router.LDP_NOTE}


def test_probe_is_cached(monkeypatch) -> None:
    calls = []

    class Resp:
        status_code = 200

    def fake_get(url, timeout):
        calls.append(url)
        return Resp()

    monkeypatch.setattr(router.httpx, "get", fake_get)
    router._probe_cache.clear()
    assert router.ollama_reachable("http://x") and router.ollama_reachable("http://x")
    assert len(calls) == 1
    router._probe_cache.clear()


def test_private_mock_reply_explains_local_route() -> None:
    reply = router.mock_reply([{"role": "user", "content": "my pwd"}], private=True)
    assert "stayed on this machine" in reply
