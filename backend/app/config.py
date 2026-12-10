"""Environment settings, loaded once from backend/.env."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BACKEND_DIR / ".env")
# LiteLLM otherwise downloads its model price map at import time: slow, and it fails offline.
os.environ.setdefault("LITELLM_LOCAL_MODEL_COST_MAP", "True")

# LiteLLM's Google AI Studio provider uses the "gemini/" prefix. "-latest" always points at the
# current model, so the default does not break when Google retires a version. Flash-Lite answers
# fastest and rarely times out on the free tier, which matters in a live demo.
DEFAULT_GEMINI_MODEL = "gemini-flash-lite-latest"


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
        # 127.0.0.1, not localhost: on Windows "localhost" tries IPv6 first and stalls when Ollama is off.
        ollama_url=(os.getenv("OLLAMA_URL", "").strip() or "http://127.0.0.1:11434").rstrip("/"),
        demo_mode=_bool(os.getenv("PROMPTGATE_DEMO_MODE")),
        spacy_model="en_core_web_sm",
        ner_backend=(os.getenv("PROMPTGATE_NER", "auto").strip().lower() or "auto"),
        muril_dir=BACKEND_DIR / "models" / "muril-ner",
        policies_path=BACKEND_DIR / "policies.yaml",
        # PROMPTGATE_DB: another audit database (tests/e2e_check.py --spawn uses a temporary one)
        db_path=Path(os.getenv("PROMPTGATE_DB", "").strip() or BACKEND_DIR / "promptgate.db"),
        results_dir=BACKEND_DIR.parent / "eval" / "results",
    )
