from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from aiogram.filters.command import CommandObject

from app.bot.handlers.ai_assistant import ai_assistant_command, split_telegram_text
from app.services.gemini import GeminiError


class FakeWaitingMessage:
    def __init__(self):
        self.edited = None
        self.deleted = False

    async def edit_text(self, text):
        self.edited = text

    async def delete(self):
        self.deleted = True


class FakeMessage:
    def __init__(self):
        self.responses = []
        self.waiting = FakeWaitingMessage()

    async def answer(self, text):
        self.responses.append(text)
        return self.waiting


def command(args=None):
    return CommandObject(prefix="/", command="ai", args=args)


def test_split_telegram_text_keeps_all_text_and_respects_limit():
    source = ("پاسخ طولانی " * 1000).strip()

    chunks = split_telegram_text(source, limit=120)

    assert len(chunks) > 1
    assert all(len(chunk) <= 120 for chunk in chunks)
    assert " ".join(chunks) == source


def test_split_telegram_text_prefers_newlines_and_handles_empty_input():
    chunks = split_telegram_text("خط اول\n" + ("x" * 30) + "\nخط آخر", limit=20)

    assert chunks[0] == "خط اول"
    assert "".join(chunks[1:]).replace("\n", "") == ("x" * 30 + "خط آخر")
    assert split_telegram_text("   ") == ["پاسخی دریافت نشد."]


@pytest.mark.asyncio
async def test_ai_command_requires_a_question():
    message = FakeMessage()
    service = SimpleNamespace(is_configured=True, generate_text=AsyncMock())

    await ai_assistant_command(message, command(), service)

    assert "/ai" in message.responses[0]
    service.generate_text.assert_not_awaited()


@pytest.mark.asyncio
async def test_ai_command_reports_missing_gemini_key():
    message = FakeMessage()
    service = SimpleNamespace(is_configured=False, generate_text=AsyncMock())

    await ai_assistant_command(message, command("سلام"), service)

    assert "GEMINI_API_KEY" in message.responses[0]
    service.generate_text.assert_not_awaited()


@pytest.mark.asyncio
async def test_ai_command_sends_answer_and_deletes_waiting_message():
    message = FakeMessage()
    service = SimpleNamespace(
        is_configured=True,
        generate_text=AsyncMock(return_value="پاسخ Gemini"),
    )

    await ai_assistant_command(message, command("چرا آسمان آبی است؟"), service)

    service.generate_text.assert_awaited_once_with("چرا آسمان آبی است؟")
    assert message.waiting.deleted is True
    assert message.responses == ["⏳ در حال ارسال سؤال به Gemini...", "پاسخ Gemini"]


@pytest.mark.asyncio
async def test_ai_command_displays_gemini_errors_safely():
    message = FakeMessage()
    service = SimpleNamespace(
        is_configured=True,
        generate_text=AsyncMock(side_effect=GeminiError("خطای آزمایشی")),
    )

    await ai_assistant_command(message, command("سلام"), service)

    assert message.waiting.edited == "❌ خطای آزمایشی"
    assert message.waiting.deleted is False
