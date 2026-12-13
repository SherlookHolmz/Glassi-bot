from __future__ import annotations

from aiogram import Router
from aiogram.filters import Command
from aiogram.filters.command import CommandObject
from aiogram.types import Message

from app.services.gemini import GeminiError, GeminiService

router = Router(name="ai_assistant")
TELEGRAM_TEXT_LIMIT = 4000


def split_telegram_text(text: str, limit: int = TELEGRAM_TEXT_LIMIT) -> list[str]:
    """Split plain text into Telegram-safe chunks without dropping content."""
    remaining = text.strip()
    chunks: list[str] = []
    while remaining:
        if len(remaining) <= limit:
            chunks.append(remaining)
            break
        split_at = remaining.rfind("\n", 0, limit + 1)
        if split_at < limit // 2:
            split_at = remaining.rfind(" ", 0, limit + 1)
        if split_at < limit // 2:
            split_at = limit
        chunks.append(remaining[:split_at].strip())
        remaining = remaining[split_at:].strip()
    return chunks or ["پاسخی دریافت نشد."]


@router.message(Command("ai"))
async def ai_assistant_command(
    message: Message,
    command: CommandObject,
    gemini_service: GeminiService,
) -> None:
    prompt = (command.args or "").strip()
    if not prompt:
        await message.answer(
            "سؤالت را بعد از دستور /ai بنویس.\nمثال: /ai چرا آسمان آبی است؟"
        )
        return
    if not gemini_service.is_configured:
        await message.answer(
            "کلید Gemini تنظیم نشده است. GEMINI_API_KEY را در تنظیمات سرور قرار بده."
        )
        return

    waiting = await message.answer("⏳ در حال ارسال سؤال به Gemini...")
    try:
        answer = await gemini_service.generate_text(prompt)
    except GeminiError as exc:
        await waiting.edit_text(f"❌ {str(exc)[:1000]}")
        return

    await waiting.delete()
    for chunk in split_telegram_text(answer):
        await message.answer(chunk)
