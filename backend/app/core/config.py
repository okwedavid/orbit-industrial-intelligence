"""Application configuration, loaded from environment variables (.env supported)."""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "ORBIT"
    environment: str = Field(default="development", description="development|test|production")
    debug: bool = False
    api_v1_prefix: str = "/api/v1"

    # --- Security -----------------------------------------------------------
    jwt_secret: str = Field(default="", description="MUST be set in production. openssl rand -hex 32")
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 12 * 60
    refresh_token_days: int = 7
    cookie_secure: bool = False
    allowed_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    rate_limit_per_minute: int = 240
    auth_rate_limit_per_minute: int = 20

    # --- Database -----------------------------------------------------------
    database_url: str = "postgresql+psycopg://orbit@127.0.0.1:5432/orbit"

    @field_validator("database_url")
    @classmethod
    def _normalise_dsn(cls, v: str) -> str:
        """Accept bare Postgres URLs from managed platforms.

        Render, Heroku and others hand out ``postgres://`` or
        ``postgresql://`` DSNs. SQLAlchemy 2 needs an explicit driver, and this
        project uses psycopg 3, so normalise to ``postgresql+psycopg://``.
        """
        if v.startswith("postgres://"):
            return "postgresql+psycopg://" + v[len("postgres://"):]
        if v.startswith("postgresql://"):
            return "postgresql+psycopg://" + v[len("postgresql://"):]
        return v
    db_pool_size: int = 5
    db_max_overflow: int = 5

    # --- Storage ------------------------------------------------------------
    storage_root: Path = Path("var/storage")
    max_upload_image_mb: int = 12
    max_upload_document_mb: int = 40

    # --- ML ----------------------------------------------------------------
    ml_artifacts_dir: Path = Path("ml/artifacts")
    vision_model_key: str = "msdd-cls-v1"
    anomaly_model_key: str = "orbit-anomaly-v1"
    anomaly_score_thresholds: str = "0.85,0.90,0.94"  # low<medium<high<critical; tuned on C-MAPSS FD001 (see ml/artifacts/anomaly/evaluation.json)

    # --- Intelligence (RAG) -------------------------------------------------
    embedding_dim: int = 768
    llm_provider: str = Field(default="extractive", description="extractive|openai")
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    assistant_top_k: int = 6
    assistant_min_similarity: float = 0.18

    # --- Demo ---------------------------------------------------------------
    demo_mode: bool = True
    seed_demo: bool = True

    # --- Observability ------------------------------------------------------
    log_level: str = "INFO"
    sentry_dsn: str = ""

    @property
    def origins(self) -> list[str]:
        return [o.strip() for o in self.allowed_origins.split(",") if o.strip()]

    def validate_for_production(self) -> None:
        if self.environment == "production":
            if not self.jwt_secret or len(self.jwt_secret) < 32:
                raise RuntimeError("JWT_SECRET must be set to a strong value (>=32 chars) in production")
            if self.jwt_secret == "dev-secret-change-me":
                raise RuntimeError("Refusing to start in production with the development JWT secret")


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    if not s.jwt_secret:
        # Development fallback only. Production startup validation rejects empty secrets.
        s.jwt_secret = os.environ.get("ORBIT_DEV_JWT_SECRET", "dev-secret-change-me")
    return s


settings = get_settings()
