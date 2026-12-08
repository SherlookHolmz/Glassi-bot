from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from html import escape, unescape
from html.parser import HTMLParser
import re
from typing import Any
from urllib.parse import urlparse

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo

TEXT_MAX_UTF16_LEN = 4096
CAPTION_MAX_UTF16_LEN = 1024
MAX_BUTTONS_PER_ROW = 8
MAX_TOTAL_BUTTONS = 100
MAX_BUTTON_TEXT_LEN = 64
MAX_CALLBACK_DATA_BYTES = 64
MAX_ALBUM_ITEMS = 10

ALLOWED_HTML_TAGS = frozenset(
    {
        "b",
        "strong",
        "i",
        "em",
        "u",
        "ins",
        "s",
        "strike",
        "del",
        "tg-spoiler",
        "span",
        "code",
        "pre",
        "a",
        "blockquote",
        "tg-emoji",
    }
)
ALLOWED_URL_SCHEMES = frozenset({"http", "https", "tg"})
RESERVED_CALLBACK_PREFIXES = ("menu", "studio", "destination")

_LANG_CLASS_RE = re.compile(r"^language-[A-Za-z0-9_+-]{1,32}$")
_USERNAME_RE = re.compile(r"^@[A-Za-z][A-Za-z0-9_]{4,31}$")
_BOT_TARGET_RE = re.compile(
    r"^([A-Za-z][A-Za-z0-9_]{4,31})(?:\?(?:start|startgroup)=([A-Za-z0-9_-]{1,64}))?$"
)


class ValidationError(ValueError):
    """Raised when message content, buttons, media, or access checks fail."""


class ButtonKind(StrEnum):
    URL = "url"
    BOT_LINK = "bot_link"
    CHANNEL_LINK = "channel_link"
    CALLBACK = "callback"
    WEBAPP = "webapp"


class GlassColor(StrEnum):
    NONE = "none"
    BLUE = "blue"
    GREEN = "green"
    RED = "red"
    PURPLE = "purple"
    GOLD = "gold"


GLASS_COLOR_PREFIX = {
    GlassColor.NONE: "",
    GlassColor.BLUE: "🔵 ",
    GlassColor.GREEN: "🟢 ",
    GlassColor.RED: "🔴 ",
    GlassColor.PURPLE: "🟣 ",
    GlassColor.GOLD: "🟡 ",
}

# Telegram Bot API supports native button style in {"primary", "success", "danger"} only.
_NATIVE_BUTTON_STYLE = {
    GlassColor.BLUE: "primary",
    GlassColor.GREEN: "success",
    GlassColor.RED: "danger",
}

_COLOR_ALIASES = {
    "none": GlassColor.NONE,
    "بدون": GlassColor.NONE,
    "blue": GlassColor.BLUE,
    "آبی": GlassColor.BLUE,
    "green": GlassColor.GREEN,
    "سبز": GlassColor.GREEN,
    "red": GlassColor.RED,
    "قرمز": GlassColor.RED,
    "purple": GlassColor.PURPLE,
    "بنفش": GlassColor.PURPLE,
    "gold": GlassColor.GOLD,
    "طلایی": GlassColor.GOLD,
}

_KIND_ALIASES = {
    "url": ButtonKind.URL,
    "link": ButtonKind.URL,
    "لینک": ButtonKind.URL,
    "bot": ButtonKind.BOT_LINK,
    "bot_link": ButtonKind.BOT_LINK,
    "ربات": ButtonKind.BOT_LINK,
    "channel": ButtonKind.CHANNEL_LINK,
    "channel_link": ButtonKind.CHANNEL_LINK,
    "کانال": ButtonKind.CHANNEL_LINK,
    "callback": ButtonKind.CALLBACK,
    "cb": ButtonKind.CALLBACK,
    "کالبک": ButtonKind.CALLBACK,
    "webapp": ButtonKind.WEBAPP,
    "web_app": ButtonKind.WEBAPP,
    "وب‌اپ": ButtonKind.WEBAPP,
    "وباپ": ButtonKind.WEBAPP,
}


@dataclass(frozen=True, slots=True)
class SanitizedHTML:
    html: str
    plain_text: str
    utf16_length: int


@dataclass(frozen=True, slots=True)
class ButtonSpec:
    text: str
    kind: ButtonKind
    target: str
    color: GlassColor = GlassColor.NONE

    def to_dict(self) -> dict[str, str]:
        return {
            "text": self.text,
            "kind": self.kind.value,
            "target": self.target,
            "color": self.color.value,
        }

    @classmethod
    def from_dict(cls, raw: Any) -> ButtonSpec:
        if not isinstance(raw, dict):
            raise ValidationError("ساختار دکمه در پایگاه داده نامعتبر است.")
        if not {"text", "kind", "target"} <= set(raw) or set(raw) - {
            "text",
            "kind",
            "target",
            "color",
        }:
            raise ValidationError("کلیدهای ساختار دکمه ذخیره‌شده نامعتبر است.")
        if not all(isinstance(raw.get(key), str) for key in ("text", "kind", "target")):
            raise ValidationError("نوع فیلدهای دکمه ذخیره‌شده نامعتبر است.")
        color_value = raw.get("color", GlassColor.NONE.value)
        if not isinstance(color_value, str):
            raise ValidationError("نوع رنگ دکمه ذخیره‌شده نامعتبر است.")
        try:
            text = raw["text"].strip()
            kind = ButtonKind(raw["kind"])
            target = raw["target"]
            color = GlassColor(color_value)
        except (ValueError, TypeError) as exc:
            raise ValidationError("داده دکمه ذخیره‌شده خراب یا نامعتبر است.") from exc
        effective_text = text
        prefix = GLASS_COLOR_PREFIX[color]
        if prefix and not text.startswith(prefix):
            effective_text = f"{prefix}{text}"
        if not text or len(effective_text) > MAX_BUTTON_TEXT_LEN:
            raise ValidationError("متن دکمه ذخیره‌شده پس از اعمال نشان رنگ از حد مجاز بیشتر است.")
        normalized_target = _normalize_target(kind, target)
        return cls(text=text, kind=kind, target=normalized_target, color=color)


@dataclass(frozen=True, slots=True)
class MediaItemSpec:
    media_type: str  # "photo" | "video" | "document"
    file_id: str
    file_unique_id: str | None = None

    def to_dict(self) -> dict[str, str]:
        payload = {"media_type": self.media_type, "file_id": self.file_id}
        if self.file_unique_id:
            payload["file_unique_id"] = self.file_unique_id
        return payload

    @classmethod
    def from_dict(cls, raw: Any) -> MediaItemSpec:
        if not isinstance(raw, dict):
            raise ValidationError("ساختار رسانه در پایگاه داده نامعتبر است.")
        if set(raw) - {"media_type", "file_id", "file_unique_id"}:
            raise ValidationError("کلیدهای ساختار رسانه ذخیره‌شده نامعتبر است.")
        media_type = raw.get("media_type")
        file_id = raw.get("file_id")
        file_unique_id = raw.get("file_unique_id")
        if not isinstance(media_type, str) or media_type not in {"photo", "video", "document"}:
            raise ValidationError("نوع رسانه ذخیره‌شده نامعتبر است.")
        if not isinstance(file_id, str) or not file_id.strip():
            raise ValidationError("شناسه رسانه ذخیره‌شده نامعتبر است.")
        if file_unique_id is not None and not isinstance(file_unique_id, str):
            raise ValidationError("شناسه یکتای رسانه نامعتبر است.")
        return cls(
            media_type=media_type,
            file_id=file_id.strip(),
            file_unique_id=file_unique_id,
        )


def supports_native_button_style() -> bool:
    fields = getattr(InlineKeyboardButton, "model_fields", {})
    return "style" in fields


def _validate_link_url(raw_url: str, *, schemes: frozenset[str] = ALLOWED_URL_SCHEMES) -> str:
    url = raw_url.strip()
    if not url or any(ch.isspace() for ch in url):
        raise ValidationError("آدرس لینک نامعتبر است یا فاصله اضافی دارد.")
    try:
        parsed = urlparse(url)
    except ValueError as exc:
        raise ValidationError("ساختار آدرس لینک نامعتبر است.") from exc
    scheme = parsed.scheme.lower()
    if scheme not in schemes:
        raise ValidationError(f"پروتکل لینک مجاز نیست: {scheme or 'نامشخص'}")
    if scheme in {"http", "https"}:
        if not parsed.hostname:
            raise ValidationError("آدرس لینک باید میزبان معتبر داشته باشد.")
        if parsed.username is not None or parsed.password is not None:
            raise ValidationError("آدرس لینک نباید شامل نام کاربری یا گذرواژه باشد.")
        try:
            port = parsed.port
        except ValueError as exc:
            raise ValidationError("شماره پورت در آدرس لینک نامعتبر است.") from exc
        if port is not None and not 0 <= port <= 65535:
            raise ValidationError("شماره پورت در آدرس لینک نامعتبر است.")
    if scheme == "tg" and not (parsed.netloc or parsed.path):
        raise ValidationError("لینک tg:// ناقص است.")
    return url


class _TelegramHTMLSanitizer(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.out: list[str] = []
        self.plain: list[str] = []
        self.stack: list[str] = []
        self._a_has_text: list[bool] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag = tag.lower()
        if tag not in ALLOWED_HTML_TAGS:
            raise ValidationError(
                f"تگ HTML «<{tag}>» در تلگرام مجاز نیست. "
                "تگ‌های مجاز: b, i, u, s, code, pre, a, blockquote, tg-spoiler, tg-emoji"
            )
        if "code" in self.stack:
            raise ValidationError("تگ تودرتو داخل <code> مجاز نیست.")
        if "pre" in self.stack and tag != "code":
            raise ValidationError("داخل <pre> فقط تگ مستقیم <code> مجاز است.")

        names = [name.lower() for name, _ in attrs]
        if len(names) != len(set(names)):
            raise ValidationError(f"ویژگی تکراری در تگ <{tag}> مجاز نیست.")
        attr_map = {name.lower(): value for name, value in attrs}
        rendered_attrs = ""

        if tag == "a":
            if "a" in self.stack:
                raise ValidationError("لینک تودرتو (<a> داخل <a>) مجاز نیست.")
            if set(attr_map) != {"href"}:
                raise ValidationError("تگ <a> فقط و فقط ویژگی href می‌پذیرد.")
            href = attr_map["href"]
            if not isinstance(href, str) or not href.strip():
                raise ValidationError("تگ <a> باید ویژگی href معتبر داشته باشد.")
            clean_href = _validate_link_url(href)
            rendered_attrs = f' href="{escape(clean_href, quote=True)}"'
            self._a_has_text.append(False)
        elif tag == "span":
            if set(attr_map) != {"class"} or (attr_map.get("class") or "").strip() != "tg-spoiler":
                raise ValidationError('تگ <span> فقط با class="tg-spoiler" مجاز است.')
            rendered_attrs = ' class="tg-spoiler"'
        elif tag == "code":
            if set(attr_map) - {"class"}:
                raise ValidationError("تگ <code> ویژگی ناشناخته نمی‌پذیرد.")
            cls = attr_map.get("class")
            if cls is not None:
                cls = cls.strip()
                if "pre" not in self.stack or not _LANG_CLASS_RE.fullmatch(cls):
                    raise ValidationError(
                        "class تگ <code> فقط به شکل language-... داخل <pre> مجاز است."
                    )
                rendered_attrs = f' class="{cls}"'
        elif tag == "blockquote":
            if set(attr_map) - {"expandable"}:
                raise ValidationError("تگ <blockquote> فقط ویژگی اختیاری expandable می‌پذیرد.")
            if "expandable" in attr_map:
                if attr_map["expandable"] not in (None, "", "expandable"):
                    raise ValidationError("مقدار ویژگی expandable در blockquote نامعتبر است.")
                rendered_attrs = " expandable"
        elif tag == "tg-emoji":
            if set(attr_map) != {"emoji-id"}:
                raise ValidationError("تگ <tg-emoji> فقط ویژگی emoji-id می‌پذیرد.")
            emoji_id = (attr_map.get("emoji-id") or "").strip()
            if not emoji_id.isdecimal():
                raise ValidationError("تگ <tg-emoji> باید emoji-id عددی معتبر داشته باشد.")
            rendered_attrs = f' emoji-id="{emoji_id}"'
        elif attr_map:
            raise ValidationError(f"تگ <{tag}> ویژگی اضافی نمی‌پذیرد.")

        self.stack.append(tag)
        self.out.append(f"<{tag}{rendered_attrs}>")

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        raise ValidationError(f"تگ خودبسته <{tag}/> در HTML تلگرام پشتیبانی نمی‌شود.")

    def handle_comment(self, data: str) -> None:
        raise ValidationError("کامنت HTML در متن پیام مجاز نیست.")

    def handle_decl(self, decl: str) -> None:
        raise ValidationError("اعلان HTML در متن پیام مجاز نیست.")

    def unknown_decl(self, data: str) -> None:
        raise ValidationError("اعلان ناشناخته HTML در متن پیام مجاز نیست.")

    def handle_pi(self, data: str) -> None:
        raise ValidationError("دستور پردازشی HTML در متن پیام مجاز نیست.")

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag not in ALLOWED_HTML_TAGS:
            raise ValidationError(f"تگ پایانی غیرمجاز: </{tag}>")
        if not self.stack or self.stack[-1] != tag:
            expected = self.stack[-1] if self.stack else "هیچ تگی"
            raise ValidationError(
                f"عدم تطابق تگ HTML: </{tag}> پیدا شد ولی انتظار </{expected}> می‌رفت."
            )
        if tag == "a" and not self._a_has_text.pop():
            raise ValidationError("متن داخل تگ <a> نمی‌تواند خالی باشد.")
        self.stack.pop()
        self.out.append(f"</{tag}>")

    def _record_visible(self, text: str) -> None:
        if text.strip() and self._a_has_text:
            self._a_has_text[-1] = True
        self.plain.append(text)

    def handle_data(self, data: str) -> None:
        self.out.append(escape(data, quote=False))
        self._record_visible(data)

    def handle_entityref(self, name: str) -> None:
        raw = f"&{name};"
        decoded = unescape(raw)
        if decoded == raw:
            self.out.append(f"&amp;{name};")
            self._record_visible(raw)
        else:
            self.out.append(escape(decoded, quote=False))
            self._record_visible(decoded)

    def handle_charref(self, name: str) -> None:
        decoded = unescape(f"&#{name};")
        self.out.append(escape(decoded, quote=False))
        self._record_visible(decoded)


def validate_telegram_html(raw_html: str, *, is_caption: bool = False) -> SanitizedHTML:
    if not isinstance(raw_html, str):
        raise ValidationError("متن پیام باید رشته باشد.")
    normalized = raw_html.replace("\r\n", "\n").replace("\r", "\n").strip()
    if not normalized:
        raise ValidationError("متن پیام نمی‌تواند خالی باشد.")

    parser = _TelegramHTMLSanitizer()
    parser.feed(normalized)
    parser.close()
    if parser.stack:
        raise ValidationError(f"تگ <{parser.stack[-1]}> بسته نشده است.")

    plain_text = "".join(parser.plain)
    if not plain_text.strip():
        raise ValidationError("متن قابل نمایش پیام نمی‌تواند خالی باشد.")

    utf16_len = len(plain_text.encode("utf-16-le")) // 2
    limit = CAPTION_MAX_UTF16_LEN if is_caption else TEXT_MAX_UTF16_LEN
    if utf16_len > limit:
        raise ValidationError(
            f"طول متن ({utf16_len} کاراکتر) از سقف مجاز تلگرام ({limit}) بیشتر است."
        )

    return SanitizedHTML(
        html="".join(parser.out),
        plain_text=plain_text,
        utf16_length=utf16_len,
    )


def _normalize_target(kind: ButtonKind, raw_target: str) -> str:
    target = raw_target.strip()
    if kind == ButtonKind.CALLBACK:
        raise ValidationError(
            "دکمه‌های callback در این فاز پشتیبانی نمی‌شوند؛ "
            "از لینک (URL)، لینک ربات، لینک کانال یا WebApp استفاده کن."
        )

    if kind == ButtonKind.WEBAPP:
        return _validate_link_url(target, schemes=frozenset({"https"}))

    if kind == ButtonKind.BOT_LINK:
        if target.startswith("@"):
            if not _USERNAME_RE.match(target):
                raise ValidationError("نام کاربری ربات معتبر نیست.")
            return f"https://t.me/{target[1:]}"
        match = _BOT_TARGET_RE.fullmatch(target)
        if "://" not in target and match:
            return f"https://t.me/{target}"
        return _validate_link_url(target, schemes=frozenset({"http", "https"}))

    if kind == ButtonKind.CHANNEL_LINK:
        if target.startswith("@"):
            if not _USERNAME_RE.match(target):
                raise ValidationError("نام کاربری کانال معتبر نیست.")
            return f"https://t.me/{target[1:]}"
        return _validate_link_url(target, schemes=frozenset({"http", "https"}))

    return _validate_link_url(target, schemes=ALLOWED_URL_SCHEMES)


def _infer_kind_and_target(raw_target: str) -> tuple[ButtonKind, str]:
    target = raw_target.strip()
    if _USERNAME_RE.match(target):
        return ButtonKind.CHANNEL_LINK, f"https://t.me/{target[1:]}"
    try:
        parsed = urlparse(target)
    except ValueError as exc:
        raise ValidationError("ساختار لینک دکمه نامعتبر است.") from exc
    if parsed.scheme.lower() in {"http", "https"} and parsed.netloc.lower() in {
        "t.me",
        "telegram.me",
    }:
        if "start=" in parsed.query or "startgroup=" in parsed.query:
            return ButtonKind.BOT_LINK, target
        return ButtonKind.CHANNEL_LINK, target
    return ButtonKind.URL, _validate_link_url(target)


def parse_buttons_input(raw_text: str) -> list[list[ButtonSpec]]:
    if not isinstance(raw_text, str) or not raw_text.strip():
        raise ValidationError("ورودی دکمه‌ها خالی است.")

    rows: list[list[ButtonSpec]] = []
    total = 0
    for line_no, raw_line in enumerate(raw_text.splitlines(), start=1):
        line = raw_line.strip()
        if not line:
            continue
        row: list[ButtonSpec] = []
        for chunk in line.split(";;"):
            parts = [part.strip() for part in chunk.split("|")]
            if len(parts) not in {2, 3, 4}:
                raise ValidationError(
                    f"خط {line_no}: فرمت دکمه نامعتبر است. نمونه: متن دکمه | https://example.com"
                )
            label = parts[0]
            if not label:
                raise ValidationError(f"خط {line_no}: متن دکمه خالی است.")
            if len(label) > MAX_BUTTON_TEXT_LEN:
                raise ValidationError(f"خط {line_no}: متن دکمه بیش از ۶۴ کاراکتر است.")

            color = GlassColor.NONE
            if len(parts) == 2:
                kind, target = _infer_kind_and_target(parts[1])
            else:
                kind_key = parts[1].lower()
                if kind_key not in _KIND_ALIASES:
                    raise ValidationError(f"خط {line_no}: نوع دکمه «{parts[1]}» شناخته نشد.")
                kind = _KIND_ALIASES[kind_key]
                target = _normalize_target(kind, parts[2])
                if len(parts) == 4 and parts[3]:
                    color_key = parts[3].lower()
                    if color_key not in _COLOR_ALIASES:
                        raise ValidationError(f"خط {line_no}: رنگ «{parts[3]}» پشتیبانی نمی‌شود.")
                    color = _COLOR_ALIASES[color_key]

            prefix = GLASS_COLOR_PREFIX[color]
            rendered_label = label if not prefix or label.startswith(prefix) else f"{prefix}{label}"
            if len(rendered_label) > MAX_BUTTON_TEXT_LEN:
                raise ValidationError(
                    f"خط {line_no}: متن دکمه پس از افزودن نشان رنگ نباید از "
                    f"{MAX_BUTTON_TEXT_LEN} کاراکتر بیشتر شود."
                )

            row.append(ButtonSpec(text=label, kind=kind, target=target, color=color))
            total += 1
            if len(row) > MAX_BUTTONS_PER_ROW:
                raise ValidationError(
                    f"خط {line_no}: حداکثر {MAX_BUTTONS_PER_ROW} دکمه در هر ردیف مجاز است."
                )
            if total > MAX_TOTAL_BUTTONS:
                raise ValidationError(f"حداکثر {MAX_TOTAL_BUTTONS} دکمه برای یک پیام مجاز است.")
        rows.append(row)

    if not rows:
        raise ValidationError("حداقل یک دکمه معتبر وارد کن.")
    return rows


def decode_stored_buttons(raw_rows: Any) -> list[list[ButtonSpec]]:
    if raw_rows in (None, []):
        return []
    if not isinstance(raw_rows, list):
        raise ValidationError("ساختار ردیف دکمه‌های ذخیره‌شده نامعتبر است.")
    parsed: list[list[ButtonSpec]] = []
    total = 0
    for row in raw_rows:
        if not isinstance(row, list):
            raise ValidationError("ساختار ردیف دکمه نامعتبر است.")
        if len(row) > MAX_BUTTONS_PER_ROW:
            raise ValidationError("تعداد دکمه‌ها در یک ردیف از حد مجاز بیشتر است.")
        specs = [ButtonSpec.from_dict(item) for item in row]
        total += len(specs)
        if total > MAX_TOTAL_BUTTONS:
            raise ValidationError("تعداد کل دکمه‌ها از حد مجاز بیشتر است.")
        if specs:
            parsed.append(specs)
    return parsed


def decode_stored_media(raw_media: Any) -> list[MediaItemSpec]:
    if raw_media in (None, []):
        return []
    if not isinstance(raw_media, list) or len(raw_media) > MAX_ALBUM_ITEMS:
        raise ValidationError("ساختار رسانه‌های ذخیره‌شده نامعتبر است.")
    return [MediaItemSpec.from_dict(item) for item in raw_media]


def build_inline_keyboard(
    rows: list[list[ButtonSpec]],
    *,
    allow_native_style: bool | None = None,
) -> InlineKeyboardMarkup | None:
    if not rows:
        return None
    use_native = (
        supports_native_button_style() if allow_native_style is None else allow_native_style
    )
    keyboard: list[list[InlineKeyboardButton]] = []

    for row in rows:
        rendered_row: list[InlineKeyboardButton] = []
        for spec in row:
            if spec.kind == ButtonKind.CALLBACK:
                raise ValidationError("دکمه‌های callback در این فاز پشتیبانی نمی‌شوند.")
            kwargs: dict[str, Any] = {}
            native_style = _NATIVE_BUTTON_STYLE.get(spec.color) if use_native else None
            if native_style is not None:
                kwargs["style"] = native_style
                prefix = GLASS_COLOR_PREFIX[spec.color]
                label = (
                    spec.text[len(prefix) :]
                    if prefix and spec.text.startswith(prefix)
                    else spec.text
                )
            else:
                prefix = GLASS_COLOR_PREFIX[spec.color]
                label = (
                    spec.text
                    if not prefix or spec.text.startswith(prefix)
                    else f"{prefix}{spec.text}"
                )

            if not label or len(label) > MAX_BUTTON_TEXT_LEN:
                raise ValidationError("متن نهایی دکمه پس از اعمال رنگ از سقف ۶۴ کاراکتر بیشتر است.")
            kwargs["text"] = label
            if spec.kind in {ButtonKind.URL, ButtonKind.BOT_LINK, ButtonKind.CHANNEL_LINK}:
                kwargs["url"] = spec.target
            elif spec.kind == ButtonKind.WEBAPP:
                kwargs["web_app"] = WebAppInfo(url=spec.target)
            rendered_row.append(InlineKeyboardButton(**kwargs))
        if rendered_row:
            keyboard.append(rendered_row)

    return InlineKeyboardMarkup(inline_keyboard=keyboard) if keyboard else None
