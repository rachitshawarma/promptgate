"""FastAPI entry point. Models are loaded once at startup, never per request."""

from __future__ import annotations

import json
import logging
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app import router as llm_router
from app.audit import AuditLog
from app.config import Settings, get_settings
from app.detection.ner import NERBackend, SpacyNER, set_backend
from app.detection.ner_muril import MurilNER, resolve_model_dir
from app.pipeline import run_scan
from app.policy import Policy, PolicySaveError, PolicyStore
from app.protect import restore
from app.schemas import ChatRequest, ChatResponse, ScanRequest, ScanResponse

log = logging.getLogger("promptgate")

# One fake Hinglish prompt that touches the rules, the gazetteer and the NER model.
WARMUP_TEXT = "Mera naam Rohan Sharma hai, PAN ABCPS1234K, phone 98765 43210, Pune office."
# The Vite dev server on this laptop, or on its LAN address (to open the UI on a phone).
CORS_ORIGIN_REGEX = (
    r"http://(localhost|127\.0\.0\.1|192\.168\.\d{1,3}\.\d{1,3}|10\.\d{1,3}\.\d{1,3}\.\d{1,3}"
    r"|172\.(1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3}):5173"
)


def warm_up(policy: Policy) -> float | None:
    """Run one throw-away scan so the first real request does not pay one-time costs
    (regex compilation, gazetteer load, first NER inference). Returns its time in ms."""
    t0 = time.perf_counter()
    try:
        run_scan([WARMUP_TEXT], policy)
    except Exception:  # never block startup
        log.exception("warm-up scan failed")
        return None
    return round((time.perf_counter() - t0) * 1000, 1)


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
        app.state.warmup_ms = warm_up(app.state.policy_store.policy)
        yield
        app.state.audit.close()

    app = FastAPI(title="PromptGate", version="1.0.0", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origin_regex=CORS_ORIGIN_REGEX,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(PolicySaveError)
    async def _policy_save_failed(_: Request, exc: PolicySaveError) -> JSONResponse:
        return JSONResponse(status_code=503, content={"detail": str(exc)})

    @app.exception_handler(Exception)
    async def _unexpected(_: Request, exc: Exception) -> JSONResponse:
        # Last line of defence: a bug in one request returns JSON, the server keeps running.
        log.exception("unhandled error")
        return JSONResponse(status_code=500, content={"detail": f"Internal error ({type(exc).__name__})"})

    _add_routes(app)
    return app


def _add_routes(app: FastAPI) -> None:
    @app.get("/health")
    def health(request: Request) -> dict[str, Any]:
        settings: Settings = request.app.state.settings
        ner: NERBackend = request.app.state.ner
        store: PolicyStore = request.app.state.policy_store
        reachable = llm_router.ollama_reachable(settings.ollama_url)
        gemini_on = bool(settings.gemini_api_key) and not settings.demo_mode
        return {
            "status": "ok",
            "ner": {
                "backend": ner.name,  # "muril+gazetteer" | "spacy+gazetteer"
                "loaded": ner.available, "model": ner.model, "error": ner.error,
                "muril": request.app.state.muril_status,
            },
            # "active" = what the router will really use right now (demo mode forces the mock).
            "gemini": {"configured": bool(settings.gemini_api_key), "active": gemini_on,
                       "model": settings.gemini_model},
            "ollama": {"reachable": reachable, "active": reachable and not settings.demo_mode,
                       "model": settings.ollama_model, "url": settings.ollama_url},
            "demo_mode": settings.demo_mode,
            "policy": {"valid": store.load_error is None, "error": store.load_error},
            "warmup_ms": getattr(request.app.state, "warmup_ms", None),
        }

    @app.post("/v1/scan", response_model=ScanResponse)
    def scan(body: ScanRequest, request: Request) -> ScanResponse:
        policy = request.app.state.policy_store.policy
        outcome = run_scan([body.text], policy)
        _audit(request, outcome, "none", None, source="scan")
        return outcome.to_response(policy)

    @app.post("/v1/chat", response_model=ChatResponse)
    def chat(body: ChatRequest, request: Request) -> ChatResponse:
        settings: Settings = request.app.state.settings
        policy = request.app.state.policy_store.policy
        outcome = run_scan([m.content for m in body.messages], policy)
        scan_part = outcome.to_response(policy).model_dump()

        system_note: str | None = None
        if outcome.action == "BLOCK":
            result = None
            sent_text: str | None = None
            route, model, reply, restored = "none", None, None, None
        else:
            segments = outcome.protected_segments()
            sent = [{"role": m.role, "content": c} for m, c in zip(body.messages, segments)]
            result = llm_router.send(outcome.action, sent, outcome.gate.perturbed, settings)
            sent_text = outcome.protected_text
            if outcome.gate.perturbed:
                system_note = llm_router.LDP_NOTE
            route, model, reply = result.route, result.model, result.reply
            restored = restore(result.reply, outcome.gate.redactor.mapping)

        _audit(request, outcome, route, model)
        return ChatResponse(
            **scan_part, sent_text=sent_text, route=route, model=model,  # type: ignore[arg-type]
            reply=reply, restored_reply=restored, system_note=system_note,
            fallback_reason=result.fallback_reason if result else None,
            llm_latency_ms=result.latency_ms if result else None,
        )

    @app.get("/v1/audit")
    def audit(request: Request, limit: int = 100) -> list[dict[str, Any]]:
        return request.app.state.audit.recent(limit)

    @app.delete("/v1/audit/demo")
    def clear_demo(request: Request) -> dict[str, int]:
        """Delete rows written by scripts/seed_demo.py. Real audit rows are kept."""
        return {"deleted": request.app.state.audit.delete_demo()}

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


def _audit(request: Request, outcome: Any, route: str, model: str | None, source: str = "chat") -> None:
    """Metadata only. A failing audit write must never break the request."""
    try:
        request.app.state.audit.record(
            risk_score=outcome.score, risk_level=outcome.level, action=outcome.action,
            entity_counts=outcome.entity_counts(), treatment_counts=outcome.treatment_counts(),
            epsilon_used=outcome.gate.epsilon_used, route=route, model=model,
            prompt_length=len(outcome.original), latency_ms=outcome.latency_ms, source=source,
        )
    except Exception:
        pass


app = create_app()
