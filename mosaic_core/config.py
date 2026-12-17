"""Application configuration loaded from environment variables with validation."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: Literal["local", "preview", "production-demo", "test"] = "local"
    app_name: str = "MOSAIC"
    api_base_url: str = "http://localhost:8000"
    web_base_url: str = "http://localhost:3000"

    database_url: str = "sqlite:///./mosaic_local.db"
    redis_url: str = "memory://local"
    object_storage_endpoint: str = "local://./.mosaic_storage"
    object_storage_bucket: str = "mosaic-artifacts"
    object_storage_access_key: str = "local_access_key"
    object_storage_secret_key: str = "local_secret_key"

    model_provider: Literal["mock", "gemini", "openai", "anthropic", "ollama"] = "mock"
    model_api_key: str = ""
    model_name: str = "mosaic-heuristic-v1"
    ollama_base_url: str = "http://localhost:11434"
    embedding_model: str = "mosaic-tfidf-dense-v1"

    max_upload_mb: int = Field(default=20, ge=1, le=200)
    max_pdf_pages: int = Field(default=50, ge=1, le=500)
    max_image_pixels: int = Field(default=40_000_000, ge=10_000)
    max_run_seconds: int = Field(default=180, ge=5, le=900)
    max_model_calls: int = Field(default=5, ge=0, le=30)
    max_tool_calls: int = Field(default=20, ge=1, le=100)
    max_retrieval_iterations: int = Field(default=3, ge=0, le=10)
    max_concurrent_runs_per_user: int = Field(default=2, ge=1, le=20)
    run_inprocess_worker: bool = False

    auth_disabled_demo_mode: bool = True
    demo_user_id: str = "00000000-0000-4000-8000-000000000001"
    api_token_secret: str = "mosaic-local-dev-secret-change-me"

    artifact_retention_days: int = Field(default=7, ge=1, le=365)
    trace_retention_days: int = Field(default=30, ge=1, le=365)

    otel_exporter_otlp_endpoint: str = ""
    langfuse_public_key: str = ""
    langfuse_secret_key: str = ""

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024

    @property
    def local_storage_dir(self) -> Path:
        raw = self.object_storage_endpoint
        if raw.startswith("local://"):
            return Path(raw[len("local://") :]).resolve()
        return Path("./.mosaic_storage").resolve()

    @model_validator(mode="after")
    def _validate_non_empty_secrets_in_prod(self) -> "Settings":
        if self.app_env == "production-demo":
            if self.api_token_secret == "mosaic-local-dev-secret-change-me":
                raise ValueError("API_TOKEN_SECRET must be overridden in production-demo")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
