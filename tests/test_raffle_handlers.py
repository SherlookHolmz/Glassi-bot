from types import SimpleNamespace

import pytest
from aiogram.enums import ChatMemberStatus, ChatType

from app.bot.handlers import raffles
from app.bot.states import RaffleStates


class FakeState:
    def __init__(self):
        self.state = None
        self.data = {}

    async def clear(self):
        self.state = None
        self.data.clear()

    async def set_state(self, state):
        self.state = state

    async def update_data(self, **kwargs):
        self.data.update(kwargs)

    async def get_data(self):
        return dict(self.data)


class FakeCallback:
    def __init__(self):
        self.message = FakeMessage()
        self.answers = []

    async def answer(self, *args, **kwargs):
        self.answers.append((args, kwargs))


class FakeMessage:
    def __init__(self, text=None, *, bot=None, from_user=None):
        self.text = text
        self.bot = bot
        self.from_user = from_user
        self.chat = SimpleNamespace(id=101)
        self.responses = []

    async def answer(self, text, **kwargs):
        self.responses.append((text, kwargs))

    async def edit_text(self, text, **kwargs):
        self.responses.append((text, kwargs))


class FakeBot:
    id = 9001

    def __init__(self, *, status=ChatMemberStatus.ADMINISTRATOR, can_post=True, dice_value=22):
        self.status = status
        self.can_post = can_post
        self.dice_value = dice_value
        self.sent = []

    async def get_chat(self, chat_id):
        return SimpleNamespace(
            id=-100123456789,
            type=ChatType.CHANNEL,
            title="Test channel",
            username="test_channel",
        )

    async def get_chat_member(self, chat_id, user_id):
        return SimpleNamespace(status=self.status, can_post_messages=self.can_post)

    async def get_me(self):
        return SimpleNamespace(username="test_glassi_bot")

    async def send_message(self, **kwargs):
        self.sent.append(kwargs)
        return SimpleNamespace(message_id=765)

    async def send_dice(self, *, chat_id, emoji):
        self.sent.append({"chat_id": chat_id, "emoji": emoji})
        return SimpleNamespace(dice=SimpleNamespace(value=self.dice_value))


@pytest.mark.asyncio
async def test_raffle_menu_starts_channel_admin_wizard():
    state = FakeState()
    callback = FakeCallback()
    await raffles.raffle_menu_callback(callback, state)
    assert state.state == RaffleStates.waiting_channel
    assert "ادمین" in callback.message.responses[0][0]


@pytest.mark.asyncio
async def test_channel_must_be_admin_with_post_permission():
    state = FakeState()
    await state.set_state(RaffleStates.waiting_channel)
    bot = FakeBot(status=ChatMemberStatus.MEMBER)
    message = FakeMessage("@test_channel", bot=bot)

    await raffles.receive_raffle_channel(message, state)

    assert state.state == RaffleStates.waiting_channel
    assert "ادمین" in message.responses[0][0]


@pytest.mark.asyncio
async def test_admin_channel_moves_to_prize_step():
    state = FakeState()
    message = FakeMessage("-100123456789", bot=FakeBot())

    await raffles.receive_raffle_channel(message, state)

    assert state.state == RaffleStates.waiting_prize
    assert state.data["raffle_channel_id"] == -100123456789


@pytest.mark.asyncio
async def test_prize_and_duration_create_channel_post():
    state = FakeState()
    bot = FakeBot()
    prize_message = FakeMessage("کارت هدیه", bot=bot)
    await state.update_data(
        raffle_channel_id=-100123456789,
        raffle_channel_title="Test channel",
        raffle_channel_username="test_channel",
    )
    await raffles.receive_raffle_prize(prize_message, state)
    assert state.state == RaffleStates.waiting_duration

    class FakeRaffleService:
        created = None
        post_id = None

        async def create(self, **kwargs):
            self.created = kwargs
            return 12

        async def set_post_message(self, raffle_id, message_id):
            self.post_id = (raffle_id, message_id)

        async def mark_failed(self, raffle_id):
            raise AssertionError("successful post must not be marked failed")

    service = FakeRaffleService()
    duration_message = FakeMessage("۲ روز", bot=bot)
    actor = SimpleNamespace(id=55)
    await raffles.receive_raffle_duration(duration_message, actor, state, service)

    assert service.created["created_by_user_id"] == 55
    assert service.post_id == (12, 765)
    join_url = bot.sent[0]["reply_markup"].inline_keyboard[0][0].url
    assert join_url == "https://t.me/test_glassi_bot?start=raffle_12"
    assert "پایان:" in bot.sent[0]["text"]


@pytest.mark.asyncio
async def test_deep_link_roll_records_matching_slot_result():
    bot = FakeBot(dice_value=22)
    user = SimpleNamespace(id=777, first_name="Ada", last_name="Lovelace", username="ada")
    message = FakeMessage("/start raffle_12", bot=bot, from_user=user)

    class FakeRaffleService:
        entry = None
        result = None

        async def claim_entry(self, raffle_id, **kwargs):
            self.entry = (raffle_id, kwargs)
            return True

        async def complete_entry(self, raffle_id, user_id, *, dice_value):
            self.result = (raffle_id, user_id, dice_value)

    service = FakeRaffleService()
    await raffles.raffle_deep_link_start(message, service)

    assert service.entry[0] == 12
    assert service.result == (12, 777, 22)
    assert bot.sent[0]["emoji"] == "🎰"
    assert "سه نماد یکسان" in message.responses[0][0]


@pytest.mark.asyncio
async def test_duplicate_raffle_participant_is_rejected():
    bot = FakeBot()
    user = SimpleNamespace(id=777, first_name="Ada", last_name="", username="ada")
    message = FakeMessage("/start raffle_12", bot=bot, from_user=user)

    class FakeRaffleService:
        async def claim_entry(self, *_args, **_kwargs):
            return False

    await raffles.raffle_deep_link_start(message, FakeRaffleService())
    assert "قبلاً" in message.responses[0][0]
    assert bot.sent == []
