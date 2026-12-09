from __future__ import annotations

from pathlib import Path

import pytest

import llm


class Flaky(llm.LLMClient):
    route = "fake"

    def __init__(self, fail_times: int = 0, always_fail: bool = False, model: str = "fake-model") -> None:
        super().__init__(model, delay=0.0, retries=2)
        self.fail_times, self.always_fail, self.attempts = fail_times, always_fail, 0

    def _call(self, messages: list[dict[str, str]]) -> str:
        self.attempts += 1
        if self.always_fail or self.attempts <= self.fail_times:
            raise RuntimeError("429 rate limited")
        return "reply:" + messages[-1]["content"]


@pytest.fixture(autouse=True)
def isolated_cache(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(llm, "CACHE_DIR", tmp_path)
    monkeypatch.setattr(llm.time, "sleep", lambda s: None)  # no real back-off in tests


MSG = [{"role": "user", "content": "hello"}]


def test_second_call_and_new_process_hit_the_cache() -> None:
    c = Flaky()
    assert c.complete(MSG) == "reply:hello"
    assert c.complete(MSG) == "reply:hello"
    assert (c.calls, c.cache_hits) == (1, 1)
    c2 = Flaky()  # a fresh client reads the file written by the first
    assert c2.complete(MSG) == "reply:hello" and c2.calls == 0 and c2.cache_hits == 1


def test_different_messages_are_cached_separately() -> None:
    c = Flaky()
    c.complete(MSG)
    c.complete([{"role": "user", "content": "other"}])
    assert c.calls == 2


def test_retries_then_succeeds() -> None:
    c = Flaky(fail_times=2)
    assert c.complete(MSG) == "reply:hello"
    assert c.attempts == 3


def test_gives_up_after_retries_and_does_not_cache_failures() -> None:
    c = Flaky(always_fail=True)
    with pytest.raises(llm.LLMError):
        c.complete(MSG)
    assert c.attempts == 3 and not c._cache


def test_corrupt_cache_line_is_ignored(tmp_path: Path) -> None:
    (tmp_path / "fake_fake-model.jsonl").write_text('{"key": "abc", "reply": "x"}\n{"broken', encoding="utf-8")
    assert Flaky()._cache == {"abc": "x"}


def test_delay_spaces_calls(monkeypatch: pytest.MonkeyPatch) -> None:
    slept: list[float] = []
    monkeypatch.setattr(llm.time, "sleep", slept.append)
    c = Flaky()
    c.delay = 5.0
    c.complete(MSG)
    c.complete([{"role": "user", "content": "two"}])
    assert slept and 0 < slept[-1] <= 5.0


def test_ollama_check_reports_unreachable(monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(*a: object, **k: object) -> None:
        raise OSError("down")

    monkeypatch.setattr(llm.httpx, "get", boom)
    assert "not reachable" in (llm.OllamaClient().check() or "")


def test_gemini_check_needs_key(monkeypatch: pytest.MonkeyPatch) -> None:
    g = llm.GeminiClient()
    g.settings = type("S", (), {"gemini_api_key": ""})()
    assert "GEMINI_API_KEY" in (g.check() or "")


def test_complete_many_runs_in_parallel_caches_and_aborts_on_repeated_failure() -> None:
    c = Flaky()
    jobs = [[{"role": "user", "content": str(i)}] for i in range(6)]
    replies, errors = c.complete_many(jobs, workers=3)
    assert replies == [f"reply:{i}" for i in range(6)] and errors == []
    again, _ = Flaky().complete_many(jobs, workers=3)
    assert again == replies  # all from cache
    dead = Flaky(always_fail=True, model="dead-model")
    replies, errors = dead.complete_many(jobs, workers=1, abort_after=2)
    assert replies == [None] * 6 and len(errors) == 2  # stopped submitting after two failures in a row
