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
    assert settings.has_owner_id is False
    assert settings.has_gemini_api_key is False


def test_rejects_unsupported_sync_database_driver():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, database_url="sqlite:///./data/glassi.db")


def test_owner_telegram_id_must_be_positive_and_fit_telegram_range():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, owner_telegram_id=0)
    with pytest.raises(ValidationError):
        Settings(_env_file=None, owner_telegram_id=4_503_599_627_370_496)


def test_production_requires_runtime_secrets_and_owner_id():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, app_env="production")
    with pytest.raises(ValidationError, match="OWNER_TELEGRAM_ID"):
        Settings(
            _env_file=None,
            app_env="production",
            telegram_bot_token="local-test-token",
            fernet_key=FernetCipher.generate_key(),
        )


def test_production_rejects_malformed_fernet_key():
    with pytest.raises(ValidationError, match="valid URL-safe Fernet key"):
        Settings(
            _env_file=None,
            app_env="production",
            telegram_bot_token="local-test-token",
            owner_telegram_id=101,
            fernet_key="not-a-fernet-key",
        )


def test_production_accepts_valid_runtime_configuration():
    settings = Settings(
        _env_file=None,
        app_env="production",
        telegram_bot_token="local-test-token",
        owner_telegram_id=101,
        fernet_key=FernetCipher.generate_key(),
    )
    assert settings.has_bot_token is True
    assert settings.has_owner_id is True


def test_empty_optional_environment_variables_are_treated_as_unset(monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "")
    monkeypatch.setenv("FERNET_KEY", "")
    monkeypatch.setenv("OWNER_TELEGRAM_ID", "")

    settings = Settings(_env_file=None)

    assert settings.telegram_bot_token is None
    assert settings.fernet_key is None
    assert settings.owner_telegram_id is None
    assert settings.has_bot_token is False
    assert settings.has_owner_id is False
