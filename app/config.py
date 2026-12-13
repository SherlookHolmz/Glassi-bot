from __future__ import annotations

from functools import lru_cache
from typing import Literal

from cryptography.fernet import Fernet
from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url


class Settings(BaseSettings):
    """Validated runtime configuration loaded from environment and `.env`."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_ignore_empty=True,
        case_sensitive=False,
        extra="ignore",
        validate_default=True,
    )

    app_env: Literal["development", "test", "staging", "production"] = "development"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    telegram_bot_token: SecretStr | None = None
    fernet_key: SecretStr | None = None
    gemini_api_key: SecretStr | None = None
    owner_telegram_id: int | None = Field(default=None, gt=0, le=4_503_599_627_370_495)
    database_url: str = "sqlite+aiosqlite:///./data/glassi.db"

    web_enabled: bool = False
    web_host: str = "127.0.0.1"
    web_port: int = Field(default=8080, ge=1, le=65535)

    max_concurrent_updates: int = Field(default=4, ge=1, le=32)
    fsm_max_data_bytes: int = Field(default=65_536, ge=1_024, le=1_048_576)
    polling_timeout: int = Field(default=20, ge=1, le=50)
    shutdown_timeout_seconds: int = Field(default=20, ge=1, le=120)

    @field_validator("database_url")
    @classmethod
    def validate_database_url(cls, value: str) -> str:
        try:
            url = make_url(value)
        except Exception as exc:
            raise ValueError("DATABASE_URL is not a valid SQLAlchemy URL") from exc
        allowed = {"sqlite+aiosqlite", "postgresql+asyncpg"}
        if url.drivername not in allowed:
            raise ValueError("DATABASE_URL must use sqlite+aiosqlite or postgresql+asyncpg")
        return value

    @model_validator(mode="after")
    def validate_production_secrets(self) -> Settings:
        if self.app_env == "production":
            token = (
                self.telegram_bot_token.get_secret_value().strip()
                if self.telegram_bot_token
                else ""
            )
            key = self.fernet_key.get_secret_value().strip() if self.fernet_key else ""
            if not token:
                raise ValueError("TELEGRAM_BOT_TOKEN is required in production")
            if self.owner_telegram_id is None:
                raise ValueError("OWNER_TELEGRAM_ID is required in production")
            if not key:
                raise ValueError("FERNET_KEY is required in production")
            try:
                Fernet(key.encode("ascii"))
            except (TypeError, ValueError, UnicodeEncodeError) as exc:
                raise ValueError("FERNET_KEY must be a valid URL-safe Fernet key") from exc
        return self

    @property
    def has_bot_token(self) -> bool:
        return bool(self.telegram_bot_token and self.telegram_bot_token.get_secret_value().strip())

    @property
    def has_owner_id(self) -> bool:
        return self.owner_telegram_id is not None

    @property
    def has_gemini_api_key(self) -> bool:
        return bool(self.gemini_api_key and self.gemini_api_key.get_secret_value().strip())


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
