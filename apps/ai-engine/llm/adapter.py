"""Thin provider adapter isolating Gemini 4 Carbon, LiteLLM, and MOCK_AI (ADR-001)."""

import time
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from api.config import Settings, get_settings
from llm.fixtures import render_mock_completion


class AdapterConfigurationError(RuntimeError):
    """Raised when live provider invocation is requested without valid credentials."""


def wrap_untrusted_source(raw_text: str) -> str:
    """Escape XML closing delimiters and wrap untrusted external content safely."""
    sanitized = raw_text.replace("</untrusted_source>", "&lt;/untrusted_source&gt;")
    return f"<untrusted_source>\n{sanitized}\n</untrusted_source>"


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
    """Normalized model response with telemetry and cost accounting fields."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    content: str
    model: str
    provider: str
    mock: bool
    fixture_id: str | None = None
    prompt_tokens: int = Field(ge=0)
    completion_tokens: int = Field(ge=0)
    cost_usd: float = Field(ge=0.0)
    latency_ms: float = Field(ge=0.0)


class LLMAdapter:
    """Single gateway for Gemini 4 Carbon, local Ollama fallback, and MOCK_AI fixtures."""

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()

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
        """Execute deterministic mock completion or live LiteLLM text/vision completion."""
        started = time.perf_counter()
        assembled_user_message = request.assemble_user_message()

        if self._settings.mock_ai:
            frame_sig = f"frames={len(request.image_b64_jpegs)}"
            content, fixture_id = render_mock_completion(
                task_name=request.task_name,
                prompt_payload=f"{request.system_prompt}\n{assembled_user_message}\n{frame_sig}",
            )
            elapsed_ms = round((time.perf_counter() - started) * 1000.0, 3)
            return LLMResponse(
                content=content,
                model=self.active_model,
                provider="mock",
                mock=True,
                fixture_id=fixture_id,
                prompt_tokens=0,
                completion_tokens=0,
                cost_usd=0.0,
                latency_ms=elapsed_ms,
            )

        self._validate_live_config()
        import litellm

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

        raw_response = await litellm.acompletion(**kwargs)
        elapsed_ms = round((time.perf_counter() - started) * 1000.0, 3)
        choice_content = str(raw_response.choices[0].message.content or "")
        usage = getattr(raw_response, "usage", None)
        prompt_tokens = int(getattr(usage, "prompt_tokens", 0) or 0)
        completion_tokens = int(getattr(usage, "completion_tokens", 0) or 0)

        try:
            computed_cost = float(litellm.completion_cost(completion_response=raw_response) or 0.0)
        except Exception:
            computed_cost = 0.0

        return LLMResponse(
            content=choice_content,
            model=self.active_model,
            provider=self._settings.llm_provider,
            mock=False,
            fixture_id=None,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            cost_usd=max(0.0, round(computed_cost, 6)),
            latency_ms=elapsed_ms,
        )
