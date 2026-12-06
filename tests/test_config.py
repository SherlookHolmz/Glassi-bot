import pytest
from pydantic import ValidationError

from app.config import Settings
from app.core.security import FernetCipher


def test_defaults_are_lightweight_and_bot_only():
    settings = Settings(_env_file=None)
    assert settings.web_enabled is False
    assert settings.web_host == "127.0.0.1"
    assert settings.max_concurrent_updates == 4
    assert settings.database_url.startswith("sqlite+aiosqlite:///")
    assert settings.has_bot_token is False


def test_rejects_unsupported_sync_database_driver():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, database_url="sqlite:///./data/glassi.db")


def test_production_requires_runtime_secrets():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, app_env="production")


def test_production_rejects_malformed_fernet_key():
    with pytest.raises(ValidationError, match="valid URL-safe Fernet key"):
        Settings(
            _env_file=None,
            app_env="production",
            telegram_bot_token="local-test-token",
            fernet_key="not-a-fernet-key",
        )


def test_production_accepts_a_valid_fernet_key():
    settings = Settings(
        _env_file=None,
        app_env="production",
        telegram_bot_token="local-test-token",
        fernet_key=FernetCipher.generate_key(),
    )
    assert settings.has_bot_token is True
