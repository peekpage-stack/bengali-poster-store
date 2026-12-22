#!/usr/bin/env bash
# ==============================================================================
# PeekPage — Secure Ubuntu VPS Backup Configuration Installer & Validator
# Usage:
#   sudo ./install_vps_config.sh [--force] [--validate-only]
# Security:
#   - Never uses chmod 777 or world-readable permissions on secrets
#   - Never creates an empty file and marks it valid
#   - Never prints credential values or secret contents
# ==============================================================================
set -Eeuo pipefail
umask 027

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TEMPLATE_FILE="${SCRIPT_DIR}/../config/backup_config.example"
RETENTION_TEMPLATE="${SCRIPT_DIR}/../config/retention_config.example"
CONFIG_DIR="/etc/peekpage-backup"
CONFIG_FILE="${CONFIG_DIR}/backup.conf"
RETENTION_FILE="${CONFIG_DIR}/retention.conf"
BACKUP_USER="peekpage-backup"
BACKUP_BASE="/var/backups/peekpage"
LOG_DIR="/var/log/peekpage-backup"
FORCE="false"
VALIDATE_ONLY="false"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --force) FORCE="true"; shift ;;
    --validate-only) VALIDATE_ONLY="true"; shift ;;
    --config) CONFIG_FILE="$2"; shift 2 ;;
    *) echo "ERROR: Unknown argument: $1" >&2; exit 2 ;;
  esac
done

REQUIRED_KEYS=(
  RESTIC_REPOSITORY
  RESTIC_PASSWORD_FILE
  POSTGRES_HOST
  POSTGRES_PORT
  POSTGRES_DB
  POSTGRES_USER
  MONGO_DB_NAME
  PEEKPAGE_MEDIA_DIR
  BACKUP_MANIFEST_DIR
  BACKUP_LOG_FILE
  BACKUP_LOCK_FILE
)

validate_config() {
  local target="$1"
  if [[ ! -e "$target" ]]; then
    echo "STATUS=MISSING"
    echo "MESSAGE=VPS backup configuration is not installed at ${target}."
    return 10
  fi
  if [[ ! -r "$target" ]]; then
    echo "STATUS=UNREADABLE"
    echo "MESSAGE=VPS backup configuration exists but cannot be read by the current user."
    return 11
  fi
  if [[ ! -s "$target" ]]; then
    echo "STATUS=INVALID"
    echo "MESSAGE=VPS backup configuration file is empty."
    return 12
  fi

  local missing=()
  for key in "${REQUIRED_KEYS[@]}"; do
    local line
    line="$(grep -E "^[[:space:]]*${key}=" "$target" | tail -n 1 || true)"
    local val="${line#*=}"
    val="${val%\"}"
    val="${val#\"}"
    val="${val%\'}"
    val="${val#\'}"
    val="$(echo "$val" | tr -d '[:space:]')"
    if [[ -z "$val" ]]; then
      missing+=("$key")
    fi
  done

  if (( ${#missing[@]} > 0 )); then
    echo "STATUS=INVALID"
    echo "MESSAGE=Missing or empty required keys: ${missing[*]}"
    return 12
  fi

  echo "STATUS=CONFIGURED"
  echo "MESSAGE=VPS backup configuration syntax and required keys validated."
  return 0
}

if [[ "$VALIDATE_ONLY" == "true" ]]; then
  validate_config "$CONFIG_FILE"
  exit $?
fi

if [[ "${EUID:-$(id -u)}" -ne 0 ]]; then
  echo "ERROR: Run this installer with sudo/root privileges." >&2
  exit 1
fi

# 1. Ensure dedicated backup service account exists
if ! id "$BACKUP_USER" >/dev/null 2>&1; then
  useradd --system --shell /usr/sbin/nologin --home-dir "$BACKUP_BASE" "$BACKUP_USER"
  echo "[OK] Created system account: ${BACKUP_USER}"
else
  echo "[OK] System account exists: ${BACKUP_USER}"
fi

# 2. Create protected directories with restrictive permissions (never 777)
mkdir -p "$CONFIG_DIR" "$LOG_DIR" \
  "${BACKUP_BASE}/restic-repo" \
  "${BACKUP_BASE}/staging" \
  "${BACKUP_BASE}/manifests" \
  "${BACKUP_BASE}/logs" \
  "${BACKUP_BASE}/locks" \
  "${BACKUP_BASE}/state" \
  "${BACKUP_BASE}/sync-export"

chown "root:${BACKUP_USER}" "$CONFIG_DIR"
chmod 750 "$CONFIG_DIR"

chown -R "${BACKUP_USER}:${BACKUP_USER}" "$BACKUP_BASE" "$LOG_DIR"
chmod 700 "$BACKUP_BASE" \
  "${BACKUP_BASE}/restic-repo" \
  "${BACKUP_BASE}/staging" \
  "${BACKUP_BASE}/manifests" \
  "${BACKUP_BASE}/logs" \
  "${BACKUP_BASE}/locks" \
  "${BACKUP_BASE}/state"
chmod 750 "${BACKUP_BASE}/sync-export" "$LOG_DIR"

# 3. Install backup.conf template if absent (or --force)
if [[ ! -f "$CONFIG_FILE" || "$FORCE" == "true" ]]; then
  if [[ ! -r "$TEMPLATE_FILE" ]]; then
    echo "ERROR: Template file missing: ${TEMPLATE_FILE}" >&2
    exit 1
  fi
  cp "$TEMPLATE_FILE" "$CONFIG_FILE"
  echo "[OK] Installed configuration template to ${CONFIG_FILE}"
else
  echo "[OK] Existing ${CONFIG_FILE} preserved (use --force to replace with template)."
fi

if [[ ! -f "$RETENTION_FILE" && -r "$RETENTION_TEMPLATE" ]]; then
  cp "$RETENTION_TEMPLATE" "$RETENTION_FILE"
  chown "root:${BACKUP_USER}" "$RETENTION_FILE"
  chmod 640 "$RETENTION_FILE"
fi

chown "root:${BACKUP_USER}" "$CONFIG_FILE"
chmod 640 "$CONFIG_FILE"

# 4. Verify readability by the dedicated backup account
if ! su -s /bin/sh "$BACKUP_USER" -c "test -r '${CONFIG_FILE}'"; then
  echo "STATUS=UNREADABLE"
  echo "ERROR: ${BACKUP_USER} cannot read ${CONFIG_FILE}. Check ownership and permissions." >&2
  exit 11
fi
echo "[OK] Verified ${BACKUP_USER} can read ${CONFIG_FILE}"

# 5. Validate required configuration keys (never prints secret values)
validate_config "$CONFIG_FILE"

echo ""
echo "Next steps before running live backups:"
echo "  1. Review/edit ${CONFIG_FILE} with your real DB names and paths."
echo "  2. Create ${CONFIG_DIR}/restic.pass (chmod 600, owner ${BACKUP_USER}) and save an offline recovery copy."
echo "  3. Create ${CONFIG_DIR}/.pgpass and ${CONFIG_DIR}/mongodump.conf (chmod 600, owner ${BACKUP_USER})."
echo "  4. Grant the Django service user group membership in '${BACKUP_USER}' ONLY if Django checks config readability (never give Django write access to restic-repo)."
echo "  5. Initialize Restic: sudo -u ${BACKUP_USER} env RESTIC_REPOSITORY=${BACKUP_BASE}/restic-repo RESTIC_PASSWORD_FILE=${CONFIG_DIR}/restic.pass restic init"
