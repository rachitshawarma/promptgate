"""Environment settings, loaded once from backend/.env."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BACKEND_DIR / ".env")


def _bool(value: str | None) -> bool:
    return (value or "").strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    gemini_api_key: str
    ollama_model: str
    ollama_url: str
    demo_mode: bool
    spacy_model: str
    policies_path: Path
    db_path: Path


def get_settings() -> Settings:
    return Settings(
        gemini_api_key=os.getenv("GEMINI_API_KEY", "").strip(),
        ollama_model=os.getenv("OLLAMA_MODEL", "qwen2.5:3b").strip() or "qwen2.5:3b",
        ollama_url=os.getenv("OLLAMA_URL", "http://localhost:11434").rstrip("/"),
        demo_mode=_bool(os.getenv("PROMPTGATE_DEMO_MODE")),
        spacy_model="en_core_web_sm",
        policies_path=BACKEND_DIR / "policies.yaml",
        db_path=BACKEND_DIR / "promptgate.db",
    )
