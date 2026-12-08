from __future__ import annotations

from datetime import UTC, datetime, timedelta
from html import escape
import re

from aiogram import F, Router
from aiogram.enums import ChatMemberStatus, ChatType
from aiogram.exceptions import TelegramAPIError
from aiogram.fsm.context import FSMContext
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

from app.bot.states import RaffleStates
from app.services.raffles import RaffleError, RaffleService
from app.services.users import UserIdentity

router = Router(name="raffles")
_DURATION_RE = re.compile(r"(\d+)\s*(دقیقه|ساعت|روز|هفته|ماه)")


def _parse_raffle_duration(raw: str) -> int | None:
    normalized = raw.translate(
        str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
    )
    matches = list(_DURATION_RE.finditer(normalized))
    if not matches or re.search(r"[^\s،,;+و]", _DURATION_RE.sub("", normalized)):
        return None
    factors = {"دقیقه": 60, "ساعت": 3600, "روز": 86400, "هفته": 604800, "ماه": 2592000}
    seconds = sum(int(match.group(1)) * factors[match.group(2)] for match in matches)
    return seconds if 60 <= seconds <= 365 * 86400 else None


@router.callback_query(F.data == "menu:raffle")
async def raffle_menu_callback(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await state.set_state(RaffleStates.waiting_channel)
    await callback.answer()
    if callback.message is not None:
        await callback.message.edit_text(
            "🎁 <b>ساخت قرعه‌کشی کانال</b>\n\n"
            "اول ربات را در کانالت ادمین کن و اجازه ارسال پیام بده.\n"
            "بعد شناسه عددی کانال یا آیدی آن مثل <code>@mychannel</code> را بفرست.",
            parse_mode="HTML",
        )


@router.message(RaffleStates.waiting_channel, F.text)
async def receive_raffle_channel(message: Message, state: FSMContext) -> None:
    raw = (message.text or "").strip()
    if not (raw.startswith("@") or raw.lstrip("-").isdigit()):
        await message.answer("آیدی کانال معتبر نیست. شناسه عددی یا @username را بفرست.")
        return
    try:
        chat = await message.bot.get_chat(int(raw) if raw.lstrip("-").isdigit() else raw)
        member = await message.bot.get_chat_member(chat.id, message.bot.id)
    except TelegramAPIError:
        await message.answer(
            "کانال پیدا نشد یا ربات به آن دسترسی ندارد. ربات را ادمین کن و دوباره آیدی را بفرست."
        )
        return
    status = str(getattr(member.status, "value", member.status))
    if (
        chat.type != ChatType.CHANNEL
        or status not in {ChatMemberStatus.ADMINISTRATOR.value, ChatMemberStatus.CREATOR.value}
        or (
            status == ChatMemberStatus.ADMINISTRATOR.value
            and not bool(getattr(member, "can_post_messages", False))
        )
    ):
        await message.answer(
            "❌ ربات هنوز ادمینِ دارای مجوز ارسال پیام نیست.\n"
            "اول ربات را در کانال ادمین کن، سپس آیدی عددی یا @username کانال را دوباره بفرست."
        )
        return
    await state.update_data(
        raffle_channel_id=chat.id,
        raffle_channel_title=chat.title or chat.username or str(chat.id),
        raffle_channel_username=chat.username,
    )
    await state.set_state(RaffleStates.waiting_prize)
    await message.answer("🎁 جایزه قرعه‌کشی چیست؟ نام یا توضیح جایزه را بفرست.")


@router.message(RaffleStates.waiting_prize, F.text)
async def receive_raffle_prize(message: Message, state: FSMContext) -> None:
    prize = (message.text or "").strip()
    if not prize or len(prize) > 500:
        await message.answer("توضیح جایزه باید بین ۱ تا ۵۰۰ کاراکتر باشد.")
        return
    await state.update_data(raffle_prize=prize)
    await state.set_state(RaffleStates.waiting_duration)
    await message.answer(
        "⏳ قرعه‌کشی چند وقت دیگر تمام شود؟\n"
        "مثال: ۲ ساعت، ۳ روز، ۱ هفته یا ۱ ماه."
    )


@router.message(RaffleStates.waiting_duration, F.text)
async def receive_raffle_duration(
    message: Message,
    actor: UserIdentity,
    state: FSMContext,
    raffle_service: RaffleService,
) -> None:
    seconds = _parse_raffle_duration(message.text or "")
    if seconds is None:
        await message.answer(
            "زمان معتبر نیست. حداقل یک دقیقه و حداکثر یک سال؛ مثال: ۲ روز ۳ ساعت."
        )
        return
    data = await state.get_data()
    channel_id = data.get("raffle_channel_id")
    prize = data.get("raffle_prize")
    if type(channel_id) is not int or not isinstance(prize, str):
        await state.clear()
        await message.answer("اطلاعات قرعه‌کشی ناقص است؛ از منوی قرعه‌کشی دوباره شروع کن.")
        return
    closes_at = datetime.now(UTC) + timedelta(seconds=seconds)
    raffle_id: int | None = None
    try:
        bot_info = await message.bot.get_me()
        if not bot_info.username:
            raise RaffleError("نام کاربری ربات قابل دریافت نیست.")
        raffle_id = await raffle_service.create(
            created_by_user_id=actor.id,
            channel_id=channel_id,
            channel_title=str(data.get("raffle_channel_title") or "Channel"),
            channel_username=data.get("raffle_channel_username"),
            prize=prize,
            closes_at=closes_at,
        )
        join_url = f"https://t.me/{bot_info.username}?start=raffle_{raffle_id}"
        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="🎰 شرکت در قرعه‌کشی", url=join_url)]
            ]
        )
        post = await message.bot.send_message(
            chat_id=channel_id,
            text=(
                "🎁 <b>قرعه‌کشی جدید!</b>\n\n"
                f"جایزه: <b>{escape(prize)}</b>\n"
                f"پایان: <code>{closes_at.strftime('%Y-%m-%d %H:%M UTC')}</code>\n\n"
                "برای شرکت، دکمه زیر را بزن و در گفت‌وگوی خصوصی ربات شروع را انتخاب کن.\n"
                "هر نفر فقط یک بار می‌تواند شانس خود را امتحان کند. عدد ۶۴ جک‌پات است."
            ),
            reply_markup=keyboard,
            parse_mode="HTML",
        )
        await raffle_service.set_post_message(raffle_id, post.message_id)
    except (RaffleError, TelegramAPIError) as exc:
        if raffle_id is not None:
            await raffle_service.mark_failed(raffle_id)
        await message.answer(f"❌ ساخت قرعه‌کشی ناموفق بود: {escape(str(exc))[:400]}")
        await state.clear()
        return
    await state.clear()
    await message.answer(
        f"✅ قرعه‌کشی #{raffle_id} در کانال منتشر شد.\n"
        f"زمان پایان: {closes_at.strftime('%Y-%m-%d %H:%M UTC')}\n"
        "ربات در پایان زمان، نتیجه را خودکار در کانال اعلام می‌کند."
    )


@router.message(F.text.regexp(r"^/start(?:@\w+)?\s+raffle_\d+$"))
async def raffle_deep_link_start(message: Message, raffle_service: RaffleService) -> None:
    match = re.fullmatch(r"/start(?:@\w+)?\s+raffle_(\d+)", message.text or "")
    if match is None or message.from_user is None:
        return
    raffle_id = int(match.group(1))
    user = message.from_user
    display_name = " ".join(part for part in (user.first_name, user.last_name) if part).strip()
    if not display_name:
        display_name = user.username or str(user.id)
    claimed = await raffle_service.claim_entry(
        raffle_id,
        telegram_user_id=user.id,
        display_name=display_name,
        username=user.username,
    )
    if not claimed:
        await message.answer("این قرعه‌کشی بسته شده یا قبلاً در آن شرکت کرده‌ای.")
        return
    try:
        dice_message = await message.bot.send_dice(chat_id=user.id, emoji="🎰")
        value = dice_message.dice.value if dice_message.dice is not None else None
        if value is None:
            raise RaffleError("نتیجه تاس از تلگرام دریافت نشد.")
        await raffle_service.complete_entry(raffle_id, user.id, dice_value=value)
    except (TelegramAPIError, RaffleError):
        await raffle_service.complete_entry(raffle_id, user.id, dice_value=None)
        await message.answer("اجرای شانس ناموفق بود. با برگزارکننده تماس بگیر.")
        return
    if value == 64:
        await message.answer(
            "🎉 جک‌پات! عدد ۶۴ آمد. نتیجه نهایی پس از پایان قرعه‌کشی در کانال اعلام می‌شود."
        )
    else:
        await message.answer(
            f"نتیجه تو: {value} از ۶۴. این بار جک‌پات نشد؛ نتیجه نهایی در کانال اعلام می‌شود."
        )
