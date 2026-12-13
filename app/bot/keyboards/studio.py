from __future__ import annotations

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from app.services.destinations import DestinationInfo
from app.services.studio import DraftInfo, TemplateInfo


def studio_entry_keyboard(drafts: list[DraftInfo]) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = [
        [InlineKeyboardButton(text="➕ ساخت پیام جدید", callback_data="studio:new:none")],
        [InlineKeyboardButton(text="📂 قالب‌های ذخیره‌شده من", callback_data="studio:tpl_list:0")],
    ]
    for draft in drafts[:5]:
        if draft.is_corrupt:
            rows.append(
                [
                    InlineKeyboardButton(
                        text=f"⚠️ پیش‌نویس #{draft.id} · نیازمند بررسی",
                        callback_data=f"studio:archive:{draft.id}",
                    )
                ]
            )
            continue
        badge = "✅" if draft.status.value == "published" else "📝"
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"{badge} ادامه پیام #{draft.id} · {draft.title[:28]}",
                    callback_data=f"studio:open:{draft.id}",
                )
            ]
        )
    rows.append([InlineKeyboardButton(text="⬅️ منوی اصلی", callback_data="menu:home")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def draft_editor_keyboard(draft: DraftInfo) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="✍️ ویرایش متن و عکس",
                    callback_data=f"studio:content:{draft.id}",
                )
            ],
            [
                InlineKeyboardButton(text="👁 پیش‌نمایش", callback_data=f"studio:preview:{draft.id}"),
                InlineKeyboardButton(
                    text="🚀 انتشار", callback_data=f"studio:publish_menu:{draft.id}"
                ),
            ],
            [
                InlineKeyboardButton(
                    text="⚙️ تنظیمات و امکانات بیشتر",
                    callback_data=f"studio:options:{draft.id}",
                )
            ],
            [
                InlineKeyboardButton(text="📚 پیام‌های من", callback_data="menu:studio"),
                InlineKeyboardButton(text="⬅️ منوی اصلی", callback_data="menu:home"),
            ],
        ]
    )


def draft_content_keyboard(draft_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="✍️ نوشتن یا ویرایش متن",
                    callback_data=f"studio:edit_text:{draft_id}",
                )
            ],
            [
                InlineKeyboardButton(
                    text="🖼 افزودن یا تغییر عکس",
                    callback_data=f"studio:media:{draft_id}",
                )
            ],
            [
                InlineKeyboardButton(
                    text="🔗 ساخت دکمه شیشه‌ای لینک‌دار",
                    callback_data=f"studio:buttons:{draft_id}",
                )
            ],
            [
                InlineKeyboardButton(
                    text="✨ نوشتن یا ویرایش متن با هوش مصنوعی",
                    callback_data=f"studio:ai:text:{draft_id}",
                )
            ],
            [
                InlineKeyboardButton(
                    text="🎨 ساخت عکس با هوش مصنوعی",
                    callback_data=f"studio:ai:image:{draft_id}",
                )
            ],
            [InlineKeyboardButton(text="⬅️ بازگشت", callback_data=f"studio:open:{draft_id}")],
        ]
    )


def draft_options_keyboard(draft: DraftInfo) -> InlineKeyboardMarkup:
    silent_label = "🔕 اعلان خاموش: روشن" if draft.disable_notification else "🔔 اعلان خاموش: خاموش"
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=silent_label,
                    callback_data=f"studio:opt:silent:{draft.id}",
                )
            ],
            [
                InlineKeyboardButton(
                    text="🏷 تغییر نام پیام", callback_data=f"studio:rename:{draft.id}"
                ),
                InlineKeyboardButton(
                    text="💾 ذخیره قالب", callback_data=f"studio:tpl_save:{draft.id}"
                ),
            ],
            [
                InlineKeyboardButton(
                    text="📂 استفاده از قالب من",
                    callback_data=f"studio:tpl_list:{draft.id}",
                )
            ],
            [
                InlineKeyboardButton(
                    text="🗑 حذف از پیش‌نویس‌ها",
                    callback_data=f"studio:archive:{draft.id}",
                )
            ],
            [InlineKeyboardButton(text="⬅️ بازگشت", callback_data=f"studio:open:{draft.id}")],
        ]
    )


def buttons_manager_keyboard(draft: DraftInfo) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = [
        [
            InlineKeyboardButton(
                text="✨ ساخت آسان دکمه شیشه‌ای رنگی",
                callback_data=f"studio:quick:start:colored:{draft.id}",
            )
        ],
        [
            InlineKeyboardButton(
                text="🔗 ساخت آسان دکمه لینک‌دار ساده",
                callback_data=f"studio:quick:start:plain:{draft.id}",
            )
        ],
        [
            InlineKeyboardButton(
                text="⚙️ ورود پیشرفته (متنی)",
                callback_data=f"studio:buttons_input:{draft.id}",
            )
        ],
    ]
    for idx, row in enumerate(draft.buttons):
        preview = " | ".join(btn.text[:12] for btn in row)
        controls = [
            InlineKeyboardButton(
                text=f"ردیف {idx + 1}: {preview[:20]}", callback_data="studio:noop"
            ),
            InlineKeyboardButton(text="🗑", callback_data=f"studio:btn_del:{draft.id}:{idx}"),
        ]
        if idx > 0:
            controls.append(
                InlineKeyboardButton(text="⬆️", callback_data=f"studio:btn_mv:{draft.id}:{idx}:-1")
            )
        if idx + 1 < len(draft.buttons):
            controls.append(
                InlineKeyboardButton(text="⬇️", callback_data=f"studio:btn_mv:{draft.id}:{idx}:1")
            )
        rows.append(controls)
    if draft.buttons:
        rows.append(
            [
                InlineKeyboardButton(
                    text="🧹 حذف همه دکمه‌ها", callback_data=f"studio:btn_clear:{draft.id}"
                )
            ]
        )
    rows.append(
        [InlineKeyboardButton(text="⬅️ بازگشت به ویرایشگر", callback_data=f"studio:open:{draft.id}")]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def media_manager_keyboard(draft: DraftInfo) -> InlineKeyboardMarkup:
    rows = [
        [
            InlineKeyboardButton(
                text="➕ افزودن عکس/ویدئو/فایل", callback_data=f"studio:media_input:{draft.id}"
            )
        ],
    ]
    if draft.media:
        rows.append(
            [
                InlineKeyboardButton(
                    text="🧹 پاک‌کردن رسانه", callback_data=f"studio:media_clear:{draft.id}"
                )
            ]
        )
    rows.append(
        [InlineKeyboardButton(text="⬅️ بازگشت به ویرایشگر", callback_data=f"studio:open:{draft.id}")]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def destination_picker_keyboard(
    draft_id: int,
    destinations: list[DestinationInfo],
    selected_ids: set[int],
    batch_token: str,
) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    for dest in destinations:
        if not dest.is_active:
            continue
        mark = "☑️" if dest.id in selected_ids else "⬜"
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"{mark} {dest.title[:36]}",
                    callback_data=f"studio:toggle_dest:{draft_id}:{dest.id}:{batch_token}",
                )
            ]
        )
    if selected_ids:
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"🚀 انتشار فوری در {len(selected_ids)} مقصد",
                    callback_data=f"studio:publish_exec:{draft_id}:{batch_token}",
                )
            ]
        )
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"🕒 زمان‌بندی برای {len(selected_ids)} مقصد",
                    callback_data=f"studio:schedule:{draft_id}:{batch_token}",
                )
            ]
        )
    rows.append(
        [InlineKeyboardButton(text="⬅️ بازگشت به ویرایشگر", callback_data=f"studio:open:{draft_id}")]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def templates_list_keyboard(
    templates: list[TemplateInfo],
    *,
    apply_draft_id: int = 0,
) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    for tpl in templates:
        if tpl.is_corrupt:
            rows.append(
                [
                    InlineKeyboardButton(
                        text=f"⚠️ #{tpl.id} · داده خراب (حذف)",
                        callback_data=f"studio:tpl_del:{tpl.id}",
                    )
                ]
            )
            continue
        if apply_draft_id > 0:
            cb = f"studio:tpl_apply:{apply_draft_id}:{tpl.id}"
            label = f"📥 اعمال: {tpl.title[:30]}"
        else:
            cb = f"studio:tpl_open:{tpl.id}"
            label = f"📄 #{tpl.id} · {tpl.title[:30]}"
        rows.append([InlineKeyboardButton(text=label, callback_data=cb)])
    back_cb = f"studio:open:{apply_draft_id}" if apply_draft_id > 0 else "menu:studio"
    back_text = "⬅️ بازگشت به ویرایشگر" if apply_draft_id > 0 else "⬅️ بازگشت به استودیو"
    rows.append([InlineKeyboardButton(text=back_text, callback_data=back_cb)])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def template_detail_keyboard(template_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="🏷 تغییر نام", callback_data=f"studio:tpl_rename:{template_id}"
                ),
                InlineKeyboardButton(
                    text="✍️ ویرایش متن", callback_data=f"studio:tpl_edit_text:{template_id}"
                ),
            ],
            [
                InlineKeyboardButton(
                    text="🔘 ویرایش دکمه‌ها", callback_data=f"studio:tpl_edit_btns:{template_id}"
                ),
                InlineKeyboardButton(
                    text="🗑 حذف قالب", callback_data=f"studio:tpl_del:{template_id}"
                ),
            ],
            [InlineKeyboardButton(text="⬅️ فهرست قالب‌ها", callback_data="studio:tpl_list:0")],
        ]
    )


def cancel_step_keyboard(draft_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="⬅️ بازگشت به ویرایشگر", callback_data=f"studio:open:{draft_id}"
                )
            ]
        ]
    )


def cancel_template_step_keyboard(template_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="⬅️ بازگشت به قالب", callback_data=f"studio:tpl_open:{template_id}"
                )
            ]
        ]
    )


def quick_color_keyboard(draft_id: int):
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="🔵 آبی", callback_data=f"studio:quick:color:primary:{draft_id}"
                ),
                InlineKeyboardButton(
                    text="🟢 سبز", callback_data=f"studio:quick:color:success:{draft_id}"
                ),
                InlineKeyboardButton(
                    text="🔴 قرمز", callback_data=f"studio:quick:color:danger:{draft_id}"
                ),
            ],
            [InlineKeyboardButton(text="⬅️ لغو", callback_data=f"studio:open:{draft_id}")],
        ]
    )


def quick_layout_keyboard(draft_id: int):
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="عمودی · هر ردیف ۱ دکمه",
                    callback_data=f"studio:quick:layout:1:{draft_id}",
                ),
            ],
            [
                InlineKeyboardButton(
                    text="۲ دکمه در هر ردیف",
                    callback_data=f"studio:quick:layout:2:{draft_id}",
                ),
                InlineKeyboardButton(
                    text="۳ دکمه در هر ردیف",
                    callback_data=f"studio:quick:layout:3:{draft_id}",
                ),
            ],
            [
                InlineKeyboardButton(
                    text="۴ دکمه در هر ردیف",
                    callback_data=f"studio:quick:layout:4:{draft_id}",
                ),
            ],
            [InlineKeyboardButton(text="⬅️ لغو", callback_data=f"studio:open:{draft_id}")],
        ]
    )


def quick_confirm_keyboard(draft_id: int, *, mode: str = "colored"):
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="✅ تأیید و ثبت دکمه‌ها",
                    callback_data=f"studio:quick:confirm:{draft_id}",
                )
            ],
            [
                InlineKeyboardButton(
                    text="🔄 شروع دوباره",
                    callback_data=f"studio:quick:start:{mode}:{draft_id}",
                )
            ],
            [InlineKeyboardButton(text="⬅️ بازگشت", callback_data=f"studio:open:{draft_id}")],
        ]
    )
