import base64

import httpx
import pytest

from app.config import Settings
from app.services.gemini import GeminiError, GeminiService


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def raise_for_status(self):
        return None

    def json(self):
        return self.payload


class FakeClient:
    def __init__(self, payload):
        self.payload = payload
        self.request = None

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_args):
        return None

    async def post(self, url, *, headers, json):
        self.request = {"url": url, "headers": headers, "json": json}
        return FakeResponse(self.payload)


@pytest.mark.asyncio
async def test_gemini_text_passes_general_user_request_without_role_prompt(monkeypatch):
    client = FakeClient(
        {
            "status": "completed",
            "steps": [
                {
                    "type": "model_output",
                    "content": [{"type": "text", "text": "پاسخ عمومی آماده است."}],
                }
            ],
        }
    )
    monkeypatch.setattr("app.services.gemini.httpx.AsyncClient", lambda **_kwargs: client)
    service = GeminiService(
        Settings(_env_file=None, gemini_api_key="test-gemini-key-123456789012345")
    )
    question = "چرا آسمان آبی است؟"

    result = await service.generate_text(question)

    assert result == "پاسخ عمومی آماده است."
    assert client.request["url"] == GeminiService.API_URL
    assert client.request["headers"]["x-goog-api-key"] == "test-gemini-key-123456789012345"
    assert client.request["json"]["model"] == "gemini-3.8-flash"
    assert client.request["json"]["input"] == question
    assert client.request["json"]["store"] is False
    assert "test-gemini-key" not in str(client.request["json"])


@pytest.mark.asyncio
async def test_gemini_text_has_no_application_specific_prompt_length_cap(monkeypatch):
    client = FakeClient(
        {
            "status": "completed",
            "steps": [
                {
                    "type": "model_output",
                    "content": [{"type": "text", "text": "دریافت شد."}],
                }
            ],
        }
    )
    monkeypatch.setattr("app.services.gemini.httpx.AsyncClient", lambda **_kwargs: client)
    service = GeminiService(
        Settings(_env_file=None, gemini_api_key="test-gemini-key-123456789012345")
    )
    long_prompt = "سؤال طولانی " * 1500

    await service.generate_text(long_prompt)

    assert client.request["json"]["input"] == long_prompt.strip()


@pytest.mark.asyncio
async def test_gemini_image_decodes_interactions_image_output(monkeypatch):
    image_bytes = b"small-png-fixture"
    client = FakeClient(
        {
            "status": "completed",
            "steps": [
                {
                    "type": "model_output",
                    "content": [
                        {
                            "type": "image",
                            "mime_type": "image/png",
                            "data": base64.b64encode(image_bytes).decode("ascii"),
                        }
                    ],
                }
            ],
        }
    )
    monkeypatch.setattr("app.services.gemini.httpx.AsyncClient", lambda **_kwargs: client)
    service = GeminiService(
        Settings(_env_file=None, gemini_api_key="test-gemini-key-123456789012345")
    )

    result = await service.generate_image("یک تصویر ساده بساز")

    assert result.data == image_bytes
    assert result.mime_type == "image/png"
    assert client.request["json"]["model"] == "gemini-3.1-flash-lite-image"


@pytest.mark.asyncio
async def test_gemini_service_requires_an_api_key():
    service = GeminiService(Settings(_env_file=None))
    with pytest.raises(GeminiError, match="کلید Gemini تنظیم نشده"):
        await service.generate_text("سلام")


@pytest.mark.asyncio
async def test_gemini_rate_limit_has_safe_user_error(monkeypatch):
    class RateLimitedResponse:
        def raise_for_status(self):
            request = httpx.Request("POST", GeminiService.API_URL)
            response = httpx.Response(429, request=request)
            raise httpx.HTTPStatusError("rate limited", request=request, response=response)

    class RateLimitedClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def post(self, *_args, **_kwargs):
            return RateLimitedResponse()

    monkeypatch.setattr(
        "app.services.gemini.httpx.AsyncClient",
        lambda **_kwargs: RateLimitedClient(),
    )
    service = GeminiService(
        Settings(_env_file=None, gemini_api_key="test-gemini-key-123456789012345")
    )
    with pytest.raises(GeminiError, match="سهمیه"):
        await service.generate_text("سلام")


@pytest.mark.asyncio
async def test_gemini_empty_text_response_is_rejected(monkeypatch):
    client = FakeClient({"status": "completed", "steps": []})
    monkeypatch.setattr("app.services.gemini.httpx.AsyncClient", lambda **_kwargs: client)
    service = GeminiService(
        Settings(_env_file=None, gemini_api_key="test-gemini-key-123456789012345")
    )
    with pytest.raises(GeminiError, match="متنی تولید نکرد"):
        await service.generate_text("یک متن بنویس")
