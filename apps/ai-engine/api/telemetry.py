"""PII-redacted OpenTelemetry / Langfuse tracing & Gemini 4 Carbon unit-cost ledger (ADR-008)."""

from __future__ import annotations

import hashlib
import math
import re
import threading
import uuid
from collections import deque
from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict

# Gemini 4 Carbon published token pricing ($0.15 / 1M prompt, $0.60 / 1M completion)
GEMINI_4_CARBON_INPUT_USD_PER_1M = 0.15
GEMINI_4_CARBON_OUTPUT_USD_PER_1M = 0.60

EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
SECRET_TOKEN_RE = re.compile(
    r"(?:Bearer\s+[A-Za-z0-9._~+/=\-]{12,}|sk-[A-Za-z0-9_\-]{12,}|AIza[0-9A-Za-z_\-]{20,})",
    re.IGNORECASE,
)
PHONE_RE = re.compile(r"(?<!\d)(?:\+?\d{1,2}[\s.\-]?)?\(?\d{3}\)?[\s.\-]\d{3}[\s.\-]\d{4}(?!\d)")


def redact_pii(raw_value: str) -> str:
    """Scrub emails, bearer/API secrets, and phone numbers prior to span recording."""
    scrubbed = SECRET_TOKEN_RE.sub("[REDACTED_SECRET]", raw_value)
    scrubbed = EMAIL_RE.sub("[REDACTED_EMAIL]", scrubbed)
    scrubbed = PHONE_RE.sub("[REDACTED_PHONE]", scrubbed)
    return scrubbed


def pseudonymize_user_id(user_id: uuid.UUID | str) -> str:
    """One-way SHA-256 prefix for external telemetry trace correlation without raw UUID leak."""
    digest = hashlib.sha256(str(user_id).encode("utf-8")).hexdigest()[:12]
    return f"usr_{digest}"


def estimate_token_count(text: str) -> int:
    """Conservative BPE approximation (~4 UTF-8 chars per token)."""
    if not text:
        return 0
    return max(1, math.ceil(len(text) / 4))


def estimate_gemini_carbon_cost(prompt_tokens: int, completion_tokens: int) -> float:
    """Compute Gemini 4 Carbon inference cost in USD."""
    in_cost = (prompt_tokens / 1_000_000.0) * GEMINI_4_CARBON_INPUT_USD_PER_1M
    out_cost = (completion_tokens / 1_000_000.0) * GEMINI_4_CARBON_OUTPUT_USD_PER_1M
    return round(in_cost + out_cost, 6)


class TelemetrySpan(BaseModel):
    """Immutable PII-scrubbed OpenTelemetry / Langfuse span record."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    trace_id: str
    span_id: str
    name: str
    model: str
    provider: str
    duration_ms: float
    prompt_tokens: int
    completion_tokens: int
    actual_cost_usd: float
    estimated_live_cost_usd: float
    fallback_triggered: bool
    attributes: dict[str, str]
    recorded_at: datetime


class TelemetryCollector:
    """Bounded in-memory OTel/Langfuse ring buffer with mandatory pre-recording PII scrubbing."""

    def __init__(self, max_spans: int = 2000) -> None:
        self._max_spans = max_spans
        self._lock = threading.Lock()
        self._spans: deque[TelemetrySpan] = deque(maxlen=max_spans)

    def record_llm_span(
        self,
        *,
        name: str,
        model: str,
        provider: str,
        duration_ms: float,
        prompt_tokens: int,
        completion_tokens: int,
        actual_cost_usd: float,
        estimated_live_cost_usd: float,
        fallback_triggered: bool,
        attributes: dict[str, Any] | None = None,
        trace_id: str | None = None,
    ) -> TelemetrySpan:
        safe_attrs: dict[str, str] = {}
        for k, v in (attributes or {}).items():
            if k.lower() in ("authorization", "api_key", "cookie", "jwt"):
                safe_attrs[k] = "[REDACTED_HEADER]"
            elif k.lower() == "user_id":
                safe_attrs[k] = pseudonymize_user_id(str(v))
            else:
                safe_attrs[k] = redact_pii(str(v))[:280]

        span = TelemetrySpan(
            trace_id=trace_id or uuid.uuid4().hex,
            span_id=uuid.uuid4().hex[:16],
            name=name,
            model=model,
            provider=provider,
            duration_ms=round(duration_ms, 3),
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            actual_cost_usd=actual_cost_usd,
            estimated_live_cost_usd=estimated_live_cost_usd,
            fallback_triggered=fallback_triggered,
            attributes=safe_attrs,
            recorded_at=datetime.now(UTC),
        )
        with self._lock:
            self._spans.append(span)
        return span

    def recent_spans(self, limit: int = 100) -> list[TelemetrySpan]:
        with self._lock:
            items = list(self._spans)
        return items[-limit:]

    def clear(self) -> None:
        with self._lock:
            self._spans.clear()


_GLOBAL_TELEMETRY = TelemetryCollector()


def get_telemetry_collector() -> TelemetryCollector:
    return _GLOBAL_TELEMETRY
