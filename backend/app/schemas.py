"""Request/response models for the HTTP API."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, model_validator

# Generous for real prompts, small enough that detection always stays well under a second.
MAX_TEXT = 20_000
MAX_CHAT_TOTAL = 60_000


class ScanRequest(BaseModel):
    text: str = Field(max_length=MAX_TEXT)


class ChatMessage(BaseModel):
    role: Literal["system", "user", "assistant"]
    content: str = Field(max_length=MAX_TEXT)


class ChatRequest(BaseModel):
    messages: list[ChatMessage] = Field(min_length=1, max_length=50)

    @model_validator(mode="after")
    def _total_size(self) -> ChatRequest:
        if sum(len(m.content) for m in self.messages) > MAX_CHAT_TOTAL:
            raise ValueError(f"conversation too long (max {MAX_CHAT_TOTAL} characters in total)")
        return self


class ScanSpan(BaseModel):
    start: int
    end: int
    type: str
    text: str
    confidence: float
    severity: str
    source: str
    treatment: Literal["redacted", "perturbed", "kept"]


class ScanResponse(BaseModel):
    original: str
    protected_text: str
    spans: list[ScanSpan]
    risk_score: float
    risk_level: str
    action: str
    reasons: list[str]
    latency_ms: float


class ChatResponse(ScanResponse):
    sent_text: str | None  # null when BLOCKed: nothing was sent
    route: Literal["gemini", "ollama", "mock", "none"]
    model: str | None
    reply: str | None
    restored_reply: str | None
    fallback_reason: str | None = None
    llm_latency_ms: float | None = None
    system_note: str | None = None  # the LDP note sent alongside sent_text, if any
