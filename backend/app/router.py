"""Routing: Gemini (LiteLLM) / local Ollama / mock. Any failure falls back to the mock."""

from __future__ import annotations

import re
import time
from dataclasses import dataclass
from typing import Any

import httpx

from app.config import Settings

TIMEOUT_S = 30.0
LDP_NOTE = "Some words contain deliberate character noise; read them from context."
_PLACEHOLDER = re.compile(r"\[[A-Z_]+_\d+\]")


@dataclass
class RouteResult:
    route: str  # gemini | ollama | mock
    model: str
    reply: str
    fallback_reason: str | None
    latency_ms: float


def with_ldp_note(messages: list[dict[str, str]], perturbed: bool) -> list[dict[str, str]]:
    if not perturbed:
        return messages
    return [{"role": "system", "content": LDP_NOTE}, *messages]


def mock_reply(messages: list[dict[str, str]]) -> str:
    """A believable short reply. It echoes placeholders so restore() is visible in demos."""
    user = next((m["content"] for m in reversed(messages) if m["role"] == "user"), "")
    holders = list(dict.fromkeys(_PLACEHOLDER.findall(user)))
    low = user.lower()
    if any(w in low for w in ("summar", "tl;dr")):
        lead = "Here is a short summary of what you shared."
    elif any(w in low for w in ("email", "mail", "draft", "letter")):
        lead = "Here is a draft you can adapt."
    elif any(w in low for w in ("translate", "hindi", "hinglish")):
        lead = "Here is the translation, keeping the tone natural."
    elif "?" in user:
        lead = "Good question. Here is a straightforward answer."
    else:
        lead = "Thanks for the details. Here is how I would proceed."
    about = f" I have kept {', '.join(holders)} exactly as written." if holders else ""
    return f"{lead}{about} Let me know if you want it shorter or more formal."


def _safe_error(exc: Exception, secret: str) -> str:
    msg = f"{type(exc).__name__}: {exc}".replace("\n", " ")
    if secret:
        msg = msg.replace(secret, "***")
    return msg[:200]


def _gemini(messages: list[dict[str, str]], settings: Settings) -> str:
    import litellm  # imported lazily: it is slow to import and optional

    resp = litellm.completion(
        model=f"gemini/{settings.gemini_model}",
        messages=messages,
        api_key=settings.gemini_api_key,
        timeout=TIMEOUT_S,
        num_retries=0,
    )
    return str(resp.choices[0].message.content or "")


def _ollama(messages: list[dict[str, str]], settings: Settings) -> str:
    resp = httpx.post(
        f"{settings.ollama_url}/api/chat",
        json={"model": settings.ollama_model, "messages": messages, "stream": False},
        timeout=TIMEOUT_S,
    )
    resp.raise_for_status()
    data: dict[str, Any] = resp.json()
    return str(data["message"]["content"])


def send(action: str, messages: list[dict[str, str]], perturbed: bool, settings: Settings) -> RouteResult:
    """ALLOW/SANITIZE -> cloud (Gemini); PRIVATE_ROUTE -> Ollama. Never raises."""
    t0 = time.perf_counter()
    outgoing = with_ldp_note(messages, perturbed)
    private = action == "PRIVATE_ROUTE"
    reason: str | None = None
    try:
        if settings.demo_mode:
            reason = "demo mode: mock forced"
        elif private:
            return _done("ollama", settings.ollama_model, _ollama(outgoing, settings), None, t0)
        elif not settings.gemini_api_key:
            reason = "GEMINI_API_KEY not set"
        else:
            return _done("gemini", settings.gemini_model, _gemini(outgoing, settings), None, t0)
    except Exception as exc:
        service = "ollama" if private else "gemini"
        reason = f"{service} failed: {_safe_error(exc, settings.gemini_api_key)}"
    return _done("mock", "mock-llm", mock_reply(messages), reason, t0)


def _done(route: str, model: str, reply: str, reason: str | None, t0: float) -> RouteResult:
    return RouteResult(route, model, reply, reason, round((time.perf_counter() - t0) * 1000, 2))
