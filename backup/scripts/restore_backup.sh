#!/usr/bin/env bash
# ==============================================================================
# PeekPage — Controlled Disaster Recovery / Restore Script
# Usage:
#   Isolated test restore (SAFE default):
#     ./restore_backup.sh --backup-id ID --mode isolated --target-pg-db peekpage_restore_test --target-mongo-db admin_portal_restore_test --target-media-dir /tmp/restore-media
#   Production restore (requires explicit confirmation flag):
#     ./restore_backup.sh --backup-id ID --mode production --confirm-production RESTORE_PRODUCTION
# ==============================================================================
set -Eeuo pipefail
umask 077

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CONFIG_FILE="${PEEKPAGE_BACKUP_CONFIG:-/etc/peekpage-backup/backup.conf}"
BACKUP_ID=""
SNAPSHOT_ID=""
MODE="isolated"
CONFIRM_PROD=""
TARGET_PG_DB=""
TARGET_MONGO_DB=""
TARGET_MEDIA_DIR=""
RESTORE_SOURCE="false"
RESTORE_CONFIG="false"
SKIP_PRE_SNAPSHOT="false"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --config) CONFIG_FILE="$2"; shift 2 ;;
    --backup-id) BACKUP_ID="$2"; shift 2 ;;
    --snapshot) SNAPSHOT_ID="$2"; shift 2 ;;
    --mode) MODE="$2"; shift 2 ;;
    --confirm-production) CONFIRM_PROD="$2"; shift 2 ;;
    --target-pg-db) TARGET_PG_DB="$2"; shift 2 ;;
    --target-mongo-db) TARGET_MONGO_DB="$2"; shift 2 ;;
    --target-media-dir) TARGET_MEDIA_DIR="$2"; shift 2 ;;
    --restore-source) RESTORE_SOURCE="true"; shift ;;
    --restore-config) RESTORE_CONFIG="true"; shift ;;
    --skip-pre-snapshot) SKIP_PRE_SNAPSHOT="true"; shift ;;
    *) echo "ERROR: Unknown argument: $1" >&2; exit 2 ;;
  esac
done

if [[ ! -r "$CONFIG_FILE" ]]; then
  echo "ERROR: Config file not readable: $CONFIG_FILE" >&2
  exit 1
fi

# shellcheck source=/dev/null
source "$CONFIG_FILE"

export RESTIC_REPOSITORY
export RESTIC_PASSWORD_FILE
export TZ="${BACKUP_TIMEZONE:-Asia/Kolkata}"

log() {
  local ts
  ts="$(date --iso-8601=seconds)"
  mkdir -p "$(dirname "$BACKUP_LOG_FILE")"
  printf '%s [%s] [restore] %s\n' "$ts" "$1" "$2" >> "$BACKUP_LOG_FILE"
  printf '%s [%s] [restore] %s\n' "$ts" "$1" "$2" >&2
}

if [[ "$MODE" != "isolated" && "$MODE" != "production" ]]; then
  echo "ERROR: --mode must be 'isolated' or 'production'." >&2
  exit 2
fi

if [[ "$MODE" == "production" && "$CONFIRM_PROD" != "RESTORE_PRODUCTION" ]]; then
  echo "ERROR: Production restore aborted. Pass --confirm-production RESTORE_PRODUCTION after explicit admin approval." >&2
  exit 2
fi

if [[ -z "$BACKUP_ID" && -z "$SNAPSHOT_ID" ]]; then
  echo "ERROR: Provide --backup-id or --snapshot." >&2
  exit 2
fi

if [[ -n "$BACKUP_ID" && ! "$BACKUP_ID" =~ ^[A-Za-z0-9._-]{4,80}$ ]]; then
  echo "ERROR: Invalid backup ID format." >&2
  exit 2
fi

if [[ -z "$SNAPSHOT_ID" ]]; then
  MANIFEST_FILE="$BACKUP_MANIFEST_DIR/${BACKUP_ID}.manifest.json"
  if [[ ! -r "$MANIFEST_FILE" ]]; then
    echo "ERROR: Manifest not found: $MANIFEST_FILE" >&2
    exit 1
  fi
  SNAPSHOT_ID="$(python3 -c "import json,sys; print(json.load(open(sys.argv[1])).get('restic_snapshot_id',''))" "$MANIFEST_FILE")"
fi

if [[ "$MODE" == "isolated" ]]; then
  if [[ -z "$TARGET_PG_DB" || "$TARGET_PG_DB" == "$POSTGRES_DB" ]]; then
    echo "ERROR: Isolated restore requires --target-pg-db distinct from production database '$POSTGRES_DB'." >&2
    exit 2
  fi
  if [[ -z "$TARGET_MONGO_DB" || "$TARGET_MONGO_DB" == "$MONGO_DB_NAME" ]]; then
    echo "ERROR: Isolated restore requires --target-mongo-db distinct from production database '$MONGO_DB_NAME'." >&2
    exit 2
  fi
  if [[ -z "$TARGET_MEDIA_DIR" || "$TARGET_MEDIA_DIR" == "$PEEKPAGE_MEDIA_DIR" ]]; then
    echo "ERROR: Isolated restore requires --target-media-dir distinct from production media path." >&2
    exit 2
  fi
else
  TARGET_PG_DB="$POSTGRES_DB"
  TARGET_MONGO_DB="$MONGO_DB_NAME"
  TARGET_MEDIA_DIR="$PEEKPAGE_MEDIA_DIR"
fi

# Acquire exclusive lock so no backup/cleanup/restore overlaps
mkdir -p "$(dirname "$BACKUP_LOCK_FILE")"
exec 9>"$BACKUP_LOCK_FILE"
if ! flock -n 9; then
  log "ERROR" "Another backup or restore operation holds the lock."
  exit 75
fi

# Verify backup integrity before touching anything
log "INFO" "Verifying snapshot integrity before restore."
"$SCRIPT_DIR/verify_backup.sh" --config "$CONFIG_FILE" --snapshot "$SNAPSHOT_ID" ${BACKUP_ID:+--backup-id "$BACKUP_ID"}

# Check disk space
avail_kb="$(df -Pk "${BACKUP_STAGING_DIR:-/tmp}" | awk 'NR==2 {print $4}')"
min_kb=$(( ${MIN_FREE_DISK_GB:-5} * 1024 * 1024 ))
if (( avail_kb < min_kb )); then
  log "ERROR" "Insufficient disk space for restore staging."
  exit 28
fi

MAINTENANCE_FLAG="${BACKUP_STATE_DIR:-/var/backups/peekpage/state}/maintenance.flag"
TEMP_RESTORE_DIR=""

cleanup() {
  local rc=$?
  if [[ -n "$TEMP_RESTORE_DIR" && -d "$TEMP_RESTORE_DIR" ]]; then
    rm -rf "$TEMP_RESTORE_DIR"
  fi
  if [[ $rc -ne 0 ]]; then
    log "ERROR" "Restore failed (exit code $rc). Pre-restore snapshot and maintenance flag preserved for safety."
  fi
}
trap cleanup EXIT

# Pre-restore safety snapshot on production
PRE_SNAPSHOT_ID=""
if [[ "$MODE" == "production" && "$SKIP_PRE_SNAPSHOT" != "true" ]]; then
  log "INFO" "Creating pre-restore safety snapshot before overwriting production."
  PRE_SNAPSHOT_ID="pre-restore-$(date +'%Y%m%d-%H%M%S')"
  # Release lock momentarily for create_backup.sh to reuse or run inline
  exec 9>&-
  "$SCRIPT_DIR/create_backup.sh" --config "$CONFIG_FILE" --type pre_restore --backup-id "$PRE_SNAPSHOT_ID"
  exec 9>"$BACKUP_LOCK_FILE"
  flock -n 9
fi

if [[ "$MODE" == "production" ]]; then
  date --iso-8601=seconds > "$MAINTENANCE_FLAG"
  log "INFO" "Maintenance mode flag enabled: $MAINTENANCE_FLAG"
fi

TEMP_RESTORE_DIR="$(mktemp -d "${BACKUP_STAGING_DIR:-/tmp}/restore.XXXXXX")"
chmod 700 "$TEMP_RESTORE_DIR"

log "INFO" "Extracting encrypted snapshot ${SNAPSHOT_ID} to isolated staging."
restic restore "$SNAPSHOT_ID" --target "$TEMP_RESTORE_DIR"

PG_DUMP="$(find "$TEMP_RESTORE_DIR" -path '*/postgresql/database.dump' | head -n 1 || true)"
MONGO_ARCHIVE="$(find "$TEMP_RESTORE_DIR" -path "*/mongodb/${MONGO_DB_NAME}.archive.gz" | head -n 1 || true)"

if [[ -z "$PG_DUMP" || ! -f "$PG_DUMP" ]]; then
  log "ERROR" "PostgreSQL dump not found inside snapshot."
  exit 1
fi
if [[ -z "$MONGO_ARCHIVE" || ! -f "$MONGO_ARCHIVE" ]]; then
  log "ERROR" "MongoDB archive not found inside snapshot."
  exit 1
fi

export PGPASSFILE="${PGPASSFILE:-/etc/peekpage-backup/.pgpass}"
export PGSSLMODE="${POSTGRES_SSLMODE:-require}"
if [[ -n "${POSTGRES_SSLROOTCERT:-}" && -r "${POSTGRES_SSLROOTCERT}" ]]; then
  export PGSSLROOTCERT="$POSTGRES_SSLROOTCERT"
fi

# Restore PostgreSQL
log "INFO" "Restoring PostgreSQL database into '${TARGET_PG_DB}'."
pg_restore \
  --host="$POSTGRES_HOST" \
  --port="$POSTGRES_PORT" \
  --username="$POSTGRES_USER" \
  --dbname="$TARGET_PG_DB" \
  --clean \
  --if-exists \
  --no-owner \
  --no-privileges \
  --exit-on-error \
  "$PG_DUMP"

# Restore MongoDB (only the designated admin database)
log "INFO" "Restoring MongoDB database '${MONGO_DB_NAME}' into '${TARGET_MONGO_DB}'."
MONGO_ARGS=(
  --config="$MONGO_CONFIG_FILE"
  --gzip
  --archive="$MONGO_ARCHIVE"
  --drop
  --nsFrom="${MONGO_DB_NAME}.*"
  --nsTo="${TARGET_MONGO_DB}.*"
)
mongorestore "${MONGO_ARGS[@]}"

# Restore Media
RESTORED_MEDIA_SRC="$(find "$TEMP_RESTORE_DIR" -type d -path "*${PEEKPAGE_MEDIA_DIR}" | head -n 1 || true)"
if [[ -n "$RESTORED_MEDIA_SRC" && -d "$RESTORED_MEDIA_SRC" ]]; then
  log "INFO" "Restoring uploaded media to '${TARGET_MEDIA_DIR}'."
  mkdir -p "$TARGET_MEDIA_DIR"
  rsync -a --delete-delay "$RESTORED_MEDIA_SRC/" "$TARGET_MEDIA_DIR/"
else
  log "WARN" "Media folder not located inside snapshot staging path; verify manually."
fi

# Optional source/config restore (production only, explicit flag)
if [[ "$MODE" == "production" && "$RESTORE_SOURCE" == "true" ]]; then
  log "INFO" "Source code restore requested; stage extraction requires operator review under ${TEMP_RESTORE_DIR}."
fi
if [[ "$MODE" == "production" && "$RESTORE_CONFIG" == "true" ]]; then
  log "INFO" "Config restore requested; verify extracted configs before replacing active secrets."
fi

# Post-restore validation checks
log "INFO" "Running post-restore database connectivity checks."
psql --host="$POSTGRES_HOST" --port="$POSTGRES_PORT" --username="$POSTGRES_USER" --dbname="$TARGET_PG_DB" \
  -c "SELECT count(*) AS posters FROM products_poster;" \
  -c "SELECT count(*) AS orders FROM orders_order;" >/dev/null

if [[ "$MODE" == "production" ]]; then
  if command -v curl >/dev/null 2>&1; then
    curl -fsS -H "X-Forwarded-Proto: https" "http://127.0.0.1:8000/health/ready/" >/dev/null || {
      log "ERROR" "Post-restore Django readiness check failed; keeping maintenance mode ON."
      exit 1
    }
  fi
  rm -f "$MAINTENANCE_FLAG"
  log "INFO" "Maintenance mode disabled after successful post-restore validation."
fi

log "INFO" "Restore completed successfully (mode=${MODE}, snapshot=${SNAPSHOT_ID})."
python3 - "$MODE" "$SNAPSHOT_ID" "$BACKUP_ID" "$PRE_SNAPSHOT_ID" "$TARGET_PG_DB" "$TARGET_MONGO_DB" <<'PY'
import json, sys
mode, sid, bid, pre_sid, pg_db, mongo_db = sys.argv[1:]
print(json.dumps({
    "status": "completed",
    "mode": mode,
    "backup_id": bid or None,
    "restic_snapshot_id": sid,
    "pre_restore_snapshot_id": pre_sid or None,
    "target_postgresql_db": pg_db,
    "target_mongodb_db": mongo_db,
}, indent=2))
PY
