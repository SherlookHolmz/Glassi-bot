from datetime import datetime
from types import SimpleNamespace

import pytest
from aiogram.enums import ChatMemberStatus, ChatType
from aiogram.types import Chat, Message, User

from app.bot.handlers import admins, destinations, membership, start
from app.bot.keyboards.destinations import destination_list, destination_selector
from app.db.models import UserRole
from app.services.destinations import DestinationError, DestinationInfo
from app.services.users import UserIdentity


OWNER = UserIdentity(
    id=1,
    telegram_user_id=101,
    role=UserRole.OWNER,
    username="owner",
    first_name="Owner",
    last_name=None,
)
ADMIN = UserIdentity(
    id=2,
    telegram_user_id=202,
    role=UserRole.ADMIN,
    username="admin",
    first_name="Admin",
    last_name=None,
)


class FakeMessage:
    def __init__(self, *, bot=None):
        self.bot = bot
        self.responses = []
        self.edits = []
        self.reply_markup = None

    async def answer(self, text, **kwargs):
        self.responses.append(text)
        self.reply_markup = kwargs.get("reply_markup")
        return None

    async def edit_text(self, text, **kwargs):
        self.edits.append(text)
        self.reply_markup = kwargs.get("reply_markup")
        return None


class FakeCallback:
    def __init__(self, *, data=None, message=None, bot=None):
        self.data = data
        self.message = message or FakeMessage()
        self.bot = bot
        self.answers = []

    async def answer(self, text=None, **kwargs):
        self.answers.append((text, kwargs))


class FakeDestinationService:
    def __init__(self, items=None, add_result=None, toggle_result=None, add_error=None):
        self.items = list(items or [])
        self.add_result = add_result
        self.toggle_result = toggle_result
        self.add_error = add_error
        self.add_calls = []
        self.toggle_calls = []

    async def list_destinations(self):
        return list(self.items)

    async def add_chat(self, bot, **kwargs):
        self.add_calls.append((bot, kwargs))
        if self.add_error:
            raise self.add_error
        return self.add_result

    async def set_active(self, destination_id, *, active, bot=None):
        self.toggle_calls.append((destination_id, active, bot))
        return self.toggle_result


class FakeUserService:
    def __init__(self, admins_list=None, *, add_result=True, remove_result=True, error=None):
        self.admins_list = list(admins_list or [])
        self.add_result = add_result
        self.remove_result = remove_result
        self.error = error
        self.add_calls = []
        self.remove_calls = []

    async def list_admins(self):
        return list(self.admins_list)

    async def add_admin(self, user_id, *, added_by_user_id):
        self.add_calls.append((user_id, added_by_user_id))
        if self.error:
            raise self.error
        return self.add_result

    async def remove_admin(self, user_id):
        self.remove_calls.append(user_id)
        if self.error:
            raise self.error
        return self.remove_result


def make_destination(destination_id=1, *, active=True, title="News", chat_type="channel"):
    return DestinationInfo(
        id=destination_id,
        chat_id=-100123456,
        message_thread_id=None,
        chat_type=chat_type,
        title=title,
        username="news_channel",
        is_forum=False,
        is_active=active,
    )


def make_message():
    return Message.model_construct(
        message_id=1,
        date=datetime.now(),
        chat=Chat(id=101, type=ChatType.PRIVATE),
        from_user=User(id=101, is_bot=False, first_name="Owner"),
    )


@pytest.mark.asyncio
async def test_start_handler_builds_owner_welcome_and_keyboard():
    message = FakeMessage()
    await start.start_handler(message, OWNER)
    assert "Glassi Bot" in message.responses[0]
    assert "<b>Glassi Bot</b>" in message.responses[0]
    assert message.reply_markup is not None


@pytest.mark.asyncio
async def test_welcome_html_escapes_user_supplied_name():
    actor = UserIdentity(
        id=1,
        telegram_user_id=101,
        role=UserRole.OWNER,
        username=None,
        first_name="<script>alert(1)</script>",
        last_name=None,
    )
    text = start.welcome_text(actor)
    assert "<script>" not in text
    assert "&lt;script&gt;" in text


@pytest.mark.asyncio
async def test_help_text_is_role_aware():
    assert "/admin_add USER_ID" in start.help_text(OWNER)
    assert "/admin_add USER_ID" not in start.help_text(ADMIN)


@pytest.mark.asyncio
async def test_help_message_and_help_callback_reply():
    message = FakeMessage()
    await start.help_message_handler(message, OWNER)
    assert "/admins" in message.responses[0]

    callback_message = FakeMessage()
    callback = FakeCallback(data="menu:help", message=callback_message)
    await start.help_callback_handler(callback, ADMIN)
    assert callback.answers[0][0] is None
    assert "/admins" not in callback_message.responses[0]


@pytest.mark.asyncio
async def test_home_callback_edits_existing_menu_message():
    message = FakeMessage()
    callback = FakeCallback(data="menu:home", message=message)
    await start.home_callback(callback, OWNER)
    assert callback.answers
    assert "Glassi Bot" in message.edits[0]


def test_main_menu_hides_admin_management_from_admins():
    owner_menu = start.main_menu(OWNER)
    admin_menu = start.main_menu(ADMIN)
    owner_callbacks = {button.callback_data for row in owner_menu.inline_keyboard for button in row}
    admin_callbacks = {button.callback_data for row in admin_menu.inline_keyboard for button in row}
    assert owner_callbacks == admin_callbacks
    assert "menu:more" in owner_callbacks
    owner_more = start.more_menu(OWNER)
    admin_more = start.more_menu(ADMIN)
    owner_more_callbacks = {
        button.callback_data for row in owner_more.inline_keyboard for button in row
    }
    admin_more_callbacks = {
        button.callback_data for row in admin_more.inline_keyboard for button in row
    }
    assert "menu:admins" in owner_more_callbacks
    assert "menu:admins" not in admin_more_callbacks


@pytest.mark.asyncio
async def test_more_menu_callback_shows_grouped_settings():
    message = FakeMessage()
    callback = FakeCallback(data="menu:more", message=message)
    await start.more_callback_handler(callback, OWNER)
    assert "تنظیمات و راهنما" in message.edits[0]
    markup = message.edits[0][1]["reply_markup"]
    callbacks = {
        button.callback_data for row in markup.inline_keyboard for button in row
    }
    assert "menu:language" in callbacks
    assert "menu:help" in callbacks
    assert "menu:admins" in callbacks


def test_destination_selector_and_list_keyboards():
    selector = destination_selector()
    assert selector.keyboard[0][0].request_chat.chat_is_channel is True
    assert selector.keyboard[1][0].request_chat.chat_is_channel is False

    markup = destination_list([make_destination(), make_destination(2, active=False)])
    assert len(markup.inline_keyboard) == 4
    assert markup.inline_keyboard[0][0].callback_data == "destination:set-active:1:0"
    assert "🟢" in markup.inline_keyboard[0][0].text
    assert "⚪" in markup.inline_keyboard[1][0].text
    assert markup.inline_keyboard[2][0].callback_data == "menu:add_destination"


@pytest.mark.asyncio
async def test_admins_callback_renders_html_escaped_names():
    user = UserIdentity(
        id=2,
        telegram_user_id=202,
        role=UserRole.ADMIN,
        username=None,
        first_name="<Admin>",
        last_name=None,
    )
    message = FakeMessage()
    callback = FakeCallback(data="menu:admins", message=message)
    await admins.admins_callback(callback, OWNER, FakeUserService([user]))
    assert "مدیران فعال" in message.edits[0]
    assert "&lt;Admin&gt;" in message.edits[0]
    assert "<Admin>" not in message.edits[0]


@pytest.mark.asyncio
async def test_admins_callback_denies_admin_role():
    callback = FakeCallback(data="menu:admins")
    await admins.admins_callback(callback, ADMIN, FakeUserService())
    assert callback.answers[0][1]["show_alert"] is True
    assert callback.message.edits == []


@pytest.mark.asyncio
async def test_admin_add_command_validates_and_grants():
    message = FakeMessage()
    service = FakeUserService()
    await admins.add_admin_command(message, SimpleNamespace(args="303"), OWNER, service)
    assert service.add_calls == [(303, OWNER.id)]
    assert "به مدیران اضافه شد" in message.responses[0]


@pytest.mark.asyncio
async def test_admin_add_command_rejects_invalid_and_out_of_range_ids():
    service = FakeUserService()
    message = FakeMessage()
    await admins.add_admin_command(message, SimpleNamespace(args="abc"), OWNER, service)
    assert "فرمت صحیح" in message.responses[-1]
    await admins.add_admin_command(
        message,
        SimpleNamespace(args="4503599627370496"),
        OWNER,
        service,
    )
    assert "محدوده معتبر" in message.responses[-1]
    assert service.add_calls == []


@pytest.mark.asyncio
async def test_admin_add_command_denies_non_owner_and_reports_service_error():
    message = FakeMessage()
    service = FakeUserService()
    await admins.add_admin_command(message, SimpleNamespace(args="303"), ADMIN, service)
    assert "فقط مالک" in message.responses[-1]
    assert service.add_calls == []

    failing = FakeUserService(error=ValueError("cannot add owner"))
    await admins.add_admin_command(message, SimpleNamespace(args="101"), OWNER, failing)
    assert "cannot add owner" in message.responses[-1]


@pytest.mark.asyncio
async def test_admin_remove_command_soft_revokes_and_validates():
    message = FakeMessage()
    service = FakeUserService(remove_result=True)
    await admins.remove_admin_command(message, SimpleNamespace(args="303"), OWNER, service)
    assert service.remove_calls == [303]
    assert "غیرفعال شد" in message.responses[-1]

    await admins.remove_admin_command(message, SimpleNamespace(args="abc"), OWNER, service)
    assert "فرمت صحیح" in message.responses[-1]

    await admins.remove_admin_command(message, SimpleNamespace(args="303"), ADMIN, service)
    assert "فقط مالک" in message.responses[-1]


@pytest.mark.asyncio
async def test_admin_remove_command_handles_owner_protection_and_missing_admin():
    message = FakeMessage()
    service = FakeUserService(error=ValueError("owner cannot be removed"))
    await admins.remove_admin_command(message, SimpleNamespace(args="101"), OWNER, service)
    assert "owner cannot be removed" in message.responses[-1]

    missing = FakeUserService(remove_result=False)
    await admins.remove_admin_command(message, SimpleNamespace(args="303"), OWNER, missing)
    assert "پیدا نشد" in message.responses[-1]


@pytest.mark.asyncio
async def test_admins_command_renders_for_owner_and_denies_admin(monkeypatch):
    message = make_message()
    sent = []

    async def answer(_message, text, **kwargs):
        sent.append(text)

    monkeypatch.setattr(Message, "answer", answer)
    await admins.admins_command(message, OWNER, FakeUserService())
    assert "مدیران فعال" in sent[-1]
    await admins.admins_command(message, ADMIN, FakeUserService())
    assert "فقط مالک" in sent[-1]


@pytest.mark.asyncio
async def test_destinations_command_renders_counts_and_empty_state(monkeypatch):
    message = make_message()
    sent = []

    async def answer(_message, text, **kwargs):
        sent.append((text, kwargs))

    monkeypatch.setattr(Message, "answer", answer)
    await destinations.destinations_command(message, FakeDestinationService())
    assert "هنوز مقصدی ثبت نشده" in sent[-1][0]

    items = [make_destination(), make_destination(2, active=False)]
    await destinations.destinations_command(message, FakeDestinationService(items))
    assert "فعال: 1" in sent[-1][0]
    assert sent[-1][1]["reply_markup"] is not None


@pytest.mark.asyncio
async def test_destinations_callback_edits_list():
    message = FakeMessage()
    callback = FakeCallback(data="menu:destinations", message=message)
    await destinations.destinations_callback(
        callback,
        FakeDestinationService([make_destination()]),
    )
    assert callback.answers
    assert "مقصدهای ثبت‌شده" in message.edits[0]


@pytest.mark.asyncio
async def test_add_destination_command_shows_selector_or_validates_input():
    message = FakeMessage(bot=object())
    await destinations.add_destination_command(
        message,
        SimpleNamespace(args=None),
        OWNER,
        FakeDestinationService(),
    )
    assert "انتخابگر تلگرام" in message.responses[-1]
    assert message.reply_markup is not None

    await destinations.add_destination_command(
        message,
        SimpleNamespace(args="not-a-chat"),
        OWNER,
        FakeDestinationService(),
    )
    assert "فرمت صحیح" in message.responses[-1]

    await destinations.add_destination_command(
        message,
        SimpleNamespace(args="0"),
        OWNER,
        FakeDestinationService(),
    )
    assert "شناسه چت معتبر نیست" in message.responses[-1]


@pytest.mark.asyncio
async def test_add_destination_command_registers_numeric_chat():
    bot = object()
    message = FakeMessage(bot=bot)
    item = make_destination()
    service = FakeDestinationService(add_result=item)
    await destinations.add_destination_command(
        message,
        SimpleNamespace(args="-100123456"),
        OWNER,
        service,
    )
    assert service.add_calls[0][0] is bot
    assert service.add_calls[0][1]["chat_id"] == -100123456
    assert service.add_calls[0][1]["message_thread_id"] is None
    assert "با موفقیت ثبت" in message.responses[-1]
    assert "&lt;" not in message.responses[-1]


@pytest.mark.asyncio
async def test_add_destination_failure_is_reported_and_selector_removed():
    message = FakeMessage(bot=object())
    service = FakeDestinationService(add_error=DestinationError("permission missing"))
    await destinations.add_destination_command(
        message,
        SimpleNamespace(args="-100123456"),
        OWNER,
        service,
    )
    assert "permission missing" in message.responses[-1]


@pytest.mark.asyncio
async def test_chat_shared_handler_checks_request_id_and_private_chat():
    message = FakeMessage(bot=object())
    message.chat = SimpleNamespace(type=ChatType.PRIVATE)
    message.chat_shared = SimpleNamespace(request_id=21301, chat_id=-100123456)
    service = FakeDestinationService(add_result=make_destination())
    await destinations.chat_shared_handler(message, OWNER, service)
    assert len(service.add_calls) == 1

    message.chat_shared = SimpleNamespace(request_id=999, chat_id=-100123456)
    await destinations.chat_shared_handler(message, OWNER, service)
    assert "معتبر نیست" in message.responses[-1]

    message.chat = SimpleNamespace(type=ChatType.SUPERGROUP)
    message.chat_shared = SimpleNamespace(request_id=21301, chat_id=-100123456)
    await destinations.chat_shared_handler(message, OWNER, service)
    assert len(service.add_calls) == 1


@pytest.mark.asyncio
async def test_cancel_destination_selector_hides_reply_keyboard():
    message = FakeMessage()
    await destinations.cancel_destination_selector(message)
    assert "لغو شد" in message.responses[0]
    assert message.reply_markup is not None


@pytest.mark.asyncio
async def test_destination_activation_callback_validates_payload_and_sets_state():
    callback = FakeCallback(data="destination:set-active:not-id:1")
    await destinations.toggle_destination_callback(callback, FakeDestinationService())
    assert callback.answers[-1][1]["show_alert"] is True

    callback = FakeCallback(data="destination:set-active:1:x")
    await destinations.toggle_destination_callback(callback, FakeDestinationService())
    assert callback.answers[-1][1]["show_alert"] is True

    bot = object()
    callback = FakeCallback(data="destination:set-active:1:1", bot=bot)
    service = FakeDestinationService(
        items=[make_destination(active=False)],
        toggle_result=make_destination(active=True),
    )
    await destinations.toggle_destination_callback(callback, service)
    assert callback.answers[-1][0] == "وضعیت مقصد تغییر کرد."
    assert "مقصدهای ثبت‌شده" in callback.message.edits[0]
    assert service.toggle_calls == [(1, True, bot)]

    callback = FakeCallback(data="destination:set-active:1:0")
    service = FakeDestinationService(toggle_result=make_destination(active=False))
    await destinations.toggle_destination_callback(callback, service)
    assert service.toggle_calls == [(1, False, None)]


@pytest.mark.asyncio
async def test_membership_update_synchronizes_bot_status():
    calls = []

    class Service:
        async def sync_bot_membership(self, **kwargs):
            calls.append(kwargs)
            return 2

    event = SimpleNamespace(
        new_chat_member=SimpleNamespace(
            status=ChatMemberStatus.LEFT,
            can_post_messages=None,
        ),
        chat=SimpleNamespace(id=-100123456, type=ChatType.SUPERGROUP),
    )
    await membership.bot_membership_changed(event, Service())
    assert calls[0]["chat_id"] == -100123456
    assert calls[0]["member_status"] == "left"


@pytest.mark.asyncio
async def test_add_destination_command_accepts_forum_topic_id_and_validates_it():
    bot = object()
    message = FakeMessage(bot=bot)
    service = FakeDestinationService(add_result=make_destination())

    await destinations.add_destination_command(
        message,
        SimpleNamespace(args="-100123456 55"),
        OWNER,
        service,
    )
    assert service.add_calls[0][1]["chat_id"] == -100123456
    assert service.add_calls[0][1]["message_thread_id"] == 55

    await destinations.add_destination_command(
        message,
        SimpleNamespace(args="-100123456 0"),
        OWNER,
        service,
    )
    assert "Topic باید عددی مثبت" in message.responses[-1]

    await destinations.add_destination_command(
        message,
        SimpleNamespace(args="--100123456"),
        OWNER,
        service,
    )
    assert "فرمت صحیح" in message.responses[-1]
