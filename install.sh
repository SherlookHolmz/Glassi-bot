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

# Trust this path for these Git commands only; do not change global Git settings.
git_in_install_dir() { git -c "safe.directory=$INSTALL_DIR" -C "$INSTALL_DIR" "$@"; }

RED=$'\033[31m'
GREEN=$'\033[32m'
YELLOW=$'\033[33m'
BLUE=$'\033[34m'
RESET=$'\033[0m'

info() { printf '%s[INFO]%s %s\n' "$BLUE" "$RESET" "$*"; }
ok() { printf '%s[OK]%s %s\n' "$GREEN" "$RESET" "$*"; }
warn() { printf '%s[WARN]%s %s\n' "$YELLOW" "$RESET" "$*"; }
die() { printf '%s[ERROR]%s %s\n' "$RED" "$RESET" "$*" >&2; exit 1; }
need_cmd() { command -v "$1" >/dev/null 2>&1 || die "Required command not found: $1"; }

on_error() {
  local code=$?
  printf '\n%s[ERROR]%s Installation failed (exit code %s).\n' "$RED" "$RESET" "$code" >&2
  printf 'For details, run: journalctl -u glassi-bot -n 50 --no-pager\n' >&2
  exit "$code"
}
trap on_error ERR

clear 2>/dev/null || true
printf '%s\n' "========================================"
printf '%s\n' "       Glassi Bot - Easy Installer"
printf '%s\n' "========================================"
printf '\nThis installer keeps Glassi Bot in its own directory.\n'
printf 'It does not change your web server, ports 80/443, firewall, or other databases.\n\n'

[[ $EUID -eq 0 ]] || die "Please run this installer as root or with sudo."
[[ -t 0 ]] || die "This installer needs an interactive terminal. Run it directly in your terminal."

need_cmd id
need_cmd grep
need_cmd getent
need_cmd groupadd
need_cmd useradd
need_cmd usermod
need_cmd tr

if [[ ! -r /etc/os-release ]]; then die "Could not detect the operating system."; fi
. /etc/os-release
case "${ID:-}" in
  ubuntu|debian) ;;
  *) die "Only Ubuntu and Debian are supported."; ;;
esac
[[ -d /run/systemd/system ]] || die "systemd is not available. Automatic installation cannot continue."

if systemctl is-active --quiet glassi-bot.service; then
  die "Glassi Bot is already running. Check the current installation before continuing."
fi

if [[ -e "$SERVICE_FILE" ]]; then
  grep -qF "WorkingDirectory=$INSTALL_DIR" "$SERVICE_FILE" &&
  grep -qF "User=$SERVICE_USER" "$SERVICE_FILE" ||
    die "glassi-bot.service already exists and does not belong to this installer. Stopping to avoid conflicts."
fi

if [[ -e "$INSTALL_DIR" ]]; then
  need_cmd git
  [[ -d "$INSTALL_DIR/.git" ]] || die "$INSTALL_DIR already exists but is not a Git repository. No files were changed."
  git_in_install_dir remote get-url origin | grep -qF "SherlookHolmz/Glassi-bot" ||
    die "The existing folder is not connected to the official Glassi Bot repository. Stopping to protect its files."
  [[ -z "$(git_in_install_dir status --porcelain)" ]] ||
    die "The project folder has local changes. Back them up or commit them before continuing."
fi

printf '\n'
info "Checking system requirements..."
need_cmd apt-get
need_cmd systemctl
need_cmd runuser

if ! command -v git >/dev/null 2>&1 || ! command -v python3 >/dev/null 2>&1 || ! python3 -m venv --help >/dev/null 2>&1; then
  info "Installing Python and Git requirements..."
  export NEEDRESTART_MODE=l
  apt-get update
  DEBIAN_FRONTEND=noninteractive apt-get install -y git python3 python3-venv
else
  ok "Python and the virtual environment are ready."
fi

PYTHON_VERSION="$(python3 -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')"
if ! python3 -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)'; then
  die "Python 3.11 or newer is required (found $PYTHON_VERSION). Install a supported Python version, then run this installer again."
fi
ok "Python $PYTHON_VERSION meets the minimum requirement."

if ! getent group "$SERVICE_GROUP" >/dev/null 2>&1; then
  groupadd --system "$SERVICE_GROUP"
fi
if ! id "$SERVICE_USER" >/dev/null 2>&1; then
  useradd --system --gid "$SERVICE_GROUP" --home-dir "$DATA_DIR" --no-create-home --shell /usr/sbin/nologin "$SERVICE_USER"
  ok "Created the dedicated service user."
else
  id -nG "$SERVICE_USER" | tr " " "\\n" | grep -qx "$SERVICE_GROUP" || usermod -a -G "$SERVICE_GROUP" "$SERVICE_USER"
  ok "The dedicated service user already exists."
fi

install -d -o "$SERVICE_USER" -g "$SERVICE_GROUP" -m 0750 "$DATA_DIR"

if [[ ! -d "$INSTALL_DIR/.git" ]]; then
  info "Downloading Glassi Bot..."
  git clone --depth 1 --branch "$BRANCH" "$REPO_URL" "$INSTALL_DIR"
else
  info "Updating Glassi Bot files..."
  git_in_install_dir fetch --depth 1 origin "$BRANCH"
  git_in_install_dir checkout -B "$BRANCH" FETCH_HEAD
fi
# Keep application source and Git metadata owned by root. The bot process
# must not be able to alter code that a future root-run update will execute.
chown -R root:root "$INSTALL_DIR"
chmod -R go-w "$INSTALL_DIR"
chown "$SERVICE_USER:$SERVICE_GROUP" "$DATA_DIR"

info "Setting up Python and installing packages..."
install -d -o "$SERVICE_USER" -g "$SERVICE_GROUP" -m 0750 "$INSTALL_DIR/.venv"
chown -R "$SERVICE_USER:$SERVICE_GROUP" "$INSTALL_DIR/.venv"
if [[ ! -x "$INSTALL_DIR/.venv/bin/python" ]]; then
  runuser -u "$SERVICE_USER" -- python3 -m venv "$INSTALL_DIR/.venv"
fi
runuser -u "$SERVICE_USER" -- "$INSTALL_DIR/.venv/bin/python" -m pip install --disable-pip-version-check --no-cache-dir "$INSTALL_DIR"
runuser -u "$SERVICE_USER" -- "$INSTALL_DIR/.venv/bin/python" -m pip check

if [[ ! -f "$ENV_FILE" ]]; then
  printf '\n%sBot setup%s\n' "$BLUE" "$RESET"
  printf 'Get your bot token from @BotFather. Your token stays hidden while typing.\n'
  while :; do
    read -r -s -p "Telegram bot token: " BOT_TOKEN
    printf '\n'
    [[ "$BOT_TOKEN" =~ ^[0-9]{6,}:[A-Za-z0-9_-]{20,}$ ]] && break
    warn "This token format looks invalid. Please try again."
  done

  while :; do
    read -r -p "Owner Telegram user ID (from @userinfobot): " OWNER_ID
    [[ "$OWNER_ID" =~ ^[0-9]{5,15}$ ]] && break
    warn "The ID must contain digits only. Please try again."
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
  ok "Saved private settings with restricted permissions."
else
  warn "Existing settings found. Keeping the current token and encryption key."
  chown root:"$SERVICE_GROUP" "$CONFIG_DIR" "$ENV_FILE"
  chmod 0750 "$CONFIG_DIR"
  chmod 0640 "$ENV_FILE"
fi

info "Checking configuration..."
runuser -u "$SERVICE_USER" -- bash -c '
  set -a
  . "$1"
  set +a
  cd "$2"
  exec "$2/.venv/bin/python" -m app --check-config
' _ "$ENV_FILE" "$INSTALL_DIR"

if [[ -f "$DATA_DIR/glassi.db" ]]; then
  info "Backing up the existing database..."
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
  ok "Database backup created."
fi

info "Preparing the database..."
runuser -u "$SERVICE_USER" -- bash -c '
  set -a
  . "$1"
  set +a
  cd "$2"
  exec "$2/.venv/bin/alembic" upgrade head
' _ "$ENV_FILE" "$INSTALL_DIR"

info "Installing the background service..."
install -o root -g root -m 0644 "$INSTALL_DIR/deploy/systemd/glassi-bot.service" "$SERVICE_FILE"
systemctl daemon-reload
systemctl enable --now glassi-bot.service

sleep 5
ACTIVE_STATE="$(systemctl show -p ActiveState --value glassi-bot.service)"
SUB_STATE="$(systemctl show -p SubState --value glassi-bot.service)"
MAIN_PID="$(systemctl show -p MainPID --value glassi-bot.service)"
RESTARTS="$(systemctl show -p NRestarts --value glassi-bot.service)"

if [[ "$ACTIVE_STATE" == "active" && "$SUB_STATE" == "running" && "$MAIN_PID" =~ ^[1-9][0-9]*$ ]]; then
  ok "Glassi Bot is running (PID $MAIN_PID)."
  if [[ "$RESTARTS" =~ ^[0-9]+$ ]] && (( RESTARTS > 0 )); then
    warn "The service restarted $RESTARTS time(s) during startup. Review its logs to confirm stability."
    warn "Logs: journalctl -u glassi-bot -n 100 --no-pager"
  fi
else
  systemctl --no-pager --full status glassi-bot.service || true
  die "The service is not in a healthy running state. Check: journalctl -u glassi-bot -n 50 --no-pager"
fi

printf '\n%s========================================%s\n' "$GREEN" "$RESET"
printf '%s Glassi Bot was installed successfully! %s\n' "$GREEN" "$RESET"
printf 'Check status:  systemctl status glassi-bot\n'
printf 'View logs:     journalctl -u glassi-bot -f\n'
printf 'Stop the bot:  systemctl stop glassi-bot\n'
printf '\nNow open your bot in Telegram and send /start.\n'
