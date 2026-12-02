"""FastAPI pre-production skeleton for Osmosis AI Engine (Act I)."""

from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, ConfigDict, Field

from api.auth_and_ratelimit import RateLimitMiddleware
from api.config import Settings, get_settings
from api.ingestion_routes import router as ingestion_router
from api.lifestyle_routes import router as lifestyle_router
from api.privacy_routes import router as privacy_router
from llm.adapter import AdapterConfigurationError, LLMAdapter, LLMRequest, LLMResponse

SettingsDep = Annotated[Settings, Depends(get_settings)]


class HealthResponse(BaseModel):
    """System health and adapter readiness payload (zero secrets exposed)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    status: str
    service: str
    version: str
    environment: str
    phase: str
    mock_ai: bool
    llm_provider: str
    active_model: str


class MockSmokeRequest(BaseModel):
    """Pre-production harness verification payload."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    prompt: str = Field(default="Verify Act I mock adapter pipeline", min_length=1, max_length=500)
    untrusted_sample: str | None = Field(default=None, max_length=1000)


def create_app() -> FastAPI:
    """Construct the FastAPI application skeleton."""
    settings = get_settings()
    app = FastAPI(
        title="Osmosis AI Engine",
        version=settings.service_version,
        description="Act I Pre-Production Skeleton — Knowledge-to-Lifestyle Compiler",
    )

    app.add_middleware(RateLimitMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.parsed_cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["*"],
    )

    app.include_router(lifestyle_router)
    app.include_router(ingestion_router)
    app.include_router(privacy_router)

    @app.get("/health", response_model=HealthResponse, tags=["system"])
    async def health(cfg: SettingsDep) -> HealthResponse:
        adapter = LLMAdapter(settings=cfg)
        return HealthResponse(
            status="ok",
            service=cfg.service_name,
            version=cfg.service_version,
            environment=cfg.app_env,
            phase="act-1-pre-production",
            mock_ai=cfg.mock_ai,
            llm_provider="mock" if cfg.mock_ai else cfg.llm_provider,
            active_model=adapter.active_model,
        )

    @app.post("/v1/system/mock-smoke", response_model=LLMResponse, tags=["system"])
    async def mock_smoke(
        payload: MockSmokeRequest,
        cfg: SettingsDep,
    ) -> LLMResponse:
        if not cfg.mock_ai:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="System mock-smoke endpoint is restricted to MOCK_AI=true harness runs.",
            )
        adapter = LLMAdapter(settings=cfg)
        try:
            return await adapter.complete(
                LLMRequest(
                    task_name="act1_harness_smoke",
                    system_prompt="Return deterministic harness readiness fixture.",
                    user_prompt=payload.prompt,
                    untrusted_context=payload.untrusted_sample,
                )
            )
        except AdapterConfigurationError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=str(exc),
            ) from exc

    return app


app = create_app()
