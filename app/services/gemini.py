from __future__ import annotations

import base64
import binascii
from dataclasses import dataclass

import httpx

from app.config import Settings


class GeminiError(RuntimeError):
    """A safe, user-displayable Gemini API error."""


@dataclass(frozen=True, slots=True)
class GeneratedImage:
    data: bytes
    mime_type: str


class GeminiService:
    TEXT_MODEL = "gemini-3.8-flash"
    IMAGE_MODEL = "gemini-3.1-flash-lite-image"
    API_URL = "https://generativelanguage.googleapis.com/v1beta/interactions"

    def __init__(self, settings: Settings) -> None:
        self._api_key = (
            settings.gemini_api_key.get_secret_value().strip()
            if settings.gemini_api_key
            else ""
        )

    @property
    def is_configured(self) -> bool:
        return bool(self._api_key)

    async def _generate(self, model: str, prompt: str) -> dict:
        if not self._api_key:
            raise GeminiError(
                "کلید Gemini تنظیم نشده است. نصب‌کننده را دوباره اجرا کن یا "
                "GEMINI_API_KEY را در تنظیمات سرور قرار بده."
            )
        if not prompt.strip() or len(prompt) > 12000:
            raise GeminiError("دستور باید بین ۱ تا ۱۲۰۰۰ کاراکتر باشد.")
        payload = {"model": model, "input": prompt.strip(), "store": False}
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(120.0, connect=15.0)) as client:
                response = await client.post(
                    self.API_URL,
                    headers={"x-goog-api-key": self._api_key},
                    json=payload,
                )
                response.raise_for_status()
                result = response.json()
        except httpx.HTTPStatusError as exc:
            status = exc.response.status_code
            if status in {400, 401, 403}:
                raise GeminiError(
                    "Gemini درخواست را نپذیرفت؛ اعتبار کلید API و دسترسی مدل را بررسی کن."
                ) from exc
            if status == 429:
                raise GeminiError(
                    "سهمیه یا محدودیت درخواست Gemini تمام شده است؛ بعداً تلاش کن."
                ) from exc
            raise GeminiError(f"ارتباط با Gemini ناموفق بود (HTTP {status}).") from exc
        except (httpx.HTTPError, ValueError) as exc:
            raise GeminiError("ارتباط با سرویس Gemini برقرار نشد؛ دوباره تلاش کن.") from exc
        if not isinstance(result, dict):
            raise GeminiError("پاسخ Gemini قابل خواندن نیست.")
        if result.get("status") == "failed":
            raise GeminiError("Gemini نتوانست این درخواست را انجام دهد.")
        return result

    @staticmethod
    def _model_output_parts(result: dict) -> list[dict]:
        parts: list[dict] = []
        steps = result.get("steps")
        if not isinstance(steps, list):
            return parts
        for step in steps:
            if not isinstance(step, dict) or step.get("type") != "model_output":
                continue
            content = step.get("content")
            if isinstance(content, list):
                parts.extend(part for part in content if isinstance(part, dict))
        return parts

    async def generate_text(self, instruction: str, *, existing_text: str | None = None) -> str:
        context = (
            f"متن فعلی پیش‌نویس:\n{existing_text}\n\n"
            if existing_text and existing_text.strip()
            else ""
        )
        prompt = (
            "تو دستیار تولید محتوای فارسی برای کانال تلگرام هستی. "
            "بر اساس دستور کاربر، متن نهایی پیام را بنویس یا متن موجود را اصلاح کن. "
            "فقط متن نهایی را برگردان؛ توضیح اضافه، Markdown code fence یا مقدمه نده. "
            "اگر کاربر زبان دیگری خواست، همان زبان را استفاده کن.\n\n"
            f"{context}دستور کاربر:\n{instruction}"
        )
        result = await self._generate(self.TEXT_MODEL, prompt)
        text = "\n".join(
            part["text"]
            for part in self._model_output_parts(result)
            if part.get("type") == "text" and isinstance(part.get("text"), str)
        ).strip()
        if not text:
            raise GeminiError("Gemini متنی تولید نکرد؛ دستور را واضح‌تر بنویس.")
        return text

    async def generate_image(self, instruction: str) -> GeneratedImage:
        prompt = (
            "Create a polished image for a Telegram channel post. "
            "Follow the user's visual brief. Do not add captions, watermarks, "
            "logos, or readable text unless explicitly requested.\n\n"
            f"Visual brief:\n{instruction}"
        )
        result = await self._generate(self.IMAGE_MODEL, prompt)
        for part in self._model_output_parts(result):
            if part.get("type") != "image":
                continue
            encoded = part.get("data")
            mime_type = part.get("mime_type") or "image/png"
            if not isinstance(encoded, str) or not mime_type.startswith("image/"):
                continue
            try:
                data = base64.b64decode(encoded, validate=True)
            except (ValueError, binascii.Error) as exc:
                raise GeminiError("فایل تصویری تولیدشده قابل خواندن نیست.") from exc
            if not data or len(data) > 10 * 1024 * 1024:
                raise GeminiError("حجم تصویر تولیدشده نامعتبر یا بیش از حد مجاز تلگرام است.")
            return GeneratedImage(data=data, mime_type=mime_type)
        raise GeminiError("Gemini تصویری برنگرداند؛ دوباره با توضیح دقیق‌تر تلاش کن.")
