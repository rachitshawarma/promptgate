"""Environment settings, loaded once from backend/.env."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BACKEND_DIR / ".env")

# LiteLLM's Google AI Studio provider uses the "gemini/" prefix. "-latest" always points at the
# current Flash model, so the default does not break when Google retires a version.
DEFAULT_GEMINI_MODEL = "gemini-flash-latest"


def _bool(value: str | None) -> bool:
    return (value or "").strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    gemini_api_key: str
    gemini_model: str
    ollama_model: str
    ollama_url: str
    demo_mode: bool
    spacy_model: str
    ner_backend: str  # "auto" (MuRIL if backend/models/muril-ner exists, else spaCy) | "spacy" | "muril"
    muril_dir: Path
    policies_path: Path
    db_path: Path
    results_dir: Path


def get_settings() -> Settings:
    gemini_model = os.getenv("GEMINI_MODEL", "").strip().removeprefix("gemini/") or DEFAULT_GEMINI_MODEL
    return Settings(
        gemini_api_key=os.getenv("GEMINI_API_KEY", "").strip(),
        gemini_model=gemini_model,
        ollama_model=os.getenv("OLLAMA_MODEL", "qwen2.5:3b").strip() or "qwen2.5:3b",
        ollama_url=os.getenv("OLLAMA_URL", "http://localhost:11434").rstrip("/"),
        demo_mode=_bool(os.getenv("PROMPTGATE_DEMO_MODE")),
        spacy_model="en_core_web_sm",
        ner_backend=(os.getenv("PROMPTGATE_NER", "auto").strip().lower() or "auto"),
        muril_dir=BACKEND_DIR / "models" / "muril-ner",
        policies_path=BACKEND_DIR / "policies.yaml",
        db_path=BACKEND_DIR / "promptgate.db",
        results_dir=BACKEND_DIR.parent / "eval" / "results",
    )
