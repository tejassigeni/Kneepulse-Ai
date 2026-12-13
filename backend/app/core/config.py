"""Application configuration loaded from environment variables (and the repo-root .env)."""

from functools import lru_cache
from pathlib import Path
from typing import Annotated

from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=REPO_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "KneePulse AI"
    app_env: str = "development"
    api_prefix: str = "/api/v1"
    log_level: str = "INFO"
    database_url: str = "postgresql+psycopg://kneepulse:kneepulse_dev@localhost:5432/kneepulse"
    cors_origins: Annotated[list[str], NoDecode] = ["http://localhost:5173"]

    # Sensor ingestion & request limits
    max_sample_batch_size: int = 1000
    max_request_body_bytes: int = 2 * 1024 * 1024
    supported_sensor_schema_version: str = "1.0"

    # Authentication & RBAC (Phase 7 development tokens; replace with IdP/OIDC before PHI)
    auth_secret_key: str = "dev-kneepulse-insecure-secret-change-in-prod"
    auth_token_ttl_minutes: int = 480
    auth_enforce: bool = False

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _split_origins(cls, v: object) -> object:
        if isinstance(v, str) and not v.strip().startswith("["):
            return [o.strip() for o in v.split(",") if o.strip()]
        return v


@lru_cache
def get_settings() -> Settings:
    return Settings()
