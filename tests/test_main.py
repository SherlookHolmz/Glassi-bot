import asyncio
import json
import sys

import pytest

from app import main as main_module
from app.config import Settings


async def _noop_async(*_args, **_kwargs):
    return None


def test_check_config_reports_only_nonsecret_metadata(monkeypatch, capsys):
    settings = Settings(
        _env_file=None,
        telegram_bot_token="local-test-token",
        owner_telegram_id=101,
        gemini_api_key="test-gemini-secret-key-value",
    )
    monkeypatch.setattr(main_module, "get_settings", lambda: settings)

    main_module.main(["--check-config"])

    output = json.loads(capsys.readouterr().out)
    assert output["status"] == "valid"
    assert output["bot_token_configured"] is True
    assert output["owner_id_configured"] is True
    assert output["gemini_configured"] is True
    assert "local-test-token" not in json.dumps(output)
    assert "test-gemini-secret-key-value" not in json.dumps(output)


@pytest.mark.asyncio
async def test_missing_bot_token_fails_before_database_initialization(monkeypatch):
    settings = Settings(_env_file=None)

    def unexpected_database(*_args, **_kwargs):
        pytest.fail("Database must not be initialized without a bot token")

    monkeypatch.setattr(main_module, "Database", unexpected_database)
    with pytest.raises(RuntimeError, match="TELEGRAM_BOT_TOKEN is missing"):
        await main_module.run_application(settings)


@pytest.mark.asyncio
async def test_application_starts_recovers_batches_before_polling_and_closes_resources(monkeypatch):
    events = []

    class FakeDatabase:
        sessions = object()

        def __init__(self, _url):
            events.append("database-created")

        async def ping(self):
            events.append("database-ping")

        async def dispose(self):
            events.append("database-disposed")

    class FakeStorage:
        def __init__(self, _sessions, *, max_data_bytes):
            events.append(("storage-created", max_data_bytes))

        async def close(self):
            events.append("storage-closed")

    class FakeSession:
        def middleware(self, middleware):
            events.append(("request-middleware-registered", type(middleware).__name__))

        async def close(self):
            events.append("bot-session-closed")

    class FakeBot:
        def __init__(self, *, token):
            assert token == "local-test-token"
            self.session = FakeSession()
            events.append("bot-created")

    class FakePublishingService:
        async def recover_interrupted_sends(self):
            events.append("publish-recovery")
            return 1

        async def recover_interrupted(self):
            return 0

        async def process_due(self, _bot):
            return 0

    class FakeDispatcher:
        def __getitem__(self, key):
            if key == "publishing_service":
                return FakePublishingService()
            if key == "scheduled_publish_service":
                return FakePublishingService()
            if key == "raffle_service":
                return FakePublishingService()
            raise KeyError(key)

        async def start_polling(self, *_args, **kwargs):
            events.append(("polling-started", kwargs["handle_signals"]))

    monkeypatch.setattr(main_module, "Database", FakeDatabase)
    monkeypatch.setattr(main_module, "SQLAlchemyFSMStorage", FakeStorage)
    monkeypatch.setattr(main_module, "Bot", FakeBot)
    monkeypatch.setattr(main_module, "build_dispatcher", lambda *_args: FakeDispatcher())
    monkeypatch.setattr(main_module, "configure_logging", lambda _level: None)
    monkeypatch.setattr(main_module, "ensure_owner_account", _noop_async)

    settings = Settings(
        _env_file=None,
        telegram_bot_token="local-test-token",
        owner_telegram_id=101,
    )
    await main_module.run_application(settings)

    assert events.index("publish-recovery") < next(
        index
        for index, event in enumerate(events)
        if isinstance(event, tuple) and event[0] == "polling-started"
    )
    assert ("polling-started", True) in events
    assert ("request-middleware-registered", "I18nRequestMiddleware") in events
    assert events[-3:] == ["bot-session-closed", "storage-closed", "database-disposed"]


@pytest.mark.asyncio
async def test_database_is_disposed_when_initial_ping_fails(monkeypatch):
    events = []

    class FailingDatabase:
        def __init__(self, _url):
            pass

        async def ping(self):
            raise RuntimeError("database unavailable")

        async def dispose(self):
            events.append("disposed")

    monkeypatch.setattr(main_module, "Database", FailingDatabase)
    monkeypatch.setattr(main_module, "configure_logging", lambda _level: None)
    settings = Settings(
        _env_file=None,
        telegram_bot_token="local-test-token",
        owner_telegram_id=101,
    )

    with pytest.raises(RuntimeError, match="database unavailable"):
        await main_module.run_application(settings)
    assert events == ["disposed"]


def test_main_without_check_config_delegates_to_asyncio_run(monkeypatch):
    settings = Settings(
        _env_file=None,
        telegram_bot_token="local-test-token",
        owner_telegram_id=101,
    )
    calls = []

    monkeypatch.setattr(main_module, "get_settings", lambda: settings)

    def fake_run(coroutine):
        calls.append(coroutine)
        coroutine.close()

    monkeypatch.setattr(main_module.asyncio, "run", fake_run)
    main_module.main([])

    assert len(calls) == 1


@pytest.mark.asyncio
async def test_embedded_web_server_is_the_single_process_signal_owner(monkeypatch):
    events = []

    class FakeDatabase:
        sessions = object()

        def __init__(self, _url):
            events.append("database-created")

        async def ping(self):
            events.append("database-ping")

        async def dispose(self):
            events.append("database-disposed")

    class FakeStorage:
        def __init__(self, _sessions, *, max_data_bytes):
            events.append(("storage-created", max_data_bytes))

        async def close(self):
            events.append("storage-closed")

    class FakeSession:
        def middleware(self, middleware):
            events.append(("request-middleware-registered", type(middleware).__name__))

        async def close(self):
            events.append("bot-session-closed")

    class FakeBot:
        def __init__(self, *, token):
            assert token == "local-test-token"
            self.session = FakeSession()

    class FakePublishingService:
        async def recover_interrupted_sends(self):
            events.append("publish-recovery")
            return 0

        async def recover_interrupted(self):
            return 0

        async def process_due(self, _bot):
            return 0

    class FakeDispatcher:
        def __init__(self):
            self.stop_event = asyncio.Event()

        def __getitem__(self, key):
            if key in {
                "publishing_service",
                "scheduled_publish_service",
                "raffle_service",
            }:
                return FakePublishingService()
            raise KeyError(key)

        async def start_polling(self, *_args, **kwargs):
            events.append(("handle_signals", kwargs["handle_signals"]))
            await self.stop_event.wait()

        async def stop_polling(self):
            self.stop_event.set()

    class FakeUvicornConfig:
        def __init__(self, *_args, **_kwargs):
            pass

    class FakeUvicornServer:
        def __init__(self, _config):
            self.should_exit = False

        async def serve(self):
            events.append("web-server-started")

    class FakeUvicorn:
        Config = FakeUvicornConfig
        Server = FakeUvicornServer

    dispatcher = FakeDispatcher()
    monkeypatch.setitem(sys.modules, "uvicorn", FakeUvicorn)
    monkeypatch.setattr(main_module, "Database", FakeDatabase)
    monkeypatch.setattr(main_module, "SQLAlchemyFSMStorage", FakeStorage)
    monkeypatch.setattr(main_module, "Bot", FakeBot)
    monkeypatch.setattr(main_module, "build_dispatcher", lambda *_args: dispatcher)
    monkeypatch.setattr(main_module, "configure_logging", lambda _level: None)
    monkeypatch.setattr(main_module, "ensure_owner_account", _noop_async)

    settings = Settings(
        _env_file=None,
        telegram_bot_token="local-test-token",
        owner_telegram_id=101,
        web_enabled=True,
    )
    await main_module.run_application(settings)

    assert "web-server-started" in events
    assert "publish-recovery" in events
    assert ("handle_signals", False) in events
    assert ("request-middleware-registered", "I18nRequestMiddleware") in events
    assert events[-3:] == ["bot-session-closed", "storage-closed", "database-disposed"]


@pytest.mark.asyncio
async def test_database_and_storage_close_even_when_bot_session_close_fails(monkeypatch):
    events = []

    class FakeDatabase:
        sessions = object()

        def __init__(self, _url):
            pass

        async def ping(self):
            pass

        async def dispose(self):
            events.append("database-disposed")

    class FakeStorage:
        def __init__(self, _sessions, *, max_data_bytes):
            pass

        async def close(self):
            events.append("storage-closed")

    class BrokenSession:
        def middleware(self, middleware):
            events.append(("request-middleware-registered", type(middleware).__name__))

        async def close(self):
            events.append("bot-session-close-failed")
            raise RuntimeError("simulated close failure")

    class FakeBot:
        def __init__(self, *, token):
            self.session = BrokenSession()

    class FakePublishingService:
        async def recover_interrupted_sends(self):
            return 0

        async def recover_interrupted(self):
            return 0

        async def process_due(self, _bot):
            return 0

    class FakeDispatcher:
        def __getitem__(self, key):
            if key in {
                "publishing_service",
                "scheduled_publish_service",
                "raffle_service",
            }:
                return FakePublishingService()
            raise KeyError(key)

        async def start_polling(self, *_args, **_kwargs):
            return None

    monkeypatch.setattr(main_module, "Database", FakeDatabase)
    monkeypatch.setattr(main_module, "SQLAlchemyFSMStorage", FakeStorage)
    monkeypatch.setattr(main_module, "Bot", FakeBot)
    monkeypatch.setattr(main_module, "build_dispatcher", lambda *_args: FakeDispatcher())
    monkeypatch.setattr(main_module, "configure_logging", lambda _level: None)
    monkeypatch.setattr(main_module, "ensure_owner_account", _noop_async)

    settings = Settings(
        _env_file=None,
        telegram_bot_token="local-test-token",
        owner_telegram_id=101,
    )
    with pytest.raises(RuntimeError, match="simulated close failure"):
        await main_module.run_application(settings)

    assert events == [
        ("request-middleware-registered", "I18nRequestMiddleware"),
        "bot-session-close-failed",
        "storage-closed",
        "database-disposed",
    ]
