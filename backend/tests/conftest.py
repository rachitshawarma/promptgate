from __future__ import annotations

import shutil
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import BACKEND_DIR, get_settings
from app.main import create_app


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    """App in demo mode with a temp DB, temp policy copy and an empty results folder.
    Uses spaCy (fast to load) so each test's fresh app starts quickly; MuRIL has its own tests."""
    policies = tmp_path / "policies.yaml"
    shutil.copy(BACKEND_DIR / "policies.yaml", policies)
    settings = replace(
        get_settings(), demo_mode=True, gemini_api_key="", db_path=tmp_path / "t.db",
        policies_path=policies, results_dir=tmp_path / "results", ner_backend="spacy",
    )
    with TestClient(create_app(settings)) as c:
        yield c
