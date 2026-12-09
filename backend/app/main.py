"""FastAPI entry point. Models are loaded once at startup, never per request."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import httpx
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import Settings, get_settings


def load_ner(model_name: str) -> tuple[Any | None, str | None]:
    """Try to load spaCy; return (nlp, error). Never raises."""
    try:
        import spacy

        return spacy.load(model_name), None
    except Exception as exc:  # missing package/model must not crash the API
        return None, f"{type(exc).__name__}: {exc}"


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    app.state.settings = settings
    app.state.nlp, app.state.ner_error = load_ner(settings.spacy_model)
    yield


app = FastAPI(title="PromptGate", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)


async def ollama_reachable(settings: Settings) -> bool:
    try:
        async with httpx.AsyncClient(timeout=1.0) as client:
            resp = await client.get(f"{settings.ollama_url}/api/tags")
            return resp.status_code == 200
    except Exception:
        return False


@app.get("/health")
async def health() -> dict[str, Any]:
    settings: Settings = app.state.settings
    return {
        "status": "ok",
        "ner": {
            "loaded": app.state.nlp is not None,
            "model": settings.spacy_model,
            "error": app.state.ner_error,
        },
        "gemini": {"configured": bool(settings.gemini_api_key)},
        "ollama": {
            "reachable": await ollama_reachable(settings),
            "model": settings.ollama_model,
        },
        "demo_mode": settings.demo_mode,
    }
