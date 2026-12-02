"""Environment configuration for Osmosis AI Engine."""

from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed runtime settings loaded from environment variables or .env."""

    model_config = SettingsConfigDict(
        env_file=("../../.env", ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: Literal["development", "test", "staging", "production"] = Field(
        default="development",
        validation_alias="APP_ENV",
    )
    service_name: str = "osmosis-ai-engine"
    service_version: str = "0.1.0"
    cors_origins: str = Field(
        default="http://localhost:3000,http://127.0.0.1:3000",
        validation_alias="CORS_ORIGINS",
    )

    mock_ai: bool = Field(default=True, validation_alias="MOCK_AI")
    llm_provider: Literal["gemini", "ollama"] = Field(
        default="gemini",
        validation_alias="LLM_PROVIDER",
    )
    primary_model: str = Field(
        default="gemini/gemini-4-carbon",
        validation_alias="PRIMARY_MODEL",
    )
    fallback_local_model: str = Field(
        default="ollama/qwen2.5:3b-instruct-q4_K_M",
        validation_alias="FALLBACK_LOCAL_MODEL",
    )
    ollama_api_base: str = Field(
        default="http://127.0.0.1:11434",
        validation_alias="OLLAMA_API_BASE",
    )
    gemini_api_key: str = Field(default="", validation_alias="GEMINI_API_KEY")
    llm_timeout_seconds: float = Field(
        default=15.0,
        ge=0.05,
        le=120.0,
        validation_alias="LLM_TIMEOUT_SECONDS",
    )
    llm_max_retries: int = Field(default=2, ge=0, le=5, validation_alias="LLM_MAX_RETRIES")
    enable_provider_fallback: bool = Field(
        default=True,
        validation_alias="ENABLE_PROVIDER_FALLBACK",
    )
    langfuse_public_key: str = Field(default="", validation_alias="LANGFUSE_PUBLIC_KEY")
    langfuse_secret_key: str = Field(default="", validation_alias="LANGFUSE_SECRET_KEY")
    langfuse_host: str = Field(
        default="https://cloud.langfuse.com",
        validation_alias="LANGFUSE_HOST",
    )
    jwt_secret_key: str = Field(
        default="osmosis-dev-only-jwt-signing-key",
        validation_alias="JWT_SECRET_KEY",
    )
    require_auth_in_prod: bool = Field(
        default=False,
        validation_alias="REQUIRE_AUTH_IN_PROD",
    )
    rate_limit_rpm: int = Field(
        default=1200,
        ge=1,
        le=100_000,
        validation_alias="RATE_LIMIT_RPM",
    )

    database_url: str = Field(
        default="postgresql+psycopg://postgres:postgres@127.0.0.1:5432/osmosis",
        validation_alias="DATABASE_URL",
    )
    use_postgres_storage: bool = Field(
        default=False,
        validation_alias="USE_POSTGRES_STORAGE",
    )
    sqlite_db_path: str = Field(
        default=".local_osmosis.sqlite3",
        validation_alias="SQLITE_DB_PATH",
    )
    redis_url: str = Field(
        default="redis://127.0.0.1:6379/0",
        validation_alias="REDIS_URL",
    )
    use_redis_queue: bool = Field(
        default=False,
        validation_alias="USE_REDIS_QUEUE",
    )
    groq_api_key: str = Field(default="", validation_alias="GROQ_API_KEY")
    cohere_api_key: str = Field(default="", validation_alias="COHERE_API_KEY")
    tavily_api_key: str = Field(default="", validation_alias="TAVILY_API_KEY")
    ncbi_pubmed_api_key: str = Field(default="", validation_alias="NCBI_PUBMED_API_KEY")
    neo4j_uri: str = Field(default="bolt://127.0.0.1:7687", validation_alias="NEO4J_URI")
    neo4j_username: str = Field(default="neo4j", validation_alias="NEO4J_USERNAME")
    neo4j_password: str = Field(default="", validation_alias="NEO4J_PASSWORD")
    use_neo4j: bool = Field(default=False, validation_alias="USE_NEO4J")
    r2_bucket_name: str = Field(default="osmosis-artifacts", validation_alias="R2_BUCKET_NAME")

    @property
    def parsed_cors_origins(self) -> list[str]:
        """Return clean list of allowed CORS origins."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached Settings instance."""
    return Settings()
