from types import SimpleNamespace

from app.bot.handlers.studio import _extract_quick_links


def test_extract_quick_links_from_plain_text_and_forwarded_message():
    message = SimpleNamespace(
        text="Visit https://example.com/path and https://t.me/example.",
        caption=None,
        entities=[],
        caption_entities=[],
    )
    assert _extract_quick_links(message) == [
        "https://example.com/path",
        "https://t.me/example",
    ]


def test_extract_quick_links_from_hidden_text_link_entity():
    message = SimpleNamespace(
        text="Open this link",
        caption=None,
        entities=[SimpleNamespace(type="text_link", url="https://example.org/page")],
        caption_entities=[],
    )
    assert _extract_quick_links(message) == ["https://example.org/page"]


def test_extract_quick_links_ignores_non_http_links_and_deduplicates():
    message = SimpleNamespace(
        text="https://example.com https://example.com tg://resolve?domain=example",
        caption=None,
        entities=[],
        caption_entities=[],
    )
    assert _extract_quick_links(message) == ["https://example.com"]
