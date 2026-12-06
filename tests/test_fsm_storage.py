import pytest
from aiogram.fsm.state import State
from aiogram.fsm.storage.base import StorageKey

from app.bot.storage import SQLAlchemyFSMStorage


@pytest.fixture
def storage(database):
    return SQLAlchemyFSMStorage(database.sessions, max_data_bytes=1024)


@pytest.fixture
def key():
    return StorageKey(
        bot_id=1001,
        chat_id=2002,
        user_id=3003,
        thread_id=44,
        business_connection_id="biz-1",
        destiny="default",
        is_guest=False,
    )


@pytest.mark.asyncio
async def test_fsm_state_and_data_survive_new_storage_instance(database, key):
    first = SQLAlchemyFSMStorage(database.sessions)
    await first.set_state(key, "MessageWizard:waiting_for_text")
    await first.set_data(key, {"draft": "سلام", "step": 2})

    second = SQLAlchemyFSMStorage(database.sessions)
    assert await second.get_state(key) == "MessageWizard:waiting_for_text"
    assert await second.get_data(key) == {"draft": "سلام", "step": 2}


@pytest.mark.asyncio
async def test_setting_state_does_not_overwrite_data(storage, key):
    await storage.set_data(key, {"draft": "keep"})
    await storage.set_state(key, "wizard:one")
    assert await storage.get_data(key) == {"draft": "keep"}


@pytest.mark.asyncio
async def test_setting_data_does_not_overwrite_state(storage, key):
    await storage.set_state(key, "wizard:one")
    await storage.set_data(key, {"draft": "new"})
    assert await storage.get_state(key) == "wizard:one"


@pytest.mark.asyncio
async def test_state_object_is_supported(storage, key):
    state = State("waiting", "MessageWizard")
    await storage.set_state(key, state)
    assert await storage.get_state(key) == state.state


@pytest.mark.asyncio
async def test_clear_semantics(storage, key):
    await storage.set_state(key, "wizard:one")
    await storage.set_data(key, {"draft": "x"})
    await storage.set_state(key, None)
    await storage.set_data(key, {})
    assert await storage.get_state(key) is None
    assert await storage.get_data(key) == {}


@pytest.mark.asyncio
async def test_rejects_oversized_or_non_json_data(storage, key):
    with pytest.raises(ValueError, match="exceeds"):
        await storage.set_data(key, {"value": "x" * 2000})
    with pytest.raises(ValueError, match="JSON-serializable"):
        await storage.set_data(key, {"bad": object()})


@pytest.mark.asyncio
async def test_storage_keys_are_isolated(storage, key):
    other = StorageKey(bot_id=key.bot_id, chat_id=key.chat_id, user_id=9999)
    await storage.set_data(key, {"draft": "one"})
    assert await storage.get_data(other) == {}



@pytest.mark.asyncio
async def test_fsm_state_and_data_survive_database_engine_recreation(database, key):
    from app.db.session import Database

    database_path = database.engine.url.database
    first = SQLAlchemyFSMStorage(database.sessions)
    await first.set_state(key, "MessageWizard:after_restart")
    await first.set_data(key, {"draft": "باقی می‌ماند", "step": 3})
    await database.dispose()

    restarted_database = Database(f"sqlite+aiosqlite:///{database_path}")
    try:
        restarted_storage = SQLAlchemyFSMStorage(restarted_database.sessions)
        assert await restarted_storage.get_state(key) == "MessageWizard:after_restart"
        assert await restarted_storage.get_data(key) == {"draft": "باقی می‌ماند", "step": 3}
    finally:
        await restarted_database.dispose()
