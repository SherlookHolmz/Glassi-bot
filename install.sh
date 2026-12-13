#!/usr/bin/env bash
set -Eeuo pipefail

# Glassi Bot interactive installer for Ubuntu/Debian + systemd + Python 3.11+.
# No web-server, firewall, inbound-port, or third-party database changes.

readonly REPO_URL="https://github.com/SherlookHolmz/Glassi-bot.git"
readonly BRANCH="feature/giveaways-scheduler-gemini"
readonly INSTALL_DIR="/opt/glassi-bot"
readonly DATA_DIR="/var/lib/glassi-bot"
readonly CONFIG_DIR="/etc/glassi-bot"
readonly ENV_FILE="${CONFIG_DIR}/glassi-bot.env"
readonly SERVICE_FILE="/etc/systemd/system/glassi-bot.service"
readonly SERVICE_USER="glassi-bot"
readonly SERVICE_GROUP="glassi-bot"

LANGUAGE="en"
SERVICE_WAS_ACTIVE=0
CURRENT_STEP=0

t() {
  case "${LANGUAGE}:$1" in
    en:tagline) printf '%s' "Telegram Publishing Studio" ;;
    fa:tagline) printf '%s' "استودیوی مدیریت و انتشار محتوای تلگرام" ;;
    en:select_language|fa:select_language) printf '%s' "Choose your terminal language / زبان ترمینال را انتخاب کنید" ;;
    en:welcome) printf '%s' "Welcome to the Glassi Bot deployment wizard." ;;
    fa:welcome) printf '%s' "به راه‌انداز نصب Glassi Bot خوش آمدید." ;;
    en:scope) printf '%s' "Glassi Bot is installed separately. Existing web servers, ports 80/443, firewalls, and other databases are not changed." ;;
    fa:scope) printf '%s' "Glassi Bot در مسیری مستقل نصب می‌شود و وب‌سرورها، پورت‌های ۸۰/۴۴۳، فایروال و دیتابیس برنامه‌های دیگر را تغییر نمی‌دهد." ;;
    en:root) printf '%s' "Run this installer as root or with sudo." ;;
    fa:root) printf '%s' "این نصب‌کننده را با root یا sudo اجرا کنید." ;;
    en:terminal) printf '%s' "An interactive terminal is required. Download the script and run it directly in your terminal." ;;
    fa:terminal) printf '%s' "اجرای نصب‌کننده به ترمینال تعاملی نیاز دارد؛ فایل را دانلود و مستقیماً در ترمینال اجرا کنید." ;;
    en:checking) printf '%s' "Checking operating system and system requirements..." ;;
    fa:checking) printf '%s' "در حال بررسی سیستم‌عامل و پیش‌نیازها..." ;;
    en:unsupported) printf '%s' "Only Ubuntu and Debian are supported." ;;
    fa:unsupported) printf '%s' "فعلاً فقط Ubuntu و Debian پشتیبانی می‌شوند." ;;
    en:systemd) printf '%s' "systemd is required for the managed service." ;;
    fa:systemd) printf '%s' "برای نصب سرویس، وجود systemd الزامی است." ;;
    en:install_deps) printf '%s' "Installing Git and Python virtual-environment support..." ;;
    fa:install_deps) printf '%s' "در حال نصب Git و پیش‌نیازهای محیط مجازی Python..." ;;
    en:python_old) printf '%s' "Python 3.11 or newer is required. Found: " ;;
    fa:python_old) printf '%s' "Python نسخه 3.11 یا جدیدتر لازم است. نسخه فعلی: " ;;
    en:python_ok) printf '%s' "Python " ;;
    fa:python_ok) printf '%s' "نسخه Python " ;;
    en:git_ok) printf '%s' "Git is ready." ;;
    fa:git_ok) printf '%s' "Git آماده است." ;;
    en:repo_check) printf '%s' "Checking the existing installation and Git working tree..." ;;
    fa:repo_check) printf '%s' "در حال بررسی نصب قبلی و وضعیت فایل‌های Git..." ;;
    en:repo_wrong) printf '%s' "The existing directory is not connected to the official Glassi Bot repository. Nothing was changed." ;;
    fa:repo_wrong) printf '%s' "پوشه موجود به مخزن رسمی Glassi Bot متصل نیست؛ هیچ فایلی تغییر نکرد." ;;
    en:repo_dirty) printf '%s' "Local changes were found in /opt/glassi-bot. Back them up or commit them before updating." ;;
    fa:repo_dirty) printf '%s' "در مسیر /opt/glassi-bot تغییرات محلی پیدا شد. پیش از به‌روزرسانی پشتیبان بگیرید یا commit کنید." ;;
    en:user) printf '%s' "Preparing the restricted service account..." ;;
    fa:user) printf '%s' "در حال آماده‌سازی کاربر محدود سرویس..." ;;
    en:stop) printf '%s' "Stopping the running service for a safe update..." ;;
    fa:stop) printf '%s' "برای به‌روزرسانی امن، سرویس در حال اجرا متوقف می‌شود..." ;;
    en:clone) printf '%s' "Downloading Glassi Bot..." ;;
    fa:clone) printf '%s' "در حال دریافت Glassi Bot..." ;;
    en:update) printf '%s' "Updating Glassi Bot..." ;;
    fa:update) printf '%s' "در حال به‌روزرسانی Glassi Bot..." ;;
    en:python_setup) printf '%s' "Creating the isolated Python environment and installing dependencies..." ;;
    fa:python_setup) printf '%s' "در حال ساخت محیط مجزای Python و نصب کتابخانه‌ها..." ;;
    en:bot_setup) printf '%s' "BOT CONFIGURATION" ;;
    fa:bot_setup) printf '%s' "تنظیمات ربات" ;;
    en:bot_setup_help) printf '%s' "Create a bot with @BotFather. Your token stays hidden while typing." ;;
    fa:bot_setup_help) printf '%s' "از طریق @BotFather ربات بسازید. هنگام واردکردن توکن، متن آن نمایش داده نمی‌شود." ;;
    en:token_prompt) printf '%s' "Telegram bot token: " ;;
    fa:token_prompt) printf '%s' "توکن ربات تلگرام: " ;;
    en:token_invalid) printf '%s' "The token format looks invalid. Please try again." ;;
    fa:token_invalid) printf '%s' "قالب توکن معتبر نیست؛ دوباره تلاش کنید." ;;
    en:owner_prompt) printf '%s' "Owner Telegram numeric user ID (from @userinfobot): " ;;
    fa:owner_prompt) printf '%s' "شناسه عددی تلگرام مالک (از @userinfobot): " ;;
    en:owner_invalid) printf '%s' "Enter a numeric Telegram user ID (5–15 digits)." ;;
    fa:owner_invalid) printf '%s' "شناسه تلگرام باید عددی و بین ۵ تا ۱۵ رقم باشد." ;;
    en:gemini_prompt) printf '%s' "Google Gemini API key (input hidden; leave blank to configure later): " ;;
    fa:gemini_prompt) printf '%s' "کلید API جمنای گوگل (هنگام تایپ مخفی است؛ برای تنظیم بعدی خالی بگذار): " ;;
    en:gemini_saved) printf '%s' "Gemini key saved in the protected server configuration." ;;
    fa:gemini_saved) printf '%s' "کلید جمنای در تنظیمات محافظت‌شده سرور ذخیره شد." ;;
    en:gemini_skipped) printf '%s' "Gemini was left disabled. You can add its key to the protected environment file later." ;;
    fa:gemini_skipped) printf '%s' "جمنای فعلاً غیرفعال ماند؛ بعداً می‌توانی کلید را به فایل تنظیمات امن اضافه کنی." ;;
    en:secrets_keep) printf '%s' "Existing secrets found. The current token and encryption key will be preserved." ;;
    fa:secrets_keep) printf '%s' "تنظیمات محرمانه قبلی پیدا شد؛ توکن و کلید رمزنگاری فعلی حفظ می‌شوند." ;;
    en:secrets_saved) printf '%s' "Protected configuration saved." ;;
    fa:secrets_saved) printf '%s' "تنظیمات محرمانه با دسترسی محدود ذخیره شد." ;;
    en:config) printf '%s' "Validating the bot configuration..." ;;
    fa:config) printf '%s' "در حال اعتبارسنجی تنظیمات ربات..." ;;
    en:backup) printf '%s' "Creating a consistent SQLite backup before database migrations..." ;;
    fa:backup) printf '%s' "در حال تهیه نسخه پشتیبان یکپارچه از SQLite پیش از migration..." ;;
    en:backup_done) printf '%s' "Database backup created: " ;;
    fa:backup_done) printf '%s' "نسخه پشتیبان دیتابیس ساخته شد: " ;;
    en:migrate) printf '%s' "Applying database migrations..." ;;
    fa:migrate) printf '%s' "در حال اعمال migrationهای دیتابیس..." ;;
    en:service_setup) printf '%s' "Installing and starting the system service..." ;;
    fa:service_setup) printf '%s' "در حال نصب و راه‌اندازی سرویس سیستم..." ;;
    en:service_ok) printf '%s' "Glassi Bot is running. Process ID: " ;;
    fa:service_ok) printf '%s' "Glassi Bot در حال اجراست. شناسه فرایند: " ;;
    en:restart_warning) printf '%s' "The service restarted during startup. Review the logs to confirm stability." ;;
    fa:restart_warning) printf '%s' "سرویس هنگام شروع مجدداً راه‌اندازی شده است؛ برای اطمینان از پایداری گزارش‌ها را بررسی کنید." ;;
    en:service_failed) printf '%s' "The service is not running correctly." ;;
    fa:service_failed) printf '%s' "سرویس به‌درستی اجرا نشده است." ;;
    en:complete) printf '%s' "INSTALLATION COMPLETE" ;;
    fa:complete) printf '%s' "نصب با موفقیت کامل شد" ;;
    en:complete_body) printf '%s' "Glassi Bot has been installed and enabled on this server." ;;
    fa:complete_body) printf '%s' "Glassi Bot روی این سرور نصب و برای اجرای خودکار فعال شد." ;;
    en:next) printf '%s' "NEXT STEPS" ;;
    fa:next) printf '%s' "مراحل بعدی" ;;
    en:open_bot) printf '%s' "1. Open your bot in Telegram and send /start." ;;
    fa:open_bot) printf '%s' "۱. ربات خود را در تلگرام باز کنید و دستور /start را بفرستید." ;;
    en:choose_bot_language) printf '%s' "2. Choose Persian or English from the bot's Language menu." ;;
    fa:choose_bot_language) printf '%s' "۲. از منوی زبان ربات، فارسی یا انگلیسی را انتخاب کنید." ;;
    en:status) printf '%s' "Status:  sudo systemctl status glassi-bot" ;;
    fa:status) printf '%s' "وضعیت:  sudo systemctl status glassi-bot" ;;
    en:logs) printf '%s' "Logs:    sudo journalctl -u glassi-bot -f" ;;
    fa:logs) printf '%s' "گزارش:   sudo journalctl -u glassi-bot -f" ;;
    en:stop_cmd) printf '%s' "Stop:    sudo systemctl stop glassi-bot" ;;
    fa:stop_cmd) printf '%s' "توقف:    sudo systemctl stop glassi-bot" ;;
    en:failed) printf '%s' "Installation failed (exit code " ;;
    fa:failed) printf '%s' "نصب ناموفق بود (کد خطا " ;;
    en:restore) printf '%s' "Attempting to restart the previously running service..." ;;
    fa:restore) printf '%s' "در حال تلاش برای راه‌اندازی مجدد سرویس قبلی..." ;;
    en:logs_hint) printf '%s' "Logs: sudo journalctl -u glassi-bot -n 100 --no-pager" ;;
    fa:logs_hint) printf '%s' "گزارش: sudo journalctl -u glassi-bot -n 100 --no-pager" ;;
    *) printf '%s' "$1" ;;
  esac
}

if [[ $EUID -ne 0 ]]; then printf '[ERROR] %s\n' "$(t root)" >&2; exit 1; fi
if [[ ! -t 0 ]]; then printf '[ERROR] %s\n' "$(t terminal)" >&2; exit 1; fi

printf '\n%s\n' "$(t select_language)"
printf '  [1] English (default)\n  [2] فارسی\n'
read -r -p "  Select [1/2]: " LANGUAGE_CHOICE
case "${LANGUAGE_CHOICE:-1}" in
  1|"") LANGUAGE="en" ;;
  2) LANGUAGE="fa" ;;
  *) printf 'Invalid selection. English will be used.\n'; LANGUAGE="en" ;;
esac

if [[ -t 1 && -z "${NO_COLOR:-}" ]]; then
  C_RESET=$'\033[0m'; C_BOLD=$'\033[1m'; C_DIM=$'\033[2m'
  C_CYAN=$'\033[36m'; C_BLUE=$'\033[34m'; C_GREEN=$'\033[32m'
  C_YELLOW=$'\033[33m'; C_RED=$'\033[31m'; C_WHITE=$'\033[97m'
else
  C_RESET=""; C_BOLD=""; C_DIM=""; C_CYAN=""; C_BLUE=""
  C_GREEN=""; C_YELLOW=""; C_RED=""; C_WHITE=""
fi

info() { printf '%s  i  %s%s\n' "$C_CYAN" "$*" "$C_RESET"; }
ok() { printf '%s  ✓  %s%s\n' "$C_GREEN" "$*" "$C_RESET"; }
warn() { printf '%s  !  %s%s\n' "$C_YELLOW" "$*" "$C_RESET"; }
restore_previous_service() {
  if [[ "$SERVICE_WAS_ACTIVE" == "1" && -f "$SERVICE_FILE" ]]; then
    warn "$(t restore)"
    systemctl start glassi-bot.service >/dev/null 2>&1 || true
    SERVICE_WAS_ACTIVE=0
  fi
}
die() {
  printf '%s  ✗  %s%s\n' "$C_RED" "$*" "$C_RESET" >&2
  restore_previous_service
  exit 1
}
step() {
  CURRENT_STEP=$((CURRENT_STEP + 1))
  printf '\n%s[%02d] %s%s\n' "$C_BOLD$C_BLUE" "$CURRENT_STEP" "$1" "$C_RESET"
}
need_cmd() { command -v "$1" >/dev/null 2>&1 || die "Required command not found: $1"; }
git_in_install_dir() { git -c "safe.directory=$INSTALL_DIR" -C "$INSTALL_DIR" "$@"; }

on_error() {
  local code=$?
  trap - ERR
  printf '\n%s  ✗  %s%s%d).\n' "$C_RED" "$(t failed)" "$C_RESET" "$code" >&2
  restore_previous_service
  printf '%s\n' "$(t logs_hint)" >&2
  exit "$code"
}
trap on_error ERR

if [[ -n "${TERM:-}" && "$TERM" != "dumb" ]]; then clear 2>/dev/null || true; fi

printf '%s\n' "${C_CYAN}╭──────────────────────────────────────────────────────────────╮${C_RESET}"
printf '%s\n' "${C_CYAN}│${C_RESET}  ${C_BOLD}${C_WHITE}GLASSI BOT${C_RESET}  ${C_DIM}DEPLOYMENT WIZARD${C_RESET}                          ${C_CYAN}│${C_RESET}"
printf '%s\n' "${C_CYAN}│${C_RESET}  $(t tagline)"
printf '%s\n' "${C_CYAN}╰──────────────────────────────────────────────────────────────╯${C_RESET}"
printf '\n%s\n%s\n\n' "$(t welcome)" "$(t scope)"

step "$(t checking)"
need_cmd apt-get; need_cmd systemctl; need_cmd runuser; need_cmd id
need_cmd getent; need_cmd groupadd; need_cmd useradd; need_cmd usermod
need_cmd install; need_cmd grep; need_cmd tr; need_cmd date
[[ -r /etc/os-release ]] || die "Could not read /etc/os-release."
. /etc/os-release
case "${ID:-}" in ubuntu|debian) ;; *) die "$(t unsupported)" ;; esac
[[ -d /run/systemd/system ]] || die "$(t systemd)"

if [[ -e "$SERVICE_FILE" ]]; then
  grep -qF "WorkingDirectory=$INSTALL_DIR" "$SERVICE_FILE" &&
    grep -qF "User=$SERVICE_USER" "$SERVICE_FILE" ||
    die "glassi-bot.service already exists and does not belong to this installer. Stopping to protect other services."
fi

if [[ -e "$INSTALL_DIR" ]]; then
  need_cmd git
  [[ -d "$INSTALL_DIR/.git" ]] || die "$INSTALL_DIR already exists but is not a Git repository. No files were changed."
  git_in_install_dir remote get-url origin | grep -qF "SherlookHolmz/Glassi-bot" || die "$(t repo_wrong)"
  [[ -z "$(git_in_install_dir status --porcelain)" ]] || die "$(t repo_dirty)"
  ok "$(t repo_check)"
fi

if ! command -v git >/dev/null 2>&1 || ! command -v python3 >/dev/null 2>&1 ||
   ! python3 -m venv --help >/dev/null 2>&1; then
  step "$(t install_deps)"
  export NEEDRESTART_MODE=l
  apt-get update
  DEBIAN_FRONTEND=noninteractive apt-get install -y git python3 python3-venv
fi
need_cmd git; need_cmd python3
PYTHON_VERSION="$(python3 -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}")')"
if ! python3 -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)'; then
  die "$(t python_old)$PYTHON_VERSION"
fi
ok "$(t python_ok)$PYTHON_VERSION"; ok "$(t git_ok)"

step "$(t user)"
if ! getent group "$SERVICE_GROUP" >/dev/null 2>&1; then groupadd --system "$SERVICE_GROUP"; fi
if ! id "$SERVICE_USER" >/dev/null 2>&1; then
  useradd --system --gid "$SERVICE_GROUP" --home-dir "$DATA_DIR" --no-create-home --shell /usr/sbin/nologin "$SERVICE_USER"
else
  id -nG "$SERVICE_USER" | tr ' ' '\n' | grep -qx "$SERVICE_GROUP" ||
    usermod -a -G "$SERVICE_GROUP" "$SERVICE_USER"
fi
install -d -o "$SERVICE_USER" -g "$SERVICE_GROUP" -m 0750 "$DATA_DIR"

# SQLite's online backup API creates a consistent backup, including WAL data.
if [[ -f "$DATA_DIR/glassi.db" ]]; then
  install -d -o "$SERVICE_USER" -g "$SERVICE_GROUP" -m 0700 "$DATA_DIR/backups"
  BACKUP_FILE="$DATA_DIR/backups/glassi-$(date +%Y%m%d-%H%M%S).db"
  python3 - "$DATA_DIR/glassi.db" "$BACKUP_FILE" <<'PY'
import sqlite3
import sys

source = sqlite3.connect(sys.argv[1], timeout=30)
target = sqlite3.connect(sys.argv[2], timeout=30)
try:
    source.backup(target)
finally:
    target.close()
    source.close()
PY
  chown "$SERVICE_USER:$SERVICE_GROUP" "$BACKUP_FILE"
  chmod 0600 "$BACKUP_FILE"
  ok "$(t backup_done)$BACKUP_FILE"
fi

if systemctl is-active --quiet glassi-bot.service; then
  step "$(t stop)"
  SERVICE_WAS_ACTIVE=1
  systemctl stop glassi-bot.service
fi

step "$(t clone)"
if [[ ! -d "$INSTALL_DIR/.git" ]]; then
  git clone --depth 1 --branch "$BRANCH" "$REPO_URL" "$INSTALL_DIR"
else
  step "$(t update)"
  git_in_install_dir fetch --depth 1 origin "$BRANCH"
  git_in_install_dir checkout -B "$BRANCH" FETCH_HEAD
fi

# Root owns code and Git metadata. The bot account can write only to its venv/data.
chown -R root:root "$INSTALL_DIR"
chmod -R go-w "$INSTALL_DIR"
install -d -o "$SERVICE_USER" -g "$SERVICE_GROUP" -m 0750 "$INSTALL_DIR/.venv"
chown -R "$SERVICE_USER:$SERVICE_GROUP" "$INSTALL_DIR/.venv"
chown "$SERVICE_USER:$SERVICE_GROUP" "$DATA_DIR"

step "$(t python_setup)"
if [[ ! -x "$INSTALL_DIR/.venv/bin/python" ]]; then
  runuser -u "$SERVICE_USER" -- python3 -m venv "$INSTALL_DIR/.venv"
fi
VENV_PYTHON="$INSTALL_DIR/.venv/bin/python"
runuser -u "$SERVICE_USER" -- "$VENV_PYTHON" -m pip install --disable-pip-version-check --no-cache-dir "$INSTALL_DIR"
runuser -u "$SERVICE_USER" -- "$VENV_PYTHON" -m pip check

if [[ ! -f "$ENV_FILE" ]]; then
  step "$(t bot_setup)"
  printf '%s\n' "$(t bot_setup_help)"
  while :; do
    read -r -s -p "$(t token_prompt)" BOT_TOKEN; printf '\n'
    [[ "$BOT_TOKEN" =~ ^[0-9]{6,}:[A-Za-z0-9_-]{20,}$ ]] && break
    warn "$(t token_invalid)"
  done
  while :; do
    read -r -p "$(t owner_prompt)" OWNER_ID
    [[ "$OWNER_ID" =~ ^[0-9]{5,15}$ ]] && break
    warn "$(t owner_invalid)"
  done
  read -r -s -p "$(t gemini_prompt)" GEMINI_API_KEY; printf '\n'
  if [[ -n "$GEMINI_API_KEY" && ( ${#GEMINI_API_KEY} -lt 20 || "$GEMINI_API_KEY" =~ [[:space:]] ) ]]; then
    die "Gemini API key format looks invalid. Use the key from Google AI Studio."
  fi
  FERNET_KEY="$(runuser -u "$SERVICE_USER" -- "$VENV_PYTHON" -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())')"
  install -d -o root -g "$SERVICE_GROUP" -m 0750 "$CONFIG_DIR"
  OLD_UMASK="$(umask)"; umask 077
  cat > "$ENV_FILE" <<EOF
APP_ENV=production
LOG_LEVEL=INFO
TELEGRAM_BOT_TOKEN=$BOT_TOKEN
OWNER_TELEGRAM_ID=$OWNER_ID
FERNET_KEY=$FERNET_KEY
GEMINI_API_KEY=$GEMINI_API_KEY
DATABASE_URL=sqlite+aiosqlite:////var/lib/glassi-bot/glassi.db
WEB_ENABLED=false
WEB_HOST=127.0.0.1
WEB_PORT=8080
MAX_CONCURRENT_UPDATES=4
FSM_MAX_DATA_BYTES=65536
POLLING_TIMEOUT=20
SHUTDOWN_TIMEOUT_SECONDS=20
EOF
  umask "$OLD_UMASK"
  chown root:"$SERVICE_GROUP" "$ENV_FILE"; chmod 0640 "$ENV_FILE"
  unset BOT_TOKEN OWNER_ID FERNET_KEY
  if [[ -n "$GEMINI_API_KEY" ]]; then
    ok "$(t gemini_saved)"
  else
    warn "$(t gemini_skipped)"
  fi
  unset GEMINI_API_KEY
  ok "$(t secrets_saved)"
else
  warn "$(t secrets_keep)"
  install -d -o root -g "$SERVICE_GROUP" -m 0750 "$CONFIG_DIR"
  chown root:"$SERVICE_GROUP" "$ENV_FILE"; chmod 0640 "$ENV_FILE"
  if ! grep -q '^GEMINI_API_KEY=.' "$ENV_FILE"; then
    read -r -s -p "$(t gemini_prompt)" GEMINI_API_KEY; printf '\n'
    if [[ -n "$GEMINI_API_KEY" && ( ${#GEMINI_API_KEY} -lt 20 || "$GEMINI_API_KEY" =~ [[:space:]] ) ]]; then
      die "Gemini API key format looks invalid. Use the key from Google AI Studio."
    fi
    OLD_UMASK="$(umask)"; umask 077
    printf '\nGEMINI_API_KEY=%s\n' "$GEMINI_API_KEY" >> "$ENV_FILE"
    umask "$OLD_UMASK"
    unset GEMINI_API_KEY
    chown root:"$SERVICE_GROUP" "$ENV_FILE"; chmod 0640 "$ENV_FILE"
    ok "$(t gemini_saved)"
  fi
fi

step "$(t config)"
runuser -u "$SERVICE_USER" -- bash -c '
  set -a
  . "$1"
  set +a
  cd "$2"
  exec "$2/.venv/bin/python" -m app --check-config
' _ "$ENV_FILE" "$INSTALL_DIR"

if [[ -f "$DATA_DIR/glassi.db" && -z "${BACKUP_FILE:-}" ]]; then
  die "A database exists but its backup was not recorded. Refusing to run migrations."
fi

step "$(t migrate)"
runuser -u "$SERVICE_USER" -- bash -c '
  set -a
  . "$1"
  set +a
  cd "$2"
  exec "$2/.venv/bin/alembic" upgrade head
' _ "$ENV_FILE" "$INSTALL_DIR"

step "$(t service_setup)"
install -o root -g root -m 0644 "$INSTALL_DIR/deploy/systemd/glassi-bot.service" "$SERVICE_FILE"
install -o root -g root -m 0755 "$INSTALL_DIR/scripts/glassi" /usr/local/bin/glassi
systemctl daemon-reload
systemctl enable --now glassi-bot.service
sleep 5

ACTIVE_STATE="$(systemctl show -p ActiveState --value glassi-bot.service)"
SUB_STATE="$(systemctl show -p SubState --value glassi-bot.service)"
MAIN_PID="$(systemctl show -p MainPID --value glassi-bot.service)"
RESTARTS="$(systemctl show -p NRestarts --value glassi-bot.service)"
if [[ "$ACTIVE_STATE" == "active" && "$SUB_STATE" == "running" && "$MAIN_PID" =~ ^[1-9][0-9]*$ ]]; then
  SERVICE_WAS_ACTIVE=0
  ok "$(t service_ok)$MAIN_PID"
  if [[ "$RESTARTS" =~ ^[0-9]+$ ]] && (( RESTARTS > 0 )); then
    warn "$(t restart_warning)"
    warn "$(t logs_hint)"
  fi
else
  systemctl --no-pager --full status glassi-bot.service || true
  die "$(t service_failed)"
fi

printf '\n%s╭──────────────────────────────────────────────────────────────╮%s\n' "$C_GREEN" "$C_RESET"
printf '%s│  %s  %s│%s\n' "$C_GREEN" "$(t complete)" "$C_GREEN" "$C_RESET"
printf '%s╰──────────────────────────────────────────────────────────────╯%s\n' "$C_GREEN" "$C_RESET"
printf '\n%s\n%s\n%s\n\n' "$(t complete_body)" "$(t next)" "$(t open_bot)"
printf '%s\n' "$(t choose_bot_language)"
printf '\n  %s\n  %s\n  %s\n\n' "$(t status)" "$(t logs)" "$(t stop_cmd)"
