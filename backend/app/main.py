"""FastAPI entry point. Models are loaded once at startup, never per request."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import httpx
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app import router as llm_router
from app.audit import AuditLog
from app.config import Settings, get_settings
from app.detection.ner import NERBackend, SpacyNER, set_backend
from app.detection.ner_muril import MurilNER, resolve_model_dir
from app.pipeline import run_scan
from app.policy import Policy, PolicyStore
from app.protect import restore
from app.schemas import ChatRequest, ChatResponse, ScanRequest, ScanResponse


def load_ner(settings: Settings) -> tuple[NERBackend, dict[str, Any]]:
    """Load the NER backend once, at startup.

    PROMPTGATE_NER=auto (default): fine-tuned MuRIL if backend/models/muril-ner exists and loads,
    otherwise spaCy + gazetteer. A missing spaCy model degrades further to gazetteer-only.
    Returns (backend, MuRIL status for /health).
    """
    choice = settings.ner_backend if settings.ner_backend in {"auto", "spacy", "muril"} else "auto"
    muril_status: dict[str, Any] = {
        "folder": str(settings.muril_dir),
        "found": resolve_model_dir(settings.muril_dir) is not None,
        "loaded": False, "temperature": None, "error": None,
    }
    backend: NERBackend | None = None
    if choice != "spacy":
        if muril_status["found"] or choice == "muril":
            muril = MurilNER(settings.muril_dir, lazy=False)
            muril_status.update(loaded=muril.available, error=muril.error,
                                temperature=muril.temperature if muril.available else None)
            if muril.available:
                backend = muril
    if backend is None:
        backend = SpacyNER(settings.spacy_model, lazy=False)
    set_backend(backend)
    return backend, muril_status


def create_app(settings: Settings | None = None) -> FastAPI:
    cfg = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.settings = cfg
        app.state.ner, app.state.muril_status = load_ner(cfg)
        app.state.policy_store = PolicyStore(cfg.policies_path)
        app.state.audit = AuditLog(cfg.db_path)
        if cfg.gemini_api_key and not cfg.demo_mode:
            try:
                import litellm  # noqa: F401  (warm the slow import once, at startup)
            except Exception:
                pass
        yield
        app.state.audit.close()

    app = FastAPI(title="PromptGate", version="0.3.0", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
        allow_methods=["*"],
        allow_headers=["*"],
    )
    _add_routes(app)
    return app


async def ollama_reachable(settings: Settings) -> bool:
    if settings.demo_mode:
        return False
    try:
        async with httpx.AsyncClient(timeout=1.0) as client:
            resp = await client.get(f"{settings.ollama_url}/api/tags")
            return resp.status_code == 200
    except Exception:
        return False


def _add_routes(app: FastAPI) -> None:
    @app.get("/health")
    async def health(request: Request) -> dict[str, Any]:
        settings: Settings = request.app.state.settings
        ner: NERBackend = request.app.state.ner
        store: PolicyStore = request.app.state.policy_store
        return {
            "status": "ok",
            "ner": {
                "backend": ner.name,  # "muril+gazetteer" | "spacy+gazetteer"
                "loaded": ner.available, "model": ner.model, "error": ner.error,
                "muril": request.app.state.muril_status,
            },
            "gemini": {"configured": bool(settings.gemini_api_key), "model": settings.gemini_model},
            "ollama": {"reachable": await ollama_reachable(settings), "model": settings.ollama_model},
            "demo_mode": settings.demo_mode,
            "policy": {"valid": store.load_error is None, "error": store.load_error},
        }

    @app.post("/v1/scan", response_model=ScanResponse)
    def scan(body: ScanRequest, request: Request) -> ScanResponse:
        policy = request.app.state.policy_store.policy
        return run_scan([body.text], policy).to_response(policy)

    @app.post("/v1/chat", response_model=ChatResponse)
    def chat(body: ChatRequest, request: Request) -> ChatResponse:
        settings: Settings = request.app.state.settings
        policy = request.app.state.policy_store.policy
        outcome = run_scan([m.content for m in body.messages], policy)
        scan_part = outcome.to_response(policy).model_dump()

        if outcome.action == "BLOCK":
            result = None
            sent_text: str | None = None
            route, model, reply, restored = "none", None, None, None
        else:
            segments = outcome.protected_segments()
            sent = [{"role": m.role, "content": c} for m, c in zip(body.messages, segments)]
            result = llm_router.send(outcome.action, sent, outcome.gate.perturbed, settings)
            sent_text = outcome.protected_text
            route, model, reply = result.route, result.model, result.reply
            restored = restore(result.reply, outcome.gate.redactor.mapping)

        _audit(request, outcome, route, model)
        return ChatResponse(
            **scan_part, sent_text=sent_text, route=route, model=model,  # type: ignore[arg-type]
            reply=reply, restored_reply=restored,
            fallback_reason=result.fallback_reason if result else None,
            llm_latency_ms=result.latency_ms if result else None,
        )

    @app.get("/v1/audit")
    def audit(request: Request, limit: int = 100) -> list[dict[str, Any]]:
        return request.app.state.audit.recent(limit)

    @app.get("/v1/stats")
    def stats(request: Request) -> dict[str, Any]:
        return request.app.state.audit.stats()

    @app.get("/v1/policy")
    def get_policy(request: Request) -> dict[str, Any]:
        return request.app.state.policy_store.policy.to_dict()

    @app.put("/v1/policy")
    def put_policy(policy: Policy, request: Request) -> dict[str, Any]:
        """FastAPI validates the body against the Policy model (422 on errors) before saving."""
        return request.app.state.policy_store.save(policy).to_dict()

    @app.get("/v1/results")
    def results(request: Request) -> dict[str, Any]:
        folder: Path = request.app.state.settings.results_dir
        items: list[dict[str, Any]] = []
        for path in sorted(folder.glob("*.json")) if folder.is_dir() else []:
            try:
                items.append({"file": path.name, "data": json.loads(path.read_text(encoding="utf-8"))})
            except Exception:
                continue  # skip unreadable result files
        return {"results": items}


def _audit(request: Request, outcome: Any, route: str, model: str | None) -> None:
    """Metadata only. A failing audit write must never break the request."""
    try:
        request.app.state.audit.record(
            risk_score=outcome.score, risk_level=outcome.level, action=outcome.action,
            entity_counts=outcome.entity_counts(), treatment_counts=outcome.treatment_counts(),
            epsilon_used=outcome.gate.epsilon_used, route=route, model=model,
            prompt_length=len(outcome.original), latency_ms=outcome.latency_ms,
        )
    except Exception:
        pass


app = create_app()
