"""Application configuration loaded from environment variables."""

from __future__ import annotations

from pathlib import Path
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent

SUPPORTED_GEMINI_MODELS = {
    "gemini-3.5-flash-lite",
    "gemini-3.5-flash",
    "gemini-2.5-flash",
    "gemini-2.5-pro",
    "gemini-2.0-flash",
}

SUPPORTED_GROQ_MODELS = {
    "openai/gpt-oss-120b",
    "llama-3.3-70b-versatile",
    "llama-3.1-8b-instant",
}


def normalize_db_url(url: str) -> str:
    """Normalize SQLite relative paths and PostgreSQL Psycopg 3 dialect without altering credentials or SSL params."""
    stripped = url.strip()
    if not stripped:
        return stripped
    prefix = "sqlite:///./"
    if stripped.startswith(prefix):
        rel_path = stripped[len(prefix) :]
        abs_path = (BACKEND_DIR / rel_path).resolve()
        abs_path.parent.mkdir(parents=True, exist_ok=True)
        return f"sqlite:///{abs_path.as_posix()}"
    if stripped.startswith("postgres://"):
        return "postgresql+psycopg://" + stripped[len("postgres://") :]
    if stripped.startswith("postgresql://"):
        return "postgresql+psycopg://" + stripped[len("postgresql://") :]
    return stripped


class Settings(BaseSettings):
    """Typed application settings."""

    model_config = SettingsConfigDict(
        env_file=str(BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Reroute AI"
    app_env: str = "development"
    debug: bool = False
    api_v1_prefix: str = "/api/v1"

    # Database Connections (marked repr=False so credentials are never logged)
    database_url: str = Field(default="sqlite:///./data/reroute.db", repr=False)
    database_url_unpooled: str = Field(default="", repr=False)
    test_database_url: str = Field(default="", repr=False)

    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"

    # AI Provider & Orchestrator Settings
    llm_provider: str = "groq"
    llm_fallback_provider: str = "gemini"
    gemini_api_key: str = Field(default="", repr=False)
    gemini_model: str = "gemini-3.5-flash-lite"
    groq_api_key: str = Field(default="", repr=False)
    groq_model: str = "openai/gpt-oss-120b"
    max_tool_iterations: int = Field(default=8, ge=1, le=20)
    llm_timeout_seconds: float = Field(default=20.0, gt=1.0, le=120.0)
    llm_max_retries: int = Field(default=2, ge=0, le=5)
    enable_llm_fallback: bool = True

    # External Weather & Routing Provider Settings (free non-commercial endpoints, no API key required)
    open_meteo_base_url: str = "https://api.open-meteo.com/v1/forecast"
    open_meteo_timeout_seconds: float = Field(default=8.0, gt=1.0, le=30.0)
    open_meteo_forecast_horizon_days: int = Field(default=16, ge=1, le=16)
    osrm_base_url: str = "https://router.project-osrm.org"
    osrm_timeout_seconds: float = Field(default=8.0, gt=1.0, le=30.0)
    nominatim_base_url: str = "https://nominatim.openstreetmap.org/search"
    nominatim_user_agent: str = "RerouteAI/1.0 (https://github.com/reroute-ai; hackathon-demo)"
    overpass_base_url: str = "https://overpass-api.de/api/interpreter"
    overpass_timeout_seconds: float = Field(default=15.0, gt=1.0, le=30.0)
    provider_cache_ttl_seconds: int = Field(default=1800, ge=60, le=86400)
    enable_live_external_providers: bool = True

    @field_validator("database_url", "database_url_unpooled", "test_database_url", mode="after")
    @classmethod
    def normalize_database_urls(cls, v: str) -> str:
        return normalize_db_url(v)

    @field_validator("llm_provider", "llm_fallback_provider", mode="after")
    @classmethod
    def normalize_provider_name(cls, v: str) -> str:
        return v.strip().lower()

    @property
    def effective_migration_url(self) -> str:
        return self.database_url_unpooled or self.database_url

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


settings = Settings()
