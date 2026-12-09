"""LLM access for the evaluation: Gemini (via LiteLLM) and local Ollama, with an on-disk cache.

Every completion is cached in eval/cache/<name>.jsonl keyed by (model, messages), so reruns are
free. Uncached Gemini calls are spaced by `delay` seconds and retried with back-off on errors
(rate limits on the free tier), so a long sweep survives 429s and can be resumed.
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import httpx

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / "backend"))

from app.config import get_settings  # noqa: E402

CACHE_DIR = ROOT / "cache"


class LLMError(RuntimeError):
    """A completion failed after all retries."""


class LLMClient:
    """Cached chat client. Subclasses implement `_call`."""

    route = "base"
    workers = 1

    def __init__(self, model: str, delay: float = 0.0, retries: int = 4) -> None:
        self.model = model
        self.delay = delay
        self.retries = retries
        self.calls = 0  # uncached calls actually made
        self.cache_hits = 0
        self._last_start = 0.0
        self._lock = threading.Lock()  # guards the cache file
        self._pace = threading.Lock()  # serialises call starts so they stay `delay` apart
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        self._path = CACHE_DIR / f"{self.route}_{self.model.replace(':', '_').replace('/', '_')}.jsonl"
        self._cache: dict[str, str] = {}
        if self._path.exists():
            for line in self._path.read_text(encoding="utf-8").splitlines():
                try:
                    row = json.loads(line)
                    self._cache[row["key"]] = row["reply"]
                except (ValueError, KeyError):
                    continue  # a half-written last line must not break the run

    # -- interface
    def check(self) -> str | None:
        """None when usable, otherwise the reason it is not."""
        raise NotImplementedError

    def _call(self, messages: list[dict[str, str]]) -> str:
        raise NotImplementedError

    # -- cached completion
    def _key(self, messages: list[dict[str, str]]) -> str:
        blob = json.dumps({"m": self.model, "msgs": messages}, ensure_ascii=False, sort_keys=True)
        return hashlib.sha256(blob.encode("utf-8")).hexdigest()

    def complete(self, messages: list[dict[str, str]]) -> str:
        key = self._key(messages)
        if key in self._cache:
            self.cache_hits += 1
            return self._cache[key]
        last: Exception | None = None
        for attempt in range(self.retries + 1):
            with self._pace:  # spacing between call STARTS, even with several worker threads
                wait = self.delay - (time.monotonic() - self._last_start)
                if wait > 0:
                    time.sleep(wait)
                self._last_start = time.monotonic()
            try:
                reply = self._call(messages)
                self.calls += 1
                break
            except Exception as exc:  # rate limit, timeout, transient server error
                last = exc
                if attempt < self.retries:
                    time.sleep(min(60.0, 8.0 * (2 ** attempt)))  # back off: 8, 16, 32, 60 s
        else:
            raise LLMError(f"{self.route} failed after {self.retries + 1} attempts: {type(last).__name__}: {str(last)[:160]}")
        self._cache[key] = reply
        with self._lock, self._path.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"key": key, "reply": reply}, ensure_ascii=False) + "\n")
        return reply

    def complete_many(self, jobs: list[list[dict[str, str]]], workers: int = 1, abort_after: int = 5
                      ) -> tuple[list[str | None], list[str]]:
        """Run several completions, `workers` at a time (call starts are still `delay` apart, so this
        only hides latency). Returns (replies with None for failures, error messages). After
        `abort_after` failures in a row the remaining jobs are skipped."""
        errors: list[str] = []
        streak = 0
        stop = threading.Event()

        def one(messages: list[dict[str, str]]) -> str | None:
            nonlocal streak
            if stop.is_set():
                return None
            try:
                reply = self.complete(messages)
                streak = 0
                return reply
            except LLMError as exc:
                errors.append(str(exc))
                streak += 1
                if streak >= abort_after:
                    stop.set()
                return None

        with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
            return list(pool.map(one, jobs)), errors


class GeminiClient(LLMClient):
    route = "gemini"
    # gemini-flash-latest is a slow "thinking" model that often exceeds 60 s on the free tier;
    # the lite model answers in ~3 s and is plenty for restoring noisy text.
    DEFAULT_MODEL = "gemini-flash-lite-latest"

    workers = 4  # latency is 3-60 s on the free tier; the spacing between starts is what limits throughput

    def __init__(self, delay: float = 4.5, model: str | None = None) -> None:
        self.settings = get_settings()
        chosen = (model or os.getenv("EVAL_GEMINI_MODEL") or self.DEFAULT_MODEL).removeprefix("gemini/")
        super().__init__(chosen, delay=delay)

    def check(self) -> str | None:
        if not self.settings.gemini_api_key:
            return "GEMINI_API_KEY is not set in backend/.env"
        return None  # PROMPTGATE_DEMO_MODE only affects the API router, not the evaluation

    def _call(self, messages: list[dict[str, str]]) -> str:
        os.environ.setdefault("LITELLM_LOG", "ERROR")  # hide the per-call deprecation warnings
        import litellm

        resp = litellm.completion(
            model=f"gemini/{self.model}", messages=messages, api_key=self.settings.gemini_api_key,
            temperature=0, timeout=60, num_retries=0, max_tokens=1200,
        )
        text = resp.choices[0].message.content
        if not text:
            raise RuntimeError("empty reply")
        return str(text)


class OllamaClient(LLMClient):
    route = "ollama"

    def __init__(self) -> None:
        self.settings = get_settings()
        super().__init__(self.settings.ollama_model, delay=0.0, retries=1)

    def check(self) -> str | None:
        try:
            tags = httpx.get(f"{self.settings.ollama_url}/api/tags", timeout=3).json()
        except Exception:
            return f"Ollama not reachable at {self.settings.ollama_url}"
        names = {m.get("name") for m in tags.get("models", [])}
        if self.model not in names and f"{self.model}:latest" not in names:
            return f"Ollama is running but model '{self.model}' is not pulled"
        return None

    def _call(self, messages: list[dict[str, str]]) -> str:
        resp = httpx.post(
            f"{self.settings.ollama_url}/api/chat",
            json={"model": self.model, "messages": messages, "stream": False, "options": {"temperature": 0}},
            timeout=180,
        )
        resp.raise_for_status()
        data: dict[str, Any] = resp.json()
        return str(data["message"]["content"])
