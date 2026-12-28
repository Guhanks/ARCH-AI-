"""Settings from environment variables. Nothing secret has a usable default."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")

    environment: Literal["development", "test", "production"] = "development"
    database_url: str
    redis_url: str = "redis://redis:6379/0"
    s3_endpoint: str
    s3_access_key: str
    s3_secret_key: SecretStr
    s3_bucket: str = "aiea"
    jwt_secret: SecretStr
    token_hours: int = 12
    allow_registration: bool = False
    registrations_per_quarter_hour: int = 10  # from one address
    cors_origins: str = ""
    log_level: str = "INFO"
    max_upload_mb: int = 100
    max_pdf_pages: int = 40

    gemini_api_key: SecretStr = SecretStr("")
    gemini_design_model: str = "gemini-4-carbon"
    gemini_parse_model: str = "gemini-3.5-flash-lite"

    @property
    def ai_available(self) -> bool:
        return bool(self.gemini_api_key.get_secret_value())

    @model_validator(mode="after")
    def _strong_secret(self) -> Settings:
        secret = self.jwt_secret.get_secret_value()
        if len(secret) < 32 or secret == "change-me":
            raise ValueError("JWT_SECRET must be at least 32 random characters")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
