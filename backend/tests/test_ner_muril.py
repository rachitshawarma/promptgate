"""MuRIL NER backend. Passes with AND without backend/models/muril-ner:

* helper + fallback tests need no model at all;
* a tiny randomly-initialised BERT saved in the same format as the notebook's output checks
  loading, temperature scaling and long-prompt windowing (skipped only if torch is missing);
* the real fine-tuned model is checked only when its folder exists.
"""

from __future__ import annotations

import json
import math
from dataclasses import replace
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.detection import detect
from app.detection.merge import merge_spans
from app.detection.ner import SpacyNER
from app.detection.ner_muril import (
    MurilNER, decode_bio, read_temperature, resolve_model_dir, softmax, split_words,
)
from app.detection.types import Span
from app.main import create_app, load_ner

LABELS = ["O", "B-PERSON", "I-PERSON", "B-ORG", "I-ORG", "B-LOCATION", "I-LOCATION"]
REAL_MODEL = get_settings().muril_dir


# ------------------------------------------------------------------------------ pure helpers
def test_split_words_separates_punctuation_and_keeps_devanagari() -> None:
    text = "Rahul ko call karo, ok? नमस्ते"
    assert [text[s:e] for s, e in split_words(text)] == ["Rahul", "ko", "call", "karo", ",", "ok", "?", "नमस्ते"]


def test_decode_bio_groups_entities_and_averages_confidence() -> None:
    words = [(0, 5), (6, 11), (12, 14), (15, 21), (22, 25)]
    labels = ["B-PERSON", "I-PERSON", "O", "I-LOCATION", "B-ORG"]
    ents = decode_bio(words, labels, [0.9, 0.7, 0.99, 0.6, 0.8])
    assert [(t, s, e) for t, s, e, _ in ents] == [("PERSON", 0, 11), ("LOCATION", 15, 21), ("ORG", 22, 25)]
    assert ents[0][3] == pytest.approx(0.8)


def test_softmax_temperature_flattens_probabilities() -> None:
    sharp, flat = softmax([2.0, 0.0]), softmax([2.0, 0.0], temperature=2.0)
    assert sum(flat) == pytest.approx(1.0)
    assert flat[0] == pytest.approx(math.e / (math.e + 1))
    assert flat[0] < sharp[0]


def test_resolve_model_dir_accepts_one_nested_folder(tmp_path: Path) -> None:
    assert resolve_model_dir(tmp_path / "missing") is None
    nested = tmp_path / "muril-ner" / "muril-ner"
    nested.mkdir(parents=True)
    (nested / "config.json").write_text("{}")
    assert resolve_model_dir(tmp_path / "muril-ner") == nested


def test_read_temperature_defaults_to_one(tmp_path: Path) -> None:
    assert read_temperature(tmp_path) == 1.0
    (tmp_path / "temperature.json").write_text('{"temperature": 1.7}')
    assert read_temperature(tmp_path) == 1.7
    (tmp_path / "temperature.json").write_text('{"temperature": -3}')
    assert read_temperature(tmp_path) == 1.0


def test_merge_uses_model_bounds_and_small_bonus_for_muril() -> None:
    text = "Mail Veerabhadra Gonsalves now"
    model = Span("PERSON", 5, 26, text[5:26], 0.80, "MEDIUM", "ner")
    gaz = Span("PERSON", 5, 16, text[5:16], 0.60, "MEDIUM", "gazetteer")
    [muril] = merge_spans([model, gaz], agreement_bonus=0.05, prefer_model_bounds=True)
    assert (muril.start, muril.end, muril.confidence, muril.source) == (5, 26, pytest.approx(0.85), "ner+gazetteer")
    [spacy] = merge_spans([model, gaz])  # spaCy defaults: gazetteer bounds, +0.10
    assert (spacy.end, spacy.confidence) == (16, pytest.approx(0.90))
    [high] = merge_spans([replace(model, confidence=0.98), gaz], agreement_bonus=0.05, prefer_model_bounds=True)
    assert high.confidence == pytest.approx(0.98)  # agreement never lowers a confident model span


# ------------------------------------------------------------------------------ no model folder
def test_missing_folder_is_unavailable_and_falls_back_to_gazetteer(tmp_path: Path) -> None:
    ner = MurilNER(tmp_path / "muril-ner")
    assert not ner.available and "not found" in (ner.error or "")
    spans = ner.detect("Please write to Priyanka Menon today")
    assert spans and all(s.source == "gazetteer" for s in spans)


@pytest.mark.parametrize("choice", ["auto", "muril", "spacy"])
def test_load_ner_falls_back_to_spacy_without_folder(tmp_path: Path, choice: str) -> None:
    settings = replace(get_settings(), muril_dir=tmp_path / "none", ner_backend=choice)
    backend, status = load_ner(settings)
    assert isinstance(backend, SpacyNER) and backend.name == "spacy+gazetteer"
    assert status["found"] is False and status["loaded"] is False


def test_health_reports_active_ner_without_model(tmp_path: Path) -> None:
    settings = replace(get_settings(), demo_mode=True, muril_dir=tmp_path / "none",
                       db_path=tmp_path / "t.db", results_dir=tmp_path / "r")
    with TestClient(create_app(settings)) as client:
        ner = client.get("/health").json()["ner"]
    assert ner["backend"] == "spacy+gazetteer"
    assert ner["muril"]["found"] is False and ner["muril"]["loaded"] is False


# ------------------------------------------------------------------------------ tiny dummy model
def _tiny_model(folder: Path, temperature: float) -> None:
    """A 1-layer BERT in the notebook's output format. Its classifier ignores the input and always
    gives logits [0, 2, 0, 0, 0, 0, 0], so every word is B-PERSON with a known probability."""
    torch = pytest.importorskip("torch")
    transformers = pytest.importorskip("transformers")
    folder.mkdir(parents=True)
    letters = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
    vocab = ["[PAD]", "[UNK]", "[CLS]", "[SEP]", "[MASK]", *letters, *[f"##{c}" for c in letters], ",", ".", "?"]
    (folder / "vocab.txt").write_text("\n".join(vocab), encoding="utf-8")
    tok = transformers.BertTokenizerFast(vocab_file=str(folder / "vocab.txt"), do_lower_case=False)
    tok.save_pretrained(str(folder))
    config = transformers.BertConfig(
        vocab_size=len(vocab), hidden_size=16, num_hidden_layers=1, num_attention_heads=2,
        intermediate_size=32, max_position_embeddings=512, num_labels=len(LABELS),
        id2label=dict(enumerate(LABELS)), label2id={l: i for i, l in enumerate(LABELS)},
    )
    model = transformers.BertForTokenClassification(config)
    with torch.no_grad():
        model.classifier.weight.zero_()
        model.classifier.bias.zero_()
        model.classifier.bias[1] = 2.0
    model.save_pretrained(str(folder))
    (folder / "temperature.json").write_text(json.dumps({"temperature": temperature}))


@pytest.fixture(scope="module")
def tiny_dir(tmp_path_factory: pytest.TempPathFactory) -> Path:
    folder = tmp_path_factory.mktemp("models") / "muril-ner"
    _tiny_model(folder, temperature=2.0)
    return folder


def test_tiny_model_loads_and_applies_temperature(tiny_dir: Path) -> None:
    ner = MurilNER(tiny_dir, lazy=False)
    assert ner.available, ner.error
    assert ner.temperature == 2.0
    spans = ner.model_spans("Ravi met Anil")
    expected = math.e / (math.e + 6)  # softmax([0, 2, 0, ...] / 2)
    assert [s.text for s in spans] == ["Ravi", "met", "Anil"]
    assert all(s.type == "PERSON" and s.source == "ner" for s in spans)
    assert all(s.confidence == pytest.approx(expected, abs=1e-3) for s in spans)


def test_tiny_model_handles_long_prompts_in_windows(tiny_dir: Path) -> None:
    ner = MurilNER(tiny_dir, max_length=64, stride=16, batch_size=4)
    text = " ".join(f"word{i % 50}" for i in range(1500))  # ~ many windows of 64 tokens
    spans = ner.model_spans(text)
    assert len(spans) == 1500
    assert all(text[s.start:s.end] == s.text for s in spans)


def test_health_and_pipeline_use_muril_when_folder_exists(tiny_dir: Path, tmp_path: Path) -> None:
    settings = replace(get_settings(), demo_mode=True, muril_dir=tiny_dir,
                       db_path=tmp_path / "t.db", results_dir=tmp_path / "r")
    with TestClient(create_app(settings)) as client:
        ner = client.get("/health").json()["ner"]
        assert ner["backend"] == "muril+gazetteer" and ner["loaded"] is True
        assert ner["muril"]["temperature"] == 2.0
        resp = client.post("/v1/scan", json={"text": "Ravi met Anil"})
        assert resp.status_code == 200
    # restore the process-wide default for the other tests
    from app.detection.ner import set_backend
    set_backend(None)


def test_corrupt_folder_degrades_cleanly(tmp_path: Path) -> None:
    folder = tmp_path / "muril-ner"
    folder.mkdir()
    (folder / "config.json").write_text("not json")
    settings = replace(get_settings(), muril_dir=folder)
    backend, status = load_ner(settings)
    assert isinstance(backend, SpacyNER)
    assert status["found"] is True and status["loaded"] is False and status["error"]
    from app.detection.ner import set_backend
    set_backend(None)


# ------------------------------------------------------------------------------ real model (optional)
@pytest.mark.skipif(resolve_model_dir(REAL_MODEL) is None, reason="backend/models/muril-ner not installed")
def test_real_model_finds_people_and_places() -> None:
    ner = MurilNER(REAL_MODEL, lazy=False)
    assert ner.available, ner.error
    result = detect("Please send the invoice to Priyanka Menon in Mumbai by Friday", ner=ner)
    types = {s.type for s in result.spans}
    assert "PERSON" in types
    assert all(0.0 <= s.confidence <= 1.0 for s in result.spans)


def test_notebook_uses_the_same_word_regex_as_the_backend() -> None:
    from app.config import BACKEND_DIR
    from app.detection.ner_muril import WORD_RE

    nb_path = BACKEND_DIR.parent / "notebooks" / "muril_ner_finetune.ipynb"
    cells = json.loads(nb_path.read_text(encoding="utf-8"))["cells"]
    code = "".join("".join(c["source"]) for c in cells if c["cell_type"] == "code")
    assert f'WORD_RE = re.compile(r"{WORD_RE.pattern}")' in code


def test_notebook_rescales_murils_tiny_final_layernorm() -> None:
    # google/muril-base-cased's last LayerNorm has weights ~0.015 (other layers ~0.45); without rescaling
    # it the classifier barely trains and predicts "O" everywhere (all-zero val scores).
    from app.config import BACKEND_DIR

    nb_path = BACKEND_DIR.parent / "notebooks" / "muril_ner_finetune.ipynb"
    cells = json.loads(nb_path.read_text(encoding="utf-8"))["cells"]
    code = "".join("".join(c["source"]) for c in cells if c["cell_type"] == "code")
    train_at = code.index("trainer.train()")
    assert -1 < code.index("final_ln.weight.mul_(ln_scale)") < train_at
    assert "final_ln.bias.mul_(ln_scale)" in code
    assert "predicts only 'O'" in code  # the Step 8 sanity check
