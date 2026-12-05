import pytest
from pydantic import ValidationError

from app.config import Settings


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
