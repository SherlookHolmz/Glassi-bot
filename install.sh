#!/usr/bin/env bash
set -Eeuo pipefail

# Glassi Bot guided installer.
# Supported: Ubuntu/Debian with systemd. No inbound ports or web-server changes.

REPO_URL="https://github.com/SherlookHolmz/Glassi-bot.git"
BRANCH="feature/easy-installer"
INSTALL_DIR="/opt/glassi-bot"
DATA_DIR="/var/lib/glassi-bot"
CONFIG_DIR="/etc/glassi-bot"
ENV_FILE="${CONFIG_DIR}/glassi-bot.env"
SERVICE_FILE="/etc/systemd/system/glassi-bot.service"
SERVICE_USER="glassi-bot"
SERVICE_GROUP="glassi-bot"

RED=$'\033[31m'
GREEN=$'\033[32m'
YELLOW=$'\033[33m'
BLUE=$'\033[34m'
RESET=$'\033[0m'

info() { printf '%s[INFO]%s %s\n' "$BLUE" "$RESET" "$*"; }
ok() { printf '%s[OK]%s %s\n' "$GREEN" "$RESET" "$*"; }
warn() { printf '%s[WARN]%s %s\n' "$YELLOW" "$RESET" "$*"; }
die() { printf '%s[ERROR]%s %s\n' "$RED" "$RESET" "$*" >&2; exit 1; }
need_cmd() { command -v "$1" >/dev/null 2>&1 || die "دستور $1 پیدا نشد."; }

on_error() {
  local code=$?
  printf '\n%s[ERROR]%s نصب در خطی ناموفق شد (کد %s).\n' "$RED" "$RESET" "$code" >&2
  printf 'برای بررسی بیشتر: journalctl -u glassi-bot -n 50 --no-pager\n' >&2
  exit "$code"
}
trap on_error ERR

clear 2>/dev/null || true
printf '%s\n' "========================================"
printf '%s\n' "       Glassi Bot - نصب آسان"
printf '%s\n' "========================================"
printf '\nاین نصب‌کننده ربات را در مسیر جداگانه نصب می‌کند.\n'
printf 'به وب‌سرور، پورت‌های ۸۰/۴۴۳، فایروال یا دیتابیس برنامه‌های دیگر دست نمی‌زند.\n\n'

[[ $EUID -eq 0 ]] || die "لطفاً دستور نصب را با sudo اجرا کنید."
[[ -t 0 ]] || die "این نصب‌کننده تعاملی است؛ آن را مستقیماً در ترمینال اجرا کنید."

need_cmd id
need_cmd grep
need_cmd getent
need_cmd groupadd
need_cmd useradd
need_cmd usermod
need_cmd tr

if [[ ! -r /etc/os-release ]]; then die "تشخیص سیستم‌عامل ممکن نیست."; fi
. /etc/os-release
case "${ID:-}" in
  ubuntu|debian) ;;
  *) die "فعلاً فقط Ubuntu و Debian پشتیبانی می‌شوند."; ;;
esac
[[ -d /run/systemd/system ]] || die "این سیستم از systemd استفاده نمی‌کند؛ نصب خودکار ممکن نیست."

if systemctl is-active --quiet glassi-bot.service; then
  die "سرویس Glassi Bot از قبل در حال اجراست؛ ابتدا وضعیت نصب فعلی را بررسی کنید."
fi

if [[ -e "$SERVICE_FILE" ]]; then
  grep -qF "WorkingDirectory=$INSTALL_DIR" "$SERVICE_FILE" &&
  grep -qF "User=$SERVICE_USER" "$SERVICE_FILE" ||
    die "سرویسی با نام glassi-bot.service وجود دارد و متعلق به این نصب‌کننده نیست؛ برای جلوگیری از تداخل متوقف شد."
fi

if [[ -e "$INSTALL_DIR" ]]; then
  need_cmd git
  [[ -d "$INSTALL_DIR/.git" ]] || die "$INSTALL_DIR از قبل وجود دارد اما مخزن Git نیست؛ هیچ فایلی تغییر نکرد."
  git -C "$INSTALL_DIR" remote get-url origin | grep -qF "SherlookHolmz/Glassi-bot" ||
    die "پوشه نصب موجود به مخزن رسمی Glassi Bot متصل نیست؛ برای جلوگیری از بازنویسی متوقف شد."
  [[ -z "$(git -C "$INSTALL_DIR" status --porcelain)" ]] ||
    die "در پوشه پروژه تغییرات ذخیره‌نشده وجود دارد؛ ابتدا از آن‌ها نسخه پشتیبان بگیرید."
fi

printf '\n'
info "بررسی منابع و ابزارهای لازم..."
need_cmd apt-get
need_cmd systemctl
need_cmd runuser

if ! command -v git >/dev/null 2>&1 || ! command -v python3 >/dev/null 2>&1 || ! python3 -m venv --help >/dev/null 2>&1; then
  info "در حال نصب پیش‌نیازهای Python و Git..."
  export NEEDRESTART_MODE=l
  apt-get update
  DEBIAN_FRONTEND=noninteractive apt-get install -y git python3 python3-venv
else
  ok "Python و محیط مجازی آماده‌اند."
fi

if ! getent group "$SERVICE_GROUP" >/dev/null 2>&1; then
  groupadd --system "$SERVICE_GROUP"
fi
if ! id "$SERVICE_USER" >/dev/null 2>&1; then
  useradd --system --gid "$SERVICE_GROUP" --home-dir "$DATA_DIR" --no-create-home --shell /usr/sbin/nologin "$SERVICE_USER"
  ok "کاربر محدود و اختصاصی ساخته شد."
else
  id -nG "$SERVICE_USER" | tr " " "\\n" | grep -qx "$SERVICE_GROUP" || usermod -a -G "$SERVICE_GROUP" "$SERVICE_USER"
  ok "کاربر اختصاصی از قبل وجود دارد."
fi

install -d -o "$SERVICE_USER" -g "$SERVICE_GROUP" -m 0750 "$DATA_DIR"

if [[ ! -d "$INSTALL_DIR/.git" ]]; then
  info "در حال دریافت فایل‌های Glassi Bot..."
  git clone --depth 1 --branch "$BRANCH" "$REPO_URL" "$INSTALL_DIR"
else
  info "در حال به‌روزرسانی فایل‌های پروژه..."
  git -C "$INSTALL_DIR" fetch --depth 1 origin "$BRANCH"
  git -C "$INSTALL_DIR" checkout -B "$BRANCH" FETCH_HEAD
fi
chown -R "$SERVICE_USER:$SERVICE_GROUP" "$INSTALL_DIR" "$DATA_DIR"

info "در حال آماده‌سازی Python و نصب کتابخانه‌ها..."
if [[ ! -x "$INSTALL_DIR/.venv/bin/python" ]]; then
  runuser -u "$SERVICE_USER" -- python3 -m venv "$INSTALL_DIR/.venv"
fi
runuser -u "$SERVICE_USER" -- "$INSTALL_DIR/.venv/bin/python" -m pip install --disable-pip-version-check --no-cache-dir "$INSTALL_DIR"
runuser -u "$SERVICE_USER" -- "$INSTALL_DIR/.venv/bin/python" -m pip check

if [[ ! -f "$ENV_FILE" ]]; then
  printf '\n%sاطلاعات اولیه ربات%s\n' "$BLUE" "$RESET"
  printf 'توکن را از ربات @BotFather دریافت کنید. هنگام تایپ، توکن نمایش داده نمی‌شود.\n'
  while :; do
    read -r -s -p "توکن ربات تلگرام: " BOT_TOKEN
    printf '\n'
    [[ "$BOT_TOKEN" =~ ^[0-9]{6,}:[A-Za-z0-9_-]{20,}$ ]] && break
    warn "قالب توکن معتبر به نظر نمی‌رسد؛ دوباره وارد کنید."
  done

  while :; do
    read -r -p "شناسه عددی تلگرام مالک (از @userinfobot): " OWNER_ID
    [[ "$OWNER_ID" =~ ^[0-9]{5,15}$ ]] && break
    warn "شناسه باید فقط شامل ارقام باشد؛ دوباره وارد کنید."
  done

  FERNET_KEY="$(runuser -u "$SERVICE_USER" -- "$INSTALL_DIR/.venv/bin/python" -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())')"
  install -d -o root -g "$SERVICE_GROUP" -m 0750 "$CONFIG_DIR"
  umask 077
  cat > "$ENV_FILE" <<EOF
APP_ENV=production
LOG_LEVEL=INFO
TELEGRAM_BOT_TOKEN=$BOT_TOKEN
OWNER_TELEGRAM_ID=$OWNER_ID
FERNET_KEY=$FERNET_KEY
DATABASE_URL=sqlite+aiosqlite:////var/lib/glassi-bot/glassi.db
WEB_ENABLED=false
WEB_HOST=127.0.0.1
WEB_PORT=8080
MAX_CONCURRENT_UPDATES=4
FSM_MAX_DATA_BYTES=65536
POLLING_TIMEOUT=20
SHUTDOWN_TIMEOUT_SECONDS=20
EOF
  chown root:"$SERVICE_GROUP" "$ENV_FILE"
  chmod 0640 "$ENV_FILE"
  unset BOT_TOKEN OWNER_ID FERNET_KEY
  ok "تنظیمات محرمانه با دسترسی محدود ذخیره شد."
else
  warn "فایل تنظیمات قبلی پیدا شد؛ برای حفظ توکن و کلید قبلی، آن را بازنویسی نمی‌کنیم."
  chown root:"$SERVICE_GROUP" "$CONFIG_DIR" "$ENV_FILE"
  chmod 0750 "$CONFIG_DIR"
  chmod 0640 "$ENV_FILE"
fi

info "در حال بررسی تنظیمات..."
runuser -u "$SERVICE_USER" -- bash -c '
  set -a
  . "$1"
  set +a
  cd "$2"
  exec "$2/.venv/bin/python" -m app --check-config
' _ "$ENV_FILE" "$INSTALL_DIR"

if [[ -f "$DATA_DIR/glassi.db" ]]; then
  info "در حال تهیه نسخه پشتیبان از دیتابیس موجود..."
  BACKUP_DIR="$DATA_DIR/backups"
  install -d -o "$SERVICE_USER" -g "$SERVICE_GROUP" -m 0700 "$BACKUP_DIR"
  BACKUP_FILE="$BACKUP_DIR/glassi-$(date +%Y%m%d-%H%M%S).db"
  runuser -u "$SERVICE_USER" -- "$INSTALL_DIR/.venv/bin/python" -c '
import sqlite3, sys
source = sqlite3.connect(sys.argv[1])
target = sqlite3.connect(sys.argv[2])
source.backup(target)
target.close()
source.close()
' "$DATA_DIR/glassi.db" "$BACKUP_FILE"
  ok "نسخه پشتیبان دیتابیس ذخیره شد."
fi

info "در حال آماده‌سازی دیتابیس..."
runuser -u "$SERVICE_USER" -- bash -c '
  set -a
  . "$1"
  set +a
  cd "$2"
  exec "$2/.venv/bin/alembic" upgrade head
' _ "$ENV_FILE" "$INSTALL_DIR"

info "در حال نصب سرویس اجرای خودکار..."
install -o root -g root -m 0644 "$INSTALL_DIR/deploy/systemd/glassi-bot.service" "$SERVICE_FILE"
systemctl daemon-reload
systemctl enable --now glassi-bot.service

sleep 5
RESTARTS="$(systemctl show -p NRestarts --value glassi-bot.service)"
if systemctl is-active --quiet glassi-bot.service && [[ "$RESTARTS" == "0" ]]; then
  ok "سرویس Glassi Bot فعال است."
else
  systemctl --no-pager --full status glassi-bot.service || true
  die "سرویس فعال نشد؛ گزارش: journalctl -u glassi-bot -n 50 --no-pager"
fi

printf '\n%s========================================%s\n' "$GREEN" "$RESET"
printf '%s نصب Glassi Bot با موفقیت تمام شد! %s\n' "$GREEN" "$RESET"
printf 'برای دیدن وضعیت:  systemctl status glassi-bot\n'
printf 'برای دیدن گزارش:  journalctl -u glassi-bot -f\n'
printf 'برای توقف ربات:   systemctl stop glassi-bot\n'
printf '\nاکنون در تلگرام به ربات خود پیام /start بدهید.\n'
