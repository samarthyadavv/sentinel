from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import field_validator


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    database_url: str = "postgresql+psycopg://sentinel:sentinel@localhost:5432/sentinel"
    redis_url: str = "redis://localhost:6379/0"
    session_secret: str
    base_url: str = "http://localhost:8000"
    environment: str = "development"
    oidc_metadata_url: str = ""
    oidc_client_id: str = ""
    oidc_client_secret: str = ""
    ai_mode: str = "mock"
    openai_api_key: str = ""
    chat_model: str = "gpt-4.1-mini"
    embedding_model: str = "text-embedding-3-small"
    max_upload_bytes: int = 2_000_000
    budget_default: int = 100_000

    @field_validator("database_url")
    @classmethod
    def normalize_database_url(cls, value):
        if value.startswith("postgres://"):
            return value.replace("postgres://", "postgresql+psycopg://", 1)
        if value.startswith("postgresql://"):
            return value.replace("postgresql://", "postgresql+psycopg://", 1)
        return value


@lru_cache
def settings():
    s = Settings()
    if len(s.session_secret) < 32 or s.session_secret.startswith("replace-"):
        raise RuntimeError("SESSION_SECRET must contain at least 32 characters")
    if s.environment == "production" and not s.base_url.startswith("https://"):
        raise RuntimeError("Production BASE_URL must use HTTPS")
    if s.environment == "production" and (
        not s.oidc_metadata_url.startswith("https://")
        or not s.oidc_client_id
        or not s.oidc_client_secret
    ):
        raise RuntimeError(
            "Production requires HTTPS OIDC discovery and client credentials"
        )
    if s.ai_mode == "openai" and not s.openai_api_key:
        raise RuntimeError("OPENAI_API_KEY is required for openai mode")
    if s.ai_mode not in ("mock", "openai"):
        raise RuntimeError("AI_MODE must be mock or openai")
    return s
