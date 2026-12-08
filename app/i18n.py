from __future__ import annotations

from contextvars import ContextVar
import re
from typing import Any

from aiogram.client.session.middlewares.base import BaseRequestMiddleware

_current_language: ContextVar[str] = ContextVar("glassi_language", default="fa")
_current_user_id: ContextVar[int | None] = ContextVar("glassi_user_id", default=None)


# Keep the source phrase as the key so existing Persian UI strings remain the
# canonical fallback. Replacements are applied longest-first to preserve HTML
# structure and interpolate dynamic values without touching user content.
_TRANSLATIONS = {
    "✨ ساخت پیام": "✨ Create message",
    "📢 مقصدهای من": "📢 My destinations",
    "➕ افزودن مقصد": "➕ Add destination",
    "👥 مدیریت مدیران": "👥 Manage admins",
    "ℹ️ راهنما": "ℹ️ Help",
    "⬅️ منوی اصلی": "⬅️ Main menu",
    "🌐 انتخاب زبان": "🌐 Language",
    "زبان ربات": "Bot language",
    "زبان با موفقیت تغییر کرد.": "Language updated successfully.",
    "زبان موردنظر را انتخاب کن:": "Choose your preferred language:",
    "🇮🇷 فارسی": "🇮🇷 Persian",
    "🇬🇧 English": "🇬🇧 English",
    "سلام ": "Hello ",
    "دوست من": "there",
    "به <b>Glassi Bot</b> خوش آمدی.": "Welcome to <b>Glassi Bot</b>.",
    "نقش شما: مالک": "Role: Owner",
    "نقش شما: مدیر": "Role: Admin",
    "از منوی زیر برای ساخت پیام و مدیریت مقصدهای انتشار استفاده کن.": "Use the menu below to create posts and manage publishing destinations.",
    "<b>راهنمای Glassi Bot</b>": "<b>Glassi Bot Help</b>",
    "منوی اصلی": "Main menu",
    "استودیو ساخت پیام": "Message Studio",
    "ساخت پیام": "Create message",
    "لغو مرحله فعلی و بازگشت به منوی اصلی": "Cancel the current step and return to the main menu",
    "فهرست مقصدها": "List destinations",
    "افزودن مقصد با انتخابگر تلگرام": "Add a destination using Telegram's chat picker",
    "افزودن مقصد یا Topic": "Add a destination or topic",
    "دستورات مالک": "Owner commands",
    "فهرست مدیران": "List admins",
    "افزودن مدیر": "Add an admin",
    "غیرفعال‌کردن مدیر": "Deactivate an admin",
    "مدیران فعال": "Active administrators",
    "هنوز مدیری ثبت نشده است.": "No administrators have been added yet.",
    "افزودن: /admin_add USER_ID": "Add: /admin_add USER_ID",
    "غیرفعال‌کردن: /admin_remove USER_ID": "Deactivate: /admin_remove USER_ID",
    "فقط مالک می‌تواند مدیران را مدیریت کند.": "Only the owner can manage administrators.",
    "فقط مالک به این بخش دسترسی دارد.": "Only the owner can access this section.",
    "فقط مالک می‌تواند مدیر جدید اضافه کند.": "Only the owner can add administrators.",
    "فقط مالک می‌تواند مدیران را غیرفعال کند.": "Only the owner can deactivate administrators.",
    "فرمت صحیح: /admin_add USER_ID": "Usage: /admin_add USER_ID",
    "فرمت صحیح: /admin_remove USER_ID": "Usage: /admin_remove USER_ID",
    "شناسه تلگرام خارج از محدوده معتبر است.": "The Telegram user ID is outside the valid range.",
    "به مدیران اضافه شد.": "was added to administrators.",
    "این کاربر از قبل مدیر فعال است.": "This user is already an active administrator.",
    "دسترسی مدیر ": "Administrator access for ",
    " غیرفعال شد.": " was deactivated.",
    "مدیر فعال با این شناسه پیدا نشد.": "No active administrator was found with this ID.",
    "گروه/سوپرگروه": "Group/supergroup",
    "نوع: کانال": "Type: Channel",
    "نوع: گروه": "Type: Group",
    "نوع: سوپرگروه": "Type: Supergroup",
    "وضعیت: فعال": "Status: Active",
    "وضعیت: غیرفعال": "Status: Inactive",
    " · کانال · ": " · Channel · ",
    " · گروه · ": " · Group · ",
    " · سوپرگروه · ": " · Supergroup · ",
    " · غیرفعال‌کردن": " · Deactivate",
    " · فعال‌سازی": " · Activate",
    "بدون نام کاربری": "No username",
    "شناسه: ": "ID: ",
    "هنوز مقصدی ثبت نشده است. از گزینه «افزودن مقصد» استفاده کن.": "No destinations have been added yet. Use “Add destination” to get started.",
    "مقصدهای ثبت‌شده: ": "Saved destinations: ",
    "فعال: ": "Active: ",
    " · غیرفعال: ": " · Inactive: ",
    "برای فعال/غیرفعال‌کردن هر مقصد، دکمه آن را بزن.": "Use a destination button to activate or deactivate it.",
    "برای ثبت مقصد، ابتدا ربات باید در آن کانال یا گروه عضو و ادمین باشد.": "To add a destination, the bot must first join that channel or group and be an administrator.",
    "از انتخابگر تلگرام استفاده کن؛ اگر کلاینتت از انتخابگر پشتیبانی نمی‌کند، ": "Use Telegram’s chat picker. If your client does not support it, use ",
    "دستور /add_destination CHAT_ID [THREAD_ID] را وارد کن.": "the /add_destination CHAT_ID [THREAD_ID] command.",
    "✅ مقصد با موفقیت ثبت و دسترسی ارسال آن بررسی شد.": "✅ Destination added and posting permissions verified.",
    "فرمت صحیح: /add_destination CHAT_ID [THREAD_ID]": "Usage: /add_destination CHAT_ID [THREAD_ID]",
    "شناسه چت معتبر نیست.": "Invalid chat ID.",
    "شناسه Topic باید عددی مثبت باشد.": "The topic ID must be a positive number.",
    "درخواست انتخاب مقصد معتبر نیست.": "Invalid destination selection request.",
    "عملیات افزودن مقصد لغو شد.": "Adding the destination was cancelled.",
    "درخواست تغییر وضعیت مقصد معتبر نیست.": "Invalid destination status request.",
    "مقصد پیدا نشد.": "Destination not found.",
    "وضعیت مقصد تغییر کرد.": "Destination status updated.",
    "📢 انتخاب کانال": "📢 Select a channel",
    "👥 انتخاب گروه/سوپرگروه": "👥 Select a group/supergroup",
    "کانال یا گروهی را انتخاب کن": "Select a channel or group",
    "✨ استودیو پیام — پیش‌نویس #": "✨ Message Studio — Draft #",
    "عنوان: ": "Title: ",
    "نوع محتوا: ": "Content type: ",
    "رسانه: ": "Media: ",
    "دکمه‌ها: ": "Buttons: ",
    "پیش‌نمایش متن خام:": "Raw text preview:",
    "— ثبت نشده —": "— not set —",
    "نکته: رنگ پس‌زمینه حباب پیام در تلگرام قابل تغییر نیست؛ ": "Note: Telegram does not allow changing message bubble backgrounds; ",
    "رنگ دکمه‌ها در حد پشتیبانی Bot API اعمال و در غیر این صورت ": "button colors are applied when supported by the Bot API; otherwise, ",
    "با ایموجی نمایش داده می‌شود.": "they are represented with emoji.",
    "قالب شخصی #": "Personal template #",
    "متن:": "Text:",
    "انتشار با موفقیت کامل انجام شد": "Publishing completed successfully",
    "انتشار با موفقیت کامل انجام شد": "Publishing completed successfully",
    "انتشار به‌صورت جزئی انجام شد": "Publishing partially completed",
    "انتشار در هیچ مقصدی موفق نبود": "Publishing failed for all destinations",
    "انتشار نیازمند بررسی دستی است (وضعیت نامشخص)": "Publishing requires manual review (status unknown)",
    "دسته انتشار در حال اجرا است": "Publishing batch is running",
    "این درخواست تکراری بود؛ نتیجهٔ ذخیره‌شده بدون ارسال مجدد نمایش داده شد.": "This was a duplicate request. The saved result is shown without sending again.",
    "وضعیت نامشخص": "Unknown status",
    "ناموفق": "Failed",
    " مقصد دیگر در این خلاصه نمایش داده نشد.": " more destination(s) were omitted from this summary.",
    "یکی از قالب‌ها یا پیش‌نویس‌های اخیر را انتخاب کن:": "Choose a template or one of your recent drafts:",
    "شناسه پیش‌نویس نامعتبر است.": "Invalid draft ID.",
    "پیش‌نویس پیدا نشد یا دسترسی به آن مجاز نیست.": "Draft not found or access denied.",
    "عنوان جدید پیش‌نویس را بفرست (حداکثر ۱۲۰ کاراکتر):": "Send the new draft title (up to 120 characters):",
    "وضعیت ویرایش منقضی شده است؛ از /studio دوباره شروع کن.": "The editing session expired. Start again with /studio.",
    "پیش‌نویس بایگانی شد.": "Draft archived.",
    "✍️ متن پیام را بفرست (تگ‌های مجاز HTML تلگرام: ": "✍️ Send the message text (allowed Telegram HTML tags: ",
    "لطفاً متن اصلاح‌شده را بفرست.": "Please send the corrected text.",
    "مدیریت دکمه‌های پیش‌نویس #": "Manage buttons for draft #",
    "تعداد ردیف‌ها: ": "Rows: ",
    "دکمه‌ها را خط‌به‌خط بفرست": "Send buttons one per line",
    "برای دو دکمه در یک ردیف ": "For two buttons in the same row, ",
    "از <code>;;</code> استفاده کن؛ دکمه‌های عمومی مجاز: لینک، ربات، کانال، WebApp": "use <code>;;</code>. Supported button types: URL, bot, channel, and WebApp",
    "وب‌سایت": "Website",
    "شروع ربات": "Start bot",
    "مینی‌اپ": "Mini App",
    "ردیف حذف شد.": "Row deleted.",
    "همه دکمه‌ها پاک شدند.": "All buttons removed.",
    "مدیریت رسانه پیش‌نویس #": "Manage media for draft #",
    "تعداد آیتم‌های فعلی: ": "Current items: ",
    "عکس، ویدئو یا فایل را ارسال کن": "Send a photo, video, or document",
    "فقط <code>file_id</code> ذخیره می‌شود.": "Only the <code>file_id</code> is stored.",
    "برای ساخت آلبوم خروجی، رسانه‌ها را دانه به دانه بفرست و در پایان ": "To create an album, send media items one by one, then ",
    "«بازگشت به ویرایشگر» را بزن (گروه‌بندی خودکار media_group_id در این فاز فعال نیست).": "choose “Back to editor” (automatic media_group_id grouping is not available in this phase).",
    "رسانه ثبت شد": "Media saved",
    "تعداد کل: ": "Total: ",
    "نوع: ": "Type: ",
    "می‌توانی رسانه بعدی را بفرستی یا دکمه بازگشت به ویرایشگر را بزنی.": "You can send another media item or return to the editor.",
    "لطفاً عکس، ویدئو یا فایل بفرست یا دکمه بازگشت را بزن.": "Please send a photo, video, or document, or use the back button.",
    "رسانه‌ها پاک شدند.": "Media removed.",
    "تنظیم ذخیره شد.": "Setting saved.",
    "پیش‌نمایش در چت خصوصی ارسال شد.": "Preview sent to your private chat.",
    "عنوان قالب شخصی جدید را بفرست (حداکثر ۱۲۰ کاراکتر):": "Send a title for the new personal template (up to 120 characters):",
    "وضعیت عملیات منقضی شده است؛ از /studio دوباره شروع کن.": "The operation expired. Start again with /studio.",
    "قالب شخصی ": "Personal template ",
    " ذخیره شد.": " saved.",
    "انتخاب قالب برای اعمال روی پیش‌نویس": "Choose a template to apply to the draft",
    "قالب‌های شخصی من": "My personal templates",
    "هنوز قالب شخصی ذخیره نکرده‌ای.": "You have not saved any personal templates yet.",
    "یک قالب را انتخاب کن:": "Choose a template:",
    "قالب پیدا نشد یا دسترسی به آن مجاز نیست.": "Template not found or access denied.",
    "قالب روی پیش‌نویس اعمال شد.": "Template applied to the draft.",
    "عنوان جدید قالب را بفرست:": "Send the new template title:",
    "متن HTML جدید قالب را بفرست:": "Send the new HTML template text:",
    "دکمه‌های جدید قالب را خط‌به‌خط بفرست": "Send the new template buttons, one per line",
    "قالب حذف شد.": "Template deleted.",
    "لطفاً ورودی را به‌صورت متن ارسال کن یا دکمه بازگشت را بزن.": "Please send text or use the back button.",
    "هیچ مقصد فعالی ثبت نشده است.": "No active destinations are configured.",
    "انتخاب مقصدهای انتشار": "Select publishing destinations",
    "مقصدهای موردنظر را تیک بزن و سپس انتشار را تایید کن:": "Select the destinations, then confirm publishing:",
    "این درخواست منقضی یا خارج از مرحله انتشار است.": "This request has expired or is outside the publishing step.",
    "درخواست انتخاب مقصد نامعتبر است.": "Invalid destination selection request.",
    "نشست انتخاب مقصد منقضی یا نامعتبر است.": "The destination selection session has expired or is invalid.",
    "این مقصد فعال نیست یا در دسترس نمی‌باشد.": "This destination is inactive or unavailable.",
    "وضعیت انتخاب مقصد نامعتبر است؛ دوباره وارد مرحله انتشار شو.": "Invalid destination selection state. Re-enter the publishing step.",
    "یکی از مقصدهای انتخاب‌شده دیگر فعال نیست؛ دوباره انتخاب کن.": "A selected destination is no longer active. Please select again.",
    "این درخواست انتشار منقضی یا قبلاً اجرا شده است.": "This publishing request has expired or has already been processed.",
    "درخواست انتشار نامعتبر است.": "Invalid publishing request.",
    "شناسه دسته انتشار منقضی یا دست‌کاری شده است.": "The publishing batch ID has expired or was modified.",
    "حداقل یک مقصد معتبر انتخاب کن.": "Select at least one valid destination.",
    "برخی مقصدهای انتخاب‌شده دیگر فعال نیستند؛ لطفاً فهرست را دوباره بررسی کن.": "Some selected destinations are no longer active. Please review the list.",
    "در حال انتشار؛ نتیجه پس از اتمام نمایش داده می‌شود.": "Publishing… the result will appear when the operation finishes.",
    "➕ پیام جدید (خالی)": "➕ New blank message",
    "📣 قالب تبلیغاتی": "📣 Advertisement template",
    "📢 اطلاعیه": "📢 Announcement",
    "🔥 تخفیف": "🔥 Discount",
    "🛍 معرفی محصول": "🛍 Product introduction",
    "📂 قالب‌های شخصی من": "📂 My templates",
    "بازگشت به ویرایشگر": "Back to editor",
    "بازگشت به استودیو": "Back to studio",
    "✍️ متن / HTML": "✍️ Text / HTML",
    "🔘 دکمه‌های شیشه‌ای": "🔘 Inline buttons",
    "🖼 رسانه / آلبوم": "🖼 Media / album",
    "👁 پیش‌نمایش": "👁 Preview",
    "🔕 بی‌صدا: روشن": "🔕 Silent: on",
    "🔔 بی‌صدا: خاموش": "🔔 Silent: off",
    "🏷 تغییر عنوان": "🏷 Rename",
    "💾 ذخیره به‌عنوان قالب": "💾 Save as template",
    "📂 اعمال قالب شخصی": "📂 Apply a template",
    "🚀 انتخاب مقصد و انتشار": "🚀 Select destinations & publish",
    "🗑 بایگانی": "🗑 Archive",
    "📚 پیش‌نویس‌ها": "📚 Drafts",
    "➕ ورود/جایگزینی دکمه‌ها": "➕ Add / replace buttons",
    "🧹 حذف همه دکمه‌ها": "🧹 Remove all buttons",
    "ردیف ": "Row ",
    "⬅️ بازگشت به ویرایشگر": "⬅️ Back to editor",
    "➕ افزودن عکس/ویدئو/فایل": "➕ Add photo/video/file",
    "🧹 پاک‌کردن رسانه": "🧹 Clear media",
    "تایید و انتشار در ": "Confirm & publish to ",
    " مقصد": " destination(s)",
    "📥 اعمال: ": "📥 Apply: ",
    "📄 #": "📄 #",
    "⬅️ فهرست قالب‌ها": "⬅️ Template list",
    "🏷 تغییر نام": "🏷 Rename",
    "✍️ ویرایش متن": "✍️ Edit text",
    "🔘 ویرایش دکمه‌ها": "🔘 Edit buttons",
    "🗑 حذف قالب": "🗑 Delete template",
    "⚠️ #": "⚠️ #",
    "داده خراب": "corrupt data",
    "یک خطای داخلی رخ داد. اطلاعات خطا ثبت شد؛ لطفاً دوباره تلاش کن.": "An internal error occurred. Details were logged. Please try again.",
    "برای مدیریت Glassi Bot از گفت‌وگوی خصوصی ربات استفاده کن.": "Please use the bot's private chat to manage Glassi Bot.",
    "مدیریت فقط در گفت‌وگوی خصوصی ربات فعال است.": "Management is available only in the bot's private chat.",
    "این ربات خصوصی است و دسترسی شما هنوز توسط مالک فعال نشده است.": "This is a private bot. The owner has not granted you access yet.",
    "درخواست انتخاب زبان معتبر نیست.": "Invalid language selection.",
    "انتخاب زبان ربات": "Change bot language",
    "برای فعال/غیرفعال‌کردن هر مقصد، دکمه آن را بزن.": "Use a destination button to activate or deactivate it.",
    "فعال: ": "Active: ",
    "هنوز مقصدی ثبت نشده است. از گزینه «افزودن مقصد» استفاده کن.": "No destinations have been added yet. Use “Add destination” to get started.",
    "برای ثبت مقصد، ابتدا ربات باید در آن کانال یا گروه عضو و ادمین باشد.": "To add a destination, the bot must first join that channel or group and be an administrator.",
    "شناسه چت معتبر نیست.": "Invalid chat ID.",
    "درخواست تغییر وضعیت مقصد معتبر نیست.": "Invalid destination status request.",
    "عملیات افزودن مقصد لغو شد.": "Adding the destination was cancelled.",
    "وضعیت مقصد تغییر کرد.": "Destination status updated.",
    "شناسه پیش‌نویس نامعتبر است.": "Invalid draft ID.",
    "یکی از قالب‌ها یا پیش‌نویس‌های اخیر را انتخاب کن:": "Choose a template or one of your recent drafts:",
    "عنوان جدید پیش‌نویس را بفرست (حداکثر ۱۲۰ کاراکتر):": "Send the new draft title (up to 120 characters):",
    "وضعیت ویرایش منقضی شده است؛ از /studio دوباره شروع کن.": "The editing session expired. Start again with /studio.",
    "پیش‌نویس بایگانی شد.": "Draft archived.",
    "✍️ متن پیام را بفرست (تگ‌های مجاز HTML تلگرام: ": "✍️ Send the message text (allowed Telegram HTML tags: ",
    "لطفاً متن اصلاح‌شده را بفرست.": "Please send the corrected text.",
    "تعداد ردیف‌ها: ": "Rows: ",
    "🔘 دکمه‌ها را خط‌به‌خط بفرست (برای دو دکمه در یک ردیف ": "🔘 Send buttons one per line (to place two buttons in one row, ",
    "از <code>;;</code> استفاده کن؛ دکمه‌های عمومی مجاز: لینک، ربات، کانال، WebApp": "use <code>;;</code>. Supported button types: URL, bot, channel, and WebApp",
    "وب‌سایت | https://example.com ;; کانال | @mychannel": "Website | https://example.com ;; Channel | @mychannel",
    "شروع ربات": "Start bot",
    "مینی‌اپ": "Mini App",
    "درخواست نامعتبر است.": "Invalid request.",
    "ردیف حذف شد.": "Row deleted.",
    "همه دکمه‌ها پاک شدند.": "All buttons removed.",
    "تعداد آیتم‌های فعلی: ": "Current items: ",
    "🖼 عکس، ویدئو یا فایل را ارسال کن (فقط <code>file_id</code> ذخیره می‌شود).": "🖼 Send a photo, video, or document (only <code>file_id</code> is stored).",
    "برای ساخت آلبوم خروجی، رسانه‌ها را دانه به دانه بفرست و در پایان ": "To create an album, send media items one by one, then ",
    "«بازگشت به ویرایشگر» را بزن (گروه‌بندی خودکار media_group_id در این فاز فعال نیست).": "choose “Back to editor” (automatic media_group_id grouping is not available in this phase).",
    "رسانه ثبت شد": "Media saved",
    " · نوع: ": " · Type: ",
    "می‌توانی رسانه بعدی را بفرستی یا دکمه بازگشت به ویرایشگر را بزنی.": "You can send another media item or return to the editor.",
    "لطفاً عکس، ویدئو یا فایل بفرست یا دکمه بازگشت را بزن.": "Please send a photo, video, or document, or use the back button.",
    "رسانه‌ها پاک شدند.": "Media removed.",
    "تنظیم ذخیره شد.": "Setting saved.",
    "پیش‌نمایش در چت خصوصی ارسال شد.": "Preview sent to your private chat.",
    "عنوان قالب شخصی جدید را بفرست (حداکثر ۱۲۰ کاراکتر):": "Send a title for the new personal template (up to 120 characters):",
    "وضعیت عملیات منقضی شده است؛ از /studio دوباره شروع کن.": "The operation expired. Start again with /studio.",
    " انتخاب قالب برای اعمال روی پیش‌نویس": " Choose a template to apply to this draft",
    "قالب شخصی #": "Personal template #",
    "هنوز قالب شخصی ذخیره نکرده‌ای.": "You have not saved any personal templates yet.",
    "یک قالب را انتخاب کن:": "Choose a template:",
    "قالب پیدا نشد یا دسترسی به آن مجاز نیست.": "Template not found or access denied.",
    "قالب روی پیش‌نویس اعمال شد.": "Template applied to the draft.",
    "عنوان جدید قالب را بفرست:": "Send the new template title:",
    "متن HTML جدید قالب را بفرست:": "Send the new HTML template text:",
    "دکمه‌های جدید قالب را خط‌به‌خط بفرست (لینک، ربات، کانال یا WebApp):": "Send the new template buttons one per line (URL, bot, channel, or WebApp):",
    "قالب حذف شد.": "Template deleted.",
    "لطفاً ورودی را به‌صورت متن ارسال کن یا دکمه بازگشت را بزن.": "Please send text or use the back button.",
    "هیچ مقصد فعالی ثبت نشده است.": "No active destinations are configured.",
    "🚀 انتخاب مقصدهای انتشار": "🚀 Select publishing destinations",
    "مقصدهای موردنظر را تیک بزن و سپس انتشار را تایید کن:": "Select the destinations, then confirm publishing:",
    "این درخواست منقضی یا خارج از مرحله انتشار است.": "This request has expired or is outside the publishing step.",
    "نشست انتخاب مقصد منقضی یا نامعتبر است.": "The destination selection session has expired or is invalid.",
    "این مقصد فعال نیست یا در دسترس نمی‌باشد.": "This destination is inactive or unavailable.",
    "وضعیت انتخاب مقصد نامعتبر است؛ دوباره وارد مرحله انتشار شو.": "Invalid destination selection state. Re-enter the publishing step.",
    "یکی از مقصدهای انتخاب‌شده دیگر فعال نیست؛ دوباره انتخاب کن.": "A selected destination is no longer active. Please select again.",
    "این درخواست انتشار منقضی یا قبلاً اجرا شده است.": "This publishing request has expired or has already been processed.",
    "شناسه دسته انتشار منقضی یا دست‌کاری شده است.": "The publishing batch ID has expired or was modified.",
    "حداقل یک مقصد معتبر انتخاب کن.": "Select at least one valid destination.",
    "برخی مقصدهای انتخاب‌شده دیگر فعال نیستند؛ لطفاً فهرست را دوباره بررسی کن.": "Some selected destinations are no longer active. Please review the list.",
    "در حال انتشار؛ نتیجه پس از اتمام نمایش داده می‌شود.": "Publishing… the result will appear when the operation finishes.",
    "هنوز قالبی ثبت نکرده‌ای.": "No templates have been saved yet.",
    "دسترسی شما فعال نیست.": "You do not have access.",
}

_BUTTON_TRANSLATIONS = {
    "✨ ساخت پیام": "✨ Create message",
    "📢 مقصدهای من": "📢 My destinations",
    "➕ افزودن مقصد": "➕ Add destination",
    "👥 مدیریت مدیران": "👥 Manage admins",
    "ℹ️ راهنما": "ℹ️ Help",
    "⬅️ منوی اصلی": "⬅️ Main menu",
    "🌐 انتخاب زبان": "🌐 Language",
    "🇮🇷 فارسی": "🇮🇷 Persian",
    "🇬🇧 English": "🇬🇧 English",
    "📢 انتخاب کانال": "📢 Select a channel",
    "👥 انتخاب گروه/سوپرگروه": "👥 Select a group/supergroup",
    "لغو": "Cancel",
    "➕ پیام جدید (خالی)": "➕ New blank message",
    "📣 قالب تبلیغاتی": "📣 Advertisement template",
    "📢 اطلاعیه": "📢 Announcement",
    "🔥 تخفیف": "🔥 Discount",
    "🛍 معرفی محصول": "🛍 Product introduction",
    "📂 قالب‌های شخصی من": "📂 My templates",
    "✍️ متن / HTML": "✍️ Text / HTML",
    "🔘 دکمه‌های شیشه‌ای": "🔘 Inline buttons",
    "🖼 رسانه / آلبوم": "🖼 Media / album",
    "👁 پیش‌نمایش": "👁 Preview",
    "🔕 بی‌صدا: روشن": "🔕 Silent: on",
    "🔔 بی‌صدا: خاموش": "🔔 Silent: off",
    "🏷 تغییر عنوان": "🏷 Rename",
    "💾 ذخیره به‌عنوان قالب": "💾 Save as template",
    "📂 اعمال قالب شخصی": "📂 Apply a template",
    "🚀 انتخاب مقصد و انتشار": "🚀 Select destinations & publish",
    "🗑 بایگانی": "🗑 Archive",
    "📚 پیش‌نویس‌ها": "📚 Drafts",
    "➕ ورود/جایگزینی دکمه‌ها": "➕ Add / replace buttons",
    "🧹 حذف همه دکمه‌ها": "🧹 Remove all buttons",
    "⬅️ بازگشت به ویرایشگر": "⬅️ Back to editor",
    "➕ افزودن عکس/ویدئو/فایل": "➕ Add photo/video/file",
    "🧹 پاک‌کردن رسانه": "🧹 Clear media",
    "⬅️ بازگشت به استودیو": "⬅️ Back to studio",
    "⬅️ فهرست قالب‌ها": "⬅️ Template list",
    "🏷 تغییر نام": "🏷 Rename",
    "✍️ ویرایش متن": "✍️ Edit text",
    "🔘 ویرایش دکمه‌ها": "🔘 Edit buttons",
    "🗑 حذف قالب": "🗑 Delete template",
    "⬅️ بازگشت به قالب": "⬅️ Back to template",
}
 
def detect_language(language_code: str | None) -> str:
    return "fa" if (language_code or "").lower().startswith("fa") else "en"


def current_language() -> str:
    return _current_language.get()


def set_language_context(language: str, user_id: int | None = None) -> tuple[Any, Any]:
    language_token = _current_language.set(language if language in {"fa", "en"} else "fa")
    user_token = _current_user_id.set(user_id)
    return language_token, user_token


def reset_language_context(tokens: tuple[Any, Any]) -> None:
    language_token, user_token = tokens
    _current_language.reset(language_token)
    _current_user_id.reset(user_token)


_PROTECTED_HTML_RE = re.compile(r"(<(?:code|pre)(?:\\s[^>]*)?>.*?</(?:code|pre)>)", re.IGNORECASE | re.DOTALL)


def translate_text(value: str, language: str | None = None) -> str:
    selected = language or current_language()
    if selected != "en" or not value:
        return value

    # Content intentionally wrapped in <code>/<pre> is user-authored or a
    # literal command/example. Never translate it as part of the control UI.
    parts = _PROTECTED_HTML_RE.split(value)
    translated_parts = []
    translations = sorted(_TRANSLATIONS.items(), key=lambda item: len(item[0]), reverse=True)
    for part in parts:
        if _PROTECTED_HTML_RE.fullmatch(part):
            translated_parts.append(part)
            continue
        for source, target in translations:
            part = part.replace(source, target)
        translated_parts.append(part)
    return "".join(translated_parts)


def _translate_markup(markup: Any) -> Any:
    if markup is None:
        return None
    field = "inline_keyboard" if hasattr(markup, "inline_keyboard") else "keyboard" if hasattr(markup, "keyboard") else None
    if field is None:
        return markup
    rows = getattr(markup, field, None)
    if rows is None:
        return markup
    translated_rows = []
    for row in rows:
        translated_row = []
        for button in row:
            label = getattr(button, "text", None)
            if isinstance(label, str):
                translated = _BUTTON_TRANSLATIONS.get(label, translate_text(label))
                translated_row.append(button.model_copy(update={"text": translated}))
            else:
                translated_row.append(button)
        translated_rows.append(translated_row)
    updates = {field: translated_rows}
    placeholder = getattr(markup, "input_field_placeholder", None)
    if isinstance(placeholder, str):
        updates["input_field_placeholder"] = translate_text(placeholder)
    return markup.model_copy(update=updates)


class I18nRequestMiddleware(BaseRequestMiddleware):
    """Translate Glassi's control-panel responses while preserving published content."""

    async def __call__(self, make_request, bot, method):
        if current_language() != "en":
            return await make_request(bot, method)

        method_name = type(method).__name__
        if method_name == "AnswerCallbackQuery":
            text = getattr(method, "text", None)
            if isinstance(text, str):
                method = method.model_copy(update={"text": translate_text(text)})
            return await make_request(bot, method)

        user_id = _current_user_id.get()
        chat_id = getattr(method, "chat_id", None)
        if user_id is None or chat_id is None or str(chat_id) != str(user_id):
            return await make_request(bot, method)

        updates: dict[str, Any] = {}
        for field in ("text", "caption"):
            value = getattr(method, field, None)
            if isinstance(value, str):
                updates[field] = translate_text(value)
        markup = getattr(method, "reply_markup", None)
        if markup is not None:
            updates["reply_markup"] = _translate_markup(markup)
        if updates:
            method = method.model_copy(update=updates)
        return await make_request(bot, method)
