"""Thin provider adapter isolating Gemini 4 Carbon, LiteLLM, failover & OTel telemetry."""

import asyncio
import time
from collections.abc import Awaitable, Callable
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from api.config import Settings, get_settings
from api.telemetry import (
    estimate_gemini_carbon_cost,
    estimate_token_count,
    get_telemetry_collector,
)
from guardrails.prompt_defense import sanitize_untrusted_xml
from llm.fixtures import render_mock_completion


class AdapterConfigurationError(RuntimeError):
    """Raised when live provider invocation is requested without valid credentials."""


def wrap_untrusted_source(raw_text: str) -> str:
    """Normalize invisible Unicode, escape XML delimiters, and wrap in <untrusted_source>."""
    return sanitize_untrusted_xml(raw_text)


class LLMRequest(BaseModel):
    """Strict input contract for text and multimodal vision calls across Osmosis."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    task_name: str = Field(min_length=1, max_length=64)
    system_prompt: str = Field(min_length=1)
    user_prompt: str = Field(min_length=1)
    untrusted_context: str | None = Field(default=None)
    image_b64_jpegs: tuple[str, ...] = Field(default=())
    temperature: float = Field(default=0.0, ge=0.0, le=1.0)
    max_tokens: int = Field(default=1024, ge=1, le=8192)

    def assemble_user_message(self) -> str:
        """Combine trusted instruction prompt with XML-sandboxed untrusted input."""
        if not self.untrusted_context:
            return self.user_prompt
        sandboxed = wrap_untrusted_source(self.untrusted_context)
        return f"{self.user_prompt}\n\n{sandboxed}"


class LLMResponse(BaseModel):
    """Normalized model response with telemetry, failover, and cost accounting fields."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    content: str
    model: str
    provider: str
    mock: bool
    fixture_id: str | None = None
    prompt_tokens: int = Field(ge=0)
    completion_tokens: int = Field(ge=0)
    cost_usd: float = Field(ge=0.0)
    estimated_live_cost_usd: float = Field(default=0.0, ge=0.0)
    fallback_used: bool = Field(default=False)
    latency_ms: float = Field(ge=0.0)


LiveCallerFn = Callable[[dict[str, Any]], Awaitable[Any]]


class LLMAdapter:
    """Single gateway for Gemini 4 Carbon, local Ollama fallback, and MOCK_AI fixtures."""

    def __init__(
        self,
        settings: Settings | None = None,
        live_caller: LiveCallerFn | None = None,
    ) -> None:
        self._settings = settings or get_settings()
        self._live_caller = live_caller

    @property
    def active_model(self) -> str:
        """Return effective model identifier for current configuration."""
        if self._settings.mock_ai:
            return "mock/gemini-4-carbon-fixture"
        if self._settings.llm_provider == "ollama":
            return self._settings.fallback_local_model
        return self._settings.primary_model

    def _validate_live_config(self) -> None:
        if self._settings.llm_provider == "gemini" and not self._settings.gemini_api_key.strip():
            raise AdapterConfigurationError(
                "GEMINI_API_KEY is required when MOCK_AI=false and LLM_PROVIDER=gemini."
            )

    async def complete(self, request: LLMRequest) -> LLMResponse:
        """Execute deterministic mock completion or live LiteLLM call with bounded failover."""
        started = time.perf_counter()
        assembled_user_message = request.assemble_user_message()
        collector = get_telemetry_collector()

        if self._settings.mock_ai:
            frame_sig = f"frames={len(request.image_b64_jpegs)}"
            content, fixture_id = render_mock_completion(
                task_name=request.task_name,
                prompt_payload=f"{request.system_prompt}\n{assembled_user_message}\n{frame_sig}",
            )
            est_prompt = estimate_token_count(f"{request.system_prompt}\n{assembled_user_message}")
            est_comp = estimate_token_count(content)
            est_cost = estimate_gemini_carbon_cost(est_prompt, est_comp)
            elapsed_ms = round((time.perf_counter() - started) * 1000.0, 3)

            collector.record_llm_span(
                name=request.task_name,
                model=self.active_model,
                provider="mock",
                duration_ms=elapsed_ms,
                prompt_tokens=est_prompt,
                completion_tokens=est_comp,
                actual_cost_usd=0.0,
                estimated_live_cost_usd=est_cost,
                fallback_triggered=False,
                attributes={"prompt_preview": assembled_user_message[:200]},
            )
            return LLMResponse(
                content=content,
                model=self.active_model,
                provider="mock",
                mock=True,
                fixture_id=fixture_id,
                prompt_tokens=0,
                completion_tokens=0,
                cost_usd=0.0,
                estimated_live_cost_usd=est_cost,
                fallback_used=False,
                latency_ms=elapsed_ms,
            )

        self._validate_live_config()
        if self._live_caller is not None:
            caller: Any = self._live_caller
        else:
            import os

            os.environ.setdefault("LITELLM_LOCAL_MODEL_COST_MAP", "True")
            import litellm

            caller = litellm.acompletion

        user_content: str | list[dict[str, Any]]
        if request.image_b64_jpegs:
            parts: list[dict[str, Any]] = [{"type": "text", "text": assembled_user_message}]
            for frame_b64 in request.image_b64_jpegs:
                parts.append(
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:image/jpeg;base64,{frame_b64}"},
                    }
                )
            user_content = parts
        else:
            user_content = assembled_user_message

        kwargs: dict[str, Any] = {
            "model": self.active_model,
            "messages": [
                {"role": "system", "content": request.system_prompt},
                {"role": "user", "content": user_content},
            ],
            "temperature": request.temperature,
            "max_tokens": request.max_tokens,
            "timeout": self._settings.llm_timeout_seconds,
            "num_retries": self._settings.llm_max_retries,
        }
        if self._settings.llm_provider == "ollama":
            kwargs["api_base"] = self._settings.ollama_api_base
        else:
            kwargs["api_key"] = self._settings.gemini_api_key

        try:
            raw_response = await asyncio.wait_for(
                caller(kwargs) if self._live_caller else caller(**kwargs),
                timeout=self._settings.llm_timeout_seconds,
            )
        except Exception as primary_exc:
            if not self._settings.enable_provider_fallback:
                raise
            # Circuit-break to deterministic local degraded fixture so workers never crash
            content, fixture_id = render_mock_completion(
                task_name=request.task_name,
                prompt_payload=f"{request.system_prompt}\n{assembled_user_message}\nfallback",
            )
            elapsed_ms = round((time.perf_counter() - started) * 1000.0, 3)
            collector.record_llm_span(
                name=request.task_name,
                model=self._settings.fallback_local_model,
                provider="fallback_degraded",
                duration_ms=elapsed_ms,
                prompt_tokens=0,
                completion_tokens=0,
                actual_cost_usd=0.0,
                estimated_live_cost_usd=0.0,
                fallback_triggered=True,
                attributes={
                    "primary_error": type(primary_exc).__name__,
                    "prompt_preview": assembled_user_message[:200],
                },
            )
            return LLMResponse(
                content=content,
                model=self._settings.fallback_local_model,
                provider="fallback_degraded",
                mock=False,
                fixture_id=fixture_id,
                prompt_tokens=0,
                completion_tokens=0,
                cost_usd=0.0,
                estimated_live_cost_usd=0.0,
                fallback_used=True,
                latency_ms=elapsed_ms,
            )

        elapsed_ms = round((time.perf_counter() - started) * 1000.0, 3)
        choice_content = str(raw_response.choices[0].message.content or "")
        usage = getattr(raw_response, "usage", None)
        prompt_tokens = int(getattr(usage, "prompt_tokens", 0) or 0)
        completion_tokens = int(getattr(usage, "completion_tokens", 0) or 0)

        try:
            import os

            os.environ.setdefault("LITELLM_LOCAL_MODEL_COST_MAP", "True")
            import litellm

            computed_cost = float(litellm.completion_cost(completion_response=raw_response) or 0.0)
        except Exception:
            computed_cost = estimate_gemini_carbon_cost(prompt_tokens, completion_tokens)

        clean_cost = max(0.0, round(computed_cost, 6))
        collector.record_llm_span(
            name=request.task_name,
            model=self.active_model,
            provider=self._settings.llm_provider,
            duration_ms=elapsed_ms,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            actual_cost_usd=clean_cost,
            estimated_live_cost_usd=clean_cost,
            fallback_triggered=False,
            attributes={"prompt_preview": assembled_user_message[:200]},
        )

        return LLMResponse(
            content=choice_content,
            model=self.active_model,
            provider=self._settings.llm_provider,
            mock=False,
            fixture_id=None,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            cost_usd=clean_cost,
            estimated_live_cost_usd=clean_cost,
            fallback_used=False,
            latency_ms=elapsed_ms,
        )
