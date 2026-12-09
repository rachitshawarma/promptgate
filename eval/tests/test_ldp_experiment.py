from __future__ import annotations

from pathlib import Path

import pytest

import ldp_experiment as lx
import llm


class Oracle(llm.LLMClient):
    """Pretends to be a perfect reconstruction model: it knows the original of every prompt."""

    route = "oracle"

    def __init__(self, originals: dict[str, str], restore: bool = True) -> None:
        super().__init__("oracle" if restore else "blind", delay=0.0, retries=0)  # separate caches
        self.originals, self.restore = originals, restore

    def _call(self, messages: list[dict[str, str]]) -> str:
        system, user = messages[0]["content"], messages[1]["content"]
        if system == lx.REFERENCE_SYSTEM:
            return f"Answer about: {user}"
        restored = self.originals.get(user, user) if self.restore else user
        return f"RESTORED: {restored}\nANSWER: Answer about: {restored}"


@pytest.fixture(autouse=True)
def tmp_cache(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(llm, "CACHE_DIR", tmp_path)


@pytest.fixture(scope="module")
def items() -> list[lx.Item]:
    return lx.select_subset(per_lang=4)


def test_subset_is_balanced_and_has_uncertain_spans(items: list[lx.Item]) -> None:
    assert sum(i.lang == "en" for i in items) == 4 and sum(i.lang == "hi" for i in items) == 4
    assert all(i.uncertain for i in items)
    for i in items:
        for u in i.uncertain:
            assert i.text[u["start"]:u["end"]] == u["text"]
    assert lx.select_subset(per_lang=4) == items  # deterministic


def test_parse_reply() -> None:
    assert lx.parse_reply("RESTORED: a b\nANSWER: c d") == ("a b", "c d")
    assert lx.parse_reply("no format here") == ("no format here", "no format here")


def test_token_f1() -> None:
    assert lx.token_f1("the cat sat", "the cat sat") == 1.0
    assert lx.token_f1("", "x") == 0.0
    assert 0 < lx.token_f1("the cat", "the dog") < 1


def test_noise_is_reproducible_and_epsilon_controls_it(items: list[lx.Item]) -> None:
    item, policy = items[0], lx._policy()
    a = lx.selective_noise(item, 2, policy)
    assert a == lx.selective_noise(item, 2, policy)
    assert lx.whole_noise(item, 2) == lx.whole_noise(item, 2)
    noisy_whole, _, pieces = lx.whole_noise(item, 2)
    assert len(noisy_whole) == len(item.text) and noisy_whole != item.text
    # at a huge epsilon nothing changes
    assert lx.whole_noise(item, 60)[0] == item.text
    assert lx.selective_noise(item, 60, policy)[2] == [u["text"] for u in item.uncertain]
    # selective noise leaves the text outside the sensitive spans readable
    assert sum(w in item.text.split() for w in lx.selective_noise(item, 2, policy)[0].split()) > 2


def test_sweep_oracle_reconstructs_everything_and_identity_does_not(items: list[lx.Item], monkeypatch: pytest.MonkeyPatch) -> None:
    policy = lx._policy()
    originals = {lx.selective_noise(i, e, policy)[0]: i.text for i in items for e in (2,)}
    originals.update({lx.whole_noise(i, e)[0]: i.text for i in items for e in (2,)})
    oracle = Oracle(originals)
    bert = lx.BertScorer.__new__(lx.BertScorer)
    bert.scorer, bert.error = None, "disabled in tests"
    out = lx.run_sweep(oracle, items, [2], bert, policy, log=lambda *_: None)
    p = out["points"][0]
    assert out["llm_errors"] == 0 and out["aborted"] is None
    assert p["selective_sensitive_recon_rate"] in (1.0, None) and p["whole_sensitive_recon_rate"] in (1.0, None)
    assert p["selective_token_f1"] == pytest.approx(1.0)
    blind = lx.run_sweep(Oracle({}, restore=False), items, [2], bert, policy, log=lambda *_: None)["points"][0]
    assert (blind["whole_sensitive_recon_rate"] or 0) < 0.5
    assert blind["whole_token_f1"] < 1.0


def test_sweep_aborts_after_repeated_failures_but_returns_partial(items: list[lx.Item]) -> None:
    class Dead(llm.LLMClient):
        route = "dead"

        def __init__(self) -> None:
            super().__init__("dead", delay=0.0, retries=0)

        def _call(self, messages: list[dict[str, str]]) -> str:
            raise RuntimeError("quota exhausted")

    bert = lx.BertScorer.__new__(lx.BertScorer)
    bert.scorer, bert.error = None, "x"
    out = lx.run_sweep(Dead(), items, [2], bert, log=lambda *_: None)
    assert out["aborted"] and out["llm_errors"] >= 5 and out["points"] == []


def test_run_skips_unavailable_models(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(lx.GeminiClient, "check", lambda self: "no key")
    monkeypatch.setattr(lx.BertScorer, "__init__", lambda self: setattr(self, "scorer", None) or setattr(self, "error", "off"))
    out = lx.run(limit=2, epsilons=[2], use_ollama=False, log=lambda *_: None)
    assert out["runs"] == [] and "gemini" in out["skipped"] and "--no-ollama" in out["skipped"]["ollama"]
