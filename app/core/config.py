"""Application settings loaded from environment variables."""

from functools import lru_cache
from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

OPENROUTER_FALLBACK_MODEL = (
    "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free"
)


class Settings(BaseSettings):
    """Runtime configuration for the whole service."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    secret_key: str
    access_token_expire_minutes: int = 60
    database_url: str = "postgresql+psycopg://app:app@db:5432/app"
    redis_url: str = "redis://redis:6379/0"

    storage_backend: str = "local"  # "local" or "s3"
    local_storage_dir: str = "/data/uploads"

    s3_endpoint_url: str = "http://minio:9000"
    s3_access_key: str = "minio"
    s3_secret_key: str = "minio12345"
    s3_bucket: str = "submissions"

    llm_provider: Literal["anthropic", "openrouter"] = "anthropic"
    anthropic_api_key: str = ""
    openrouter_api_key: SecretStr = SecretStr("")
    llm_model: str | None = None
    llm_fallback_model: str = OPENROUTER_FALLBACK_MODEL
    auto_publish_threshold: float = 0.85
    max_upload_mb: int = 20
    max_files_per_submission: int = 10
    max_active_submissions_per_user: int = 5
    llm_max_tokens: int = 8000
    llm_timeout: float = 60.0
    llm_reasoning: str = ""  # "", "off", "low", "medium", "high"

    log_level: str = "INFO"
    log_json: bool = True


@lru_cache
def get_settings() -> Settings:
    """Return a cached ``Settings`` instance."""
    return Settings()
