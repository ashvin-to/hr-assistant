"""Environment-based settings.

Fail-fast on a missing/short JWT secret: the app must never silently fall back
to a guessable signing key. Tests set JWT_SECRET before importing the app.
"""

from functools import lru_cache
from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    jwt_secret: str = Field(default="", alias="JWT_SECRET")
    # Absolute default (backend/acme_hr.db) so the DB location never depends
    # on the process working directory. DATABASE_URL env still overrides.
    database_url: str = Field(
        default_factory=lambda: f"sqlite:///{Path(__file__).resolve().parents[1] / 'acme_hr.db'}",
        alias="DATABASE_URL",
    )
    cookie_secure: bool = Field(default=False, alias="COOKIE_SECURE")
    access_token_expire_minutes: int = Field(default=60, alias="ACCESS_TOKEN_EXPIRE_MINUTES")
    cors_allowed_origins: str = Field(
        default=(
            "http://localhost:5173,http://127.0.0.1:5173,"
            "http://localhost:8000,http://127.0.0.1:8000,http://testserver"
        ),
        alias="CORS_ALLOWED_ORIGINS",
    )

    @field_validator("jwt_secret")
    @classmethod
    def _jwt_secret_strength(cls, value: str) -> str:
        if len(value) < 32:
            raise ValueError(
                "JWT_SECRET must be set in the environment and at least 32 characters. "
                "Generate one with: python -c \"import secrets; print(secrets.token_urlsafe(48))\""
            )
        return value

    # --- LLM (optional). Mock by default; everything optional -----------------
    llm_provider: str = Field(default="mock", alias="LLM_PROVIDER")
    llm_model: str = Field(default="", alias="LLM_MODEL")
    # Generic/OpenAI-compatible provider (also used for local servers):
    # e.g. LLM_BASE_URL=http://127.0.0.1:11434/v1 (Ollama),
    #      http://127.0.0.1:1234/v1 (LM Studio), http://127.0.0.1:8000/v1 (vLLM),
    #      or any other OpenAI-compatible HTTPS endpoint.
    llm_base_url: str = Field(default="", alias="LLM_BASE_URL")
    llm_provider_name: str = Field(default="", alias="LLM_PROVIDER_NAME")
    llm_api_key: str = Field(default="", alias="LLM_API_KEY")
    groq_api_key: str = Field(default="", alias="GROQ_API_KEY")
    gemini_api_key: str = Field(default="", alias="GEMINI_API_KEY")
    llm_timeout_seconds: float = Field(default=10.0, gt=0, le=60, alias="LLM_TIMEOUT_SECONDS")
    llm_max_retries: int = Field(default=2, ge=0, le=5, alias="LLM_MAX_RETRIES")
    llm_backoff_base_seconds: float = Field(
        default=0.5, ge=0, le=10, alias="LLM_BACKOFF_BASE_SECONDS"
    )
    chat_rate_limit_per_minute: int = Field(
        default=60, ge=1, alias="CHAT_RATE_LIMIT_PER_MINUTE"
    )
    # Login throttling: per (IP, email) attempts and per-IP attempts.
    login_rate_limit_per_minute: int = Field(default=5, ge=1, alias="LOGIN_RATE_LIMIT_PER_MINUTE")
    login_ip_rate_limit_per_minute: int = Field(
        default=20, ge=1, alias="LOGIN_IP_RATE_LIMIT_PER_MINUTE"
    )

    @property
    def allowed_origins(self) -> frozenset[str]:
        return frozenset(
            origin.strip().rstrip("/") for origin in self.cors_allowed_origins.split(",") if origin.strip()
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
