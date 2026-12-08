# Easy installation / نصب آسان

## English

The guided installer supports Ubuntu and Debian hosts running systemd.

Run this command in the server terminal:

```bash
curl -fsSL https://raw.githubusercontent.com/SherlookHolmz/Glassi-bot/feature/easy-installer/install.sh -o /tmp/glassi-install.sh && { if [ "$(id -u)" -eq 0 ]; then bash /tmp/glassi-install.sh; else sudo bash /tmp/glassi-install.sh; fi; }
```

[Download install.sh](https://raw.githubusercontent.com/SherlookHolmz/Glassi-bot/feature/easy-installer/install.sh)

The installer prompts for only:
1. The Telegram bot token from [@BotFather](https://t.me/BotFather). Input is hidden.
2. The owner's numeric Telegram user ID from [@userinfobot](https://t.me/userinfobot).

It generates the Fernet key, installs dependencies, creates an isolated system account and directories, writes a protected environment file, applies Alembic migrations, installs the systemd unit, and starts the bot.

If the default SQLite database already exists, the installer creates a timestamped backup under `/var/lib/glassi-bot/backups/` before applying migrations.

## فارسی

نصب‌کننده تعاملی برای Ubuntu و Debian دارای systemd آماده شده است.

این دستور را در ترمینال سرور اجرا کنید:

```bash
curl -fsSL https://raw.githubusercontent.com/SherlookHolmz/Glassi-bot/feature/easy-installer/install.sh -o /tmp/glassi-install.sh && { if [ "$(id -u)" -eq 0 ]; then bash /tmp/glassi-install.sh; else sudo bash /tmp/glassi-install.sh; fi; }
```

[دانلود مستقیم install.sh](https://raw.githubusercontent.com/SherlookHolmz/Glassi-bot/feature/easy-installer/install.sh)

نصب‌کننده فقط دو مورد می‌پرسد:
1. توکن ربات از [@BotFather](https://t.me/BotFather)؛ هنگام تایپ مخفی است.
2. شناسه عددی مالک از [@userinfobot](https://t.me/userinfobot).

کلید Fernet را خودش می‌سازد، وابستگی‌ها را نصب می‌کند، کاربر و مسیرهای مجزا می‌سازد، فایل تنظیمات محرمانه را با دسترسی محدود ذخیره می‌کند، migrationهای دیتابیس را اجرا می‌کند و سرویس systemd را فعال می‌کند.

اگر دیتابیس SQLite پیش‌فرض از قبل وجود داشته باشد، قبل از migration یک نسخه پشتیبان زمان‌دار در مسیر `/var/lib/glassi-bot/backups/` ذخیره می‌شود.

## Safety / نکات ایمنی

- No public inbound port, domain, webhook, or reverse proxy is required.
- Apache, Nginx, MySQL, firewall rules, and unrelated services are not intentionally modified.
- The installer refuses to proceed if the Glassi Bot service is already running.
- An existing environment file is preserved rather than overwritten.
- The installer is still under review. Test it on a disposable host before using it on a production server.
- پورت ورودی، دامنه، وب‌هوک یا reverse proxy لازم نیست.
- سرویس‌های نامرتبط سرور عمداً تغییر داده نمی‌شوند.
- اگر سرویس Glassi Bot از قبل در حال اجرا باشد، نصب‌کننده متوقف می‌شود.
- فایل تنظیمات قبلی بازنویسی نمی‌شود.
- این نسخه هنوز در حال بررسی است؛ ابتدا روی سرور آزمایشی امتحان کنید.
