# Easy installation / نصب آسان

## English

The interactive installer supports Ubuntu and Debian hosts running systemd with Python 3.11 or newer. It starts in English and lets you choose Persian before installation begins.

Run this command in the server terminal:

```bash
curl -fsSL https://raw.githubusercontent.com/SherlookHolmz/Glassi-bot/release/easy-installer-v1/install.sh -o /tmp/glassi-install.sh && { if [ "$(id -u)" -eq 0 ]; then bash /tmp/glassi-install.sh; else sudo bash /tmp/glassi-install.sh; fi; }
```

[Download install.sh](https://raw.githubusercontent.com/SherlookHolmz/Glassi-bot/release/easy-installer-v1/install.sh)

The installer prompts for:
1. The Telegram bot token from [@BotFather]. Input is hidden.
2. The owner's numeric Telegram user ID from [@userinfobot].

It creates a restricted service account, installs Python dependencies in an isolated virtual environment, generates a Fernet key, writes a protected environment file, applies database migrations, installs the systemd service, and checks that the process is running.

On re-installation, the existing token and encryption key are preserved. If the default SQLite database exists, a consistent backup is created under `/var/lib/glassi-bot/backups/` before applying migrations. Application source and Git metadata remain root-owned; the bot account can write only to its runtime data and virtual environment.

## فارسی

نصب‌کننده تعاملی برای Ubuntu و Debian دارای systemd و Python نسخه ۳.۱۱ به بالا آماده شده است. زبان پیش‌فرض انگلیسی است و پیش از شروع نصب می‌توانید فارسی را انتخاب کنید.

این دستور را در ترمینال سرور اجرا کنید:

```bash
curl -fsSL https://raw.githubusercontent.com/SherlookHolmz/Glassi-bot/release/easy-installer-v1/install.sh -o /tmp/glassi-install.sh && { if [ "$(id -u)" -eq 0 ]; then bash /tmp/glassi-install.sh; else sudo bash /tmp/glassi-install.sh; fi; }
```

[دانلود مستقیم install.sh](https://raw.githubusercontent.com/SherlookHolmz/Glassi-bot/release/easy-installer-v1/install.sh)

نصب‌کننده فقط توکن ربات از [@BotFather] و شناسه عددی مالک از [@userinfobot] را می‌پرسد. هنگام واردکردن توکن، متن آن مخفی است.

کاربر محدود سرویس، محیط مجزای Python، کلید Fernet، فایل تنظیمات محرمانه، migrationهای دیتابیس و سرویس systemd به‌صورت خودکار آماده می‌شوند.

در نصب مجدد، توکن و کلید رمزنگاری قبلی حفظ می‌شوند. اگر دیتابیس SQLite پیش‌فرض وجود داشته باشد، پیش از migration یک بکاپ یکپارچه در مسیر `/var/lib/glassi-bot/backups/` ذخیره می‌شود. کد و مخزن Git برای کاربر ربات فقط خواندنی هستند و این کاربر فقط به داده‌های runtime و محیط مجازی دسترسی نوشتن دارد.

## Telegram language / زبان ربات

The bot detects the Telegram profile language on first use: `fa` selects Persian; other language codes select English. Each authorized user can override this from **Language** in the main menu or by sending `/language`. The choice is stored per user.

در اولین استفاده، زبان پروفایل تلگرام تشخیص داده می‌شود: `fa` فارسی و سایر زبان‌ها انگلیسی را فعال می‌کنند. هر کاربر مجاز می‌تواند از منوی اصلی یا دستور `/language` زبان دلخواهش را انتخاب کند. انتخاب زبان برای هر کاربر جداگانه ذخیره می‌شود.

## Safety / نکات ایمنی

- No public inbound port, domain, webhook, or reverse proxy is required.
- Apache, Nginx, MySQL, firewall rules, and unrelated services are not intentionally modified.
- The installer stops if an unrelated same-named service or non-Glassi installation directory is found.
- Existing secrets are preserved. The default SQLite database is backed up before migrations.
- Test on a disposable Ubuntu/Debian host before production deployment.
- پورت ورودی، دامنه، وب‌هوک یا reverse proxy لازم نیست.
- سرویس‌های نامرتبط سرور عمداً تغییر داده نمی‌شوند.
- در صورت تشخیص سرویس هم‌نام یا پوشه نصب متعلق به برنامه‌ای دیگر، نصب متوقف می‌شود.
- تنظیمات محرمانه قبلی حفظ می‌شوند و از دیتابیس SQLite پیش از migration بکاپ گرفته می‌شود.
- ابتدا روی سرور آزمایشی نصب و بررسی کنید.

[@BotFather]: https://t.me/BotFather
[@userinfobot]: https://t.me/userinfobot
