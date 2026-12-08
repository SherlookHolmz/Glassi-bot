import pytest

from app.services.studio_validation import (
    ButtonKind,
    ButtonSpec,
    GlassColor,
    ValidationError,
    build_inline_keyboard,
    decode_stored_buttons,
    decode_stored_media,
    parse_buttons_input,
    validate_telegram_html,
)


def test_validate_telegram_html_escapes_bare_entities_and_preserves_valid_tags():
    result = validate_telegram_html(
        '<b>سلام</b> & دنیا &bogus <a href="https://example.com?a=1&b=2">کلیک</a> '
        "<blockquote expandable>نقل</blockquote>"
    )
    assert result.html == (
        '<b>سلام</b> &amp; دنیا &amp;bogus <a href="https://example.com?a=1&amp;b=2">کلیک</a> '
        "<blockquote expandable>نقل</blockquote>"
    )
    assert result.utf16_length > 0


def test_validate_telegram_html_preserves_bare_ampersands():
    for raw in ("R&D team", "Q&A session", "AT&T", "H&M!"):
        result = validate_telegram_html(raw)
        assert result.plain_text == raw
        assert result.html == raw.replace("&", "&amp;")


def test_validate_telegram_html_decodes_and_reescapes_real_entities():
    result = validate_telegram_html("Fish &amp; chips")
    assert result.plain_text == "Fish & chips"
    assert result.html == "Fish &amp; chips"


def test_validate_telegram_html_measures_utf16_for_astral_emoji():
    result = validate_telegram_html("🔥" * 512, is_caption=True)
    assert result.utf16_length == 1024
    with pytest.raises(ValidationError, match="1024"):
        validate_telegram_html("🔥" * 513, is_caption=True)


@pytest.mark.parametrize(
    "bad_html",
    [
        "<script>alert(1)</script>",
        "<b onclick='alert(1)'>x</b>",
        '<a href="javascript:alert(1)">bad</a>',
        '<a href="data:text/html,hi">bad</a>',
        '<a href="https://example.com"></a>',
        '<a href="https://example.com"><a href="https://a.com">nested</a></a>',
        '<span class="other">x</span>',
        '<code class="language-python">x</code>',
        "<pre><b>bad</b></pre>",
        "<code><i>bad</i></code>",
        "<tg-emoji emoji-id='abc'>x</tg-emoji>",
        "<b>unclosed",
        "<b><i>mismatch</b></i>",
        "<br/>",
        "<b>   </b>",
        "a" * 4097,
    ],
)
def test_validate_telegram_html_adversarial_rejections(bad_html):
    with pytest.raises(ValidationError):
        validate_telegram_html(bad_html)


def test_parse_buttons_input_supports_rows_types_and_tg_links():
    rows = parse_buttons_input(
        "سایت | https://example.com ;; کانال | @my_channel\n"
        "ربات | bot | mybot?start=promo | آبی\n"
        "دیپ | url | tg://resolve?domain=my_channel\n"
        "پنل | webapp | https://app.example.com | بنفش"
    )
    assert len(rows) == 4
    assert len(rows[0]) == 2
    assert rows[0][1] == ButtonSpec(
        text="کانال",
        kind=ButtonKind.CHANNEL_LINK,
        target="https://t.me/my_channel",
    )
    assert rows[1][0].kind == ButtonKind.BOT_LINK
    assert rows[1][0].color == GlassColor.BLUE
    assert rows[2][0].target == "tg://resolve?domain=my_channel"
    assert rows[3][0].kind == ButtonKind.WEBAPP
    assert rows[3][0].color == GlassColor.PURPLE


@pytest.mark.parametrize(
    "bad_buttons",
    [
        "x | javascript:alert(1)",
        "x | webapp | http://insecure.example.com",
        "x | callback | ok:1",
        "x | cb | menu:admins",
        "x | کالبک | studio:publish_exec:1:abc",
        " ;; ".join(f"b{i} | https://example.com" for i in range(9)),
    ],
)
def test_parse_buttons_input_rejects_invalid_and_disabled_callback_buttons(bad_buttons):
    with pytest.raises(ValidationError):
        parse_buttons_input(bad_buttons)


def test_callback_buttons_are_rejected_fail_closed_in_phase2():
    with pytest.raises(ValidationError, match="callback"):
        decode_stored_buttons([[{"text": "x", "kind": "callback", "target": "ok:1"}]])
    with pytest.raises(ValidationError, match="callback"):
        build_inline_keyboard([[ButtonSpec(text="x", kind=ButtonKind.CALLBACK, target="ok:1")]])


def test_build_inline_keyboard_handles_emoji_fallback_and_length_bounds():
    rows = parse_buttons_input(
        "لینک آبی | url | https://example.com | آبی\nلینک بنفش | url | https://example.org | بنفش"
    )
    fallback_markup = build_inline_keyboard(rows, allow_native_style=False)
    assert fallback_markup is not None
    assert fallback_markup.inline_keyboard[0][0].text.startswith("🔵 ")
    assert fallback_markup.inline_keyboard[1][0].text.startswith("🟣 ")
    with pytest.raises(ValidationError, match="نشان رنگ"):
        parse_buttons_input(f"{'A' * 63} | url | https://example.com | آبی")

    native_markup = build_inline_keyboard(rows, allow_native_style=True)
    assert native_markup is not None
    assert native_markup.inline_keyboard[0][0].text == "لینک آبی"
    assert native_markup.inline_keyboard[0][0].style == "primary"


def test_corrupted_db_json_decoders_fail_safely():
    with pytest.raises(ValidationError):
        decode_stored_buttons("not-a-list")
    with pytest.raises(ValidationError):
        decode_stored_buttons([[{"text": "x", "kind": "url"}]])
    with pytest.raises(ValidationError):
        decode_stored_media("not-a-list")
    with pytest.raises(ValidationError):
        decode_stored_media([{"media_type": "audio", "file_id": "123"}])
