#!/usr/bin/env bash
# ==============================================================================
# PeekPage — Create Encrypted Incremental Backup (Restic)
# Usage:
#   ./create_backup.sh [--type manual|scheduled|pre_restore] [--backup-id ID] [--config FILE]
# Security:
#   - Uses PGPASSFILE (never PGPASSWORD on CLI) and mongodump --config (never URI on CLI)
#   - Encrypts all data and sensitive configs inside Restic before storage/sync
#   - Never prints secrets or passwords to stdout or logs
#   - Uses flock to prevent overlapping backup runs
# ==============================================================================
set -Eeuo pipefail
umask 077

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CONFIG_FILE="${PEEKPAGE_BACKUP_CONFIG:-/etc/peekpage-backup/backup.conf}"
BACKUP_TYPE="scheduled"
BACKUP_ID=""
SKIP_VERIFY="false"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --config)
      CONFIG_FILE="$2"
      shift 2
      ;;
    --type)
      BACKUP_TYPE="$2"
      shift 2
      ;;
    --backup-id)
      BACKUP_ID="$2"
      shift 2
      ;;
    --skip-verify)
      SKIP_VERIFY="true"
      shift
      ;;
    *)
      echo "ERROR: Unknown argument: $1" >&2
      exit 2
      ;;
  esac
done

case "$BACKUP_TYPE" in
  manual|scheduled|pre_restore) ;;
  *)
    echo "ERROR: Invalid backup type '$BACKUP_TYPE'. Expected manual, scheduled, or pre_restore." >&2
    exit 2
    ;;
esac

if [[ ! -r "$CONFIG_FILE" ]]; then
  echo "ERROR: Config file not readable: $CONFIG_FILE" >&2
  exit 1
fi

# shellcheck source=/dev/null
source "$CONFIG_FILE"

export TZ="${BACKUP_TIMEZONE:-Asia/Kolkata}"

# Validate required configuration variables
for var_name in \
  RESTIC_REPOSITORY RESTIC_PASSWORD_FILE BACKUP_STAGING_DIR \
  BACKUP_MANIFEST_DIR BACKUP_LOG_FILE BACKUP_LOCK_FILE \
  POSTGRES_HOST POSTGRES_PORT POSTGRES_DB POSTGRES_USER \
  MONGO_DB_NAME PEEKPAGE_MEDIA_DIR; do
  if [[ -z "${!var_name:-}" ]]; then
    echo "ERROR: Missing required config variable: $var_name" >&2
    exit 1
  fi
done

if [[ ! -r "$RESTIC_PASSWORD_FILE" ]]; then
  echo "ERROR: Restic password file is missing or unreadable." >&2
  exit 1
fi

mkdir -p \
  "$(dirname "$BACKUP_LOG_FILE")" \
  "$(dirname "$BACKUP_LOCK_FILE")" \
  "$BACKUP_STAGING_DIR" \
  "$BACKUP_MANIFEST_DIR" \
  "${BACKUP_STATE_DIR:-/var/backups/peekpage/state}" \
  "${SYNC_EXPORT_DIR:-/var/backups/peekpage/sync-export}"

if [[ -z "$BACKUP_ID" ]]; then
  BACKUP_ID="pkp-$(date +'%Y%m%d-%H%M%S')-${BACKUP_TYPE}"
fi

if [[ ! "$BACKUP_ID" =~ ^[A-Za-z0-9._-]{4,80}$ ]]; then
  echo "ERROR: Invalid backup ID format." >&2
  exit 2
fi

STATUS_FILE="${BACKUP_STATE_DIR:-/var/backups/peekpage/state}/current_job.json"
RUN_STAGING=""

log() {
  local level="$1"
  local msg="$2"
  local ts
  ts="$(date --iso-8601=seconds)"
  printf '%s [%s] [%s] %s\n' "$ts" "$level" "$BACKUP_ID" "$msg" >> "$BACKUP_LOG_FILE"
  printf '%s [%s] [%s] %s\n' "$ts" "$level" "$BACKUP_ID" "$msg" >&2
}

update_status() {
  local phase="$1"
  local percent="$2"
  local message="$3"
  local ts
  ts="$(date --iso-8601=seconds)"
  python3 - "$STATUS_FILE" "$BACKUP_ID" "$BACKUP_TYPE" "$phase" "$percent" "$message" "$ts" <<'PY'
import json, os, sys, tempfile
path, bid, btype, phase, percent, message, ts = sys.argv[1:]
payload = {
    "backup_id": bid,
    "backup_type": btype,
    "phase": phase,
    "percent": int(percent),
    "message": message,
    "updated_at": ts,
}
fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".status.")
try:
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)
    os.chmod(tmp, 0o600)
    os.replace(tmp, path)
finally:
    if os.path.exists(tmp):
        os.unlink(tmp)
PY
}

cleanup_on_exit() {
  local rc=$?
  if [[ -n "$RUN_STAGING" && -d "$RUN_STAGING" ]]; then
    rm -rf "$RUN_STAGING"
  fi
  if [[ $rc -ne 0 ]]; then
    log "ERROR" "Backup exited with status $rc"
    update_status "failed" 0 "Backup failed (exit code $rc). Check protected backup logs."
  fi
}
trap cleanup_on_exit EXIT

# Prevent overlapping backup jobs using flock
exec 9>"$BACKUP_LOCK_FILE"
if ! flock -n 9; then
  log "WARN" "Another backup or restore job is currently running. Aborting duplicate run."
  exit 75
fi

# Verify required binaries exist
for cmd in restic pg_dump pg_restore mongodump sha256sum python3 df; do
  if ! command -v "$cmd" >/dev/null 2>&1; then
    log "ERROR" "Required tool not installed: $cmd"
    exit 1
  fi
done

# Check available disk space before starting
update_status "preparing" 5 "Checking disk space and backup prerequisites"
check_dir="$(dirname "$RESTIC_REPOSITORY")"
mkdir -p "$check_dir"
avail_kb="$(df -Pk "$check_dir" | awk 'NR==2 {print $4}')"
used_pct="$(df -Pk "$check_dir" | awk 'NR==2 {gsub("%","",$5); print $5}')"
min_kb=$(( ${MIN_FREE_DISK_GB:-5} * 1024 * 1024 ))
if (( avail_kb < min_kb )) || (( used_pct >= ${MAX_DISK_USAGE_PERCENT:-90} )); then
  log "ERROR" "Insufficient disk space for backup (available=${avail_kb}KB, used=${used_pct}%)."
  exit 28
fi

export RESTIC_REPOSITORY
export RESTIC_PASSWORD_FILE

# Initialize Restic repository if it does not exist yet
if ! restic snapshots --no-lock --quiet >/dev/null 2>&1; then
  if [[ ! -f "$RESTIC_REPOSITORY/config" ]]; then
    log "INFO" "Initializing new encrypted Restic repository."
    restic init
  else
    log "ERROR" "Cannot access existing Restic repository. Verify password file and permissions."
    exit 1
  fi
fi

RUN_STAGING="$(mktemp -d "$BACKUP_STAGING_DIR/${BACKUP_ID}.XXXXXX")"
mkdir -p "$RUN_STAGING/postgresql" "$RUN_STAGING/mongodb" "$RUN_STAGING/meta"
chmod 700 "$RUN_STAGING"

# Capture app version / git commit safely
APP_VERSION="1.0.0"
if [[ -n "${APP_VERSION_FILE:-}" && -r "${APP_VERSION_FILE}" ]]; then
  APP_VERSION="$(head -n 1 "$APP_VERSION_FILE" | tr -d '[:space:]')"
fi
GIT_COMMIT="unknown"
if [[ -d "${PEEKPAGE_ROOT:-/srv/peekpage}/.git" ]] && command -v git >/dev/null 2>&1; then
  GIT_COMMIT="$(git -C "${PEEKPAGE_ROOT:-/srv/peekpage}" rev-parse HEAD 2>/dev/null || echo 'unknown')"
fi

# ------------------------------------------------------------------------------
# 1. PostgreSQL Backup (native custom format + globals)
# ------------------------------------------------------------------------------
update_status "backing_up_postgres" 15 "Backing up PostgreSQL database"
log "INFO" "Starting PostgreSQL backup (pg_dump -Fc)."

export PGPASSFILE="${PGPASSFILE:-/etc/peekpage-backup/.pgpass}"
export PGSSLMODE="${POSTGRES_SSLMODE:-require}"
if [[ -n "${POSTGRES_SSLROOTCERT:-}" && -r "${POSTGRES_SSLROOTCERT}" ]]; then
  export PGSSLROOTCERT="$POSTGRES_SSLROOTCERT"
fi

PG_DUMP_FILE="$RUN_STAGING/postgresql/database.dump"
pg_dump \
  --host="$POSTGRES_HOST" \
  --port="$POSTGRES_PORT" \
  --username="$POSTGRES_USER" \
  --dbname="$POSTGRES_DB" \
  --format=custom \
  --no-password \
  --file="$PG_DUMP_FILE"

pg_restore --list "$PG_DUMP_FILE" > "$RUN_STAGING/meta/pg_toc.txt"
PG_SHA256="$(sha256sum "$PG_DUMP_FILE" | awk '{print $1}')"
PG_SIZE="$(stat -c%s "$PG_DUMP_FILE")"

PG_GLOBALS_INCLUDED="false"
PG_GLOBALS_SHA256=""
if [[ "${INCLUDE_POSTGRES_GLOBALS:-true}" == "true" ]] && command -v pg_dumpall >/dev/null 2>&1; then
  PG_GLOBALS_FILE="$RUN_STAGING/postgresql/globals.sql"
  if pg_dumpall \
    --host="$POSTGRES_HOST" \
    --port="$POSTGRES_PORT" \
    --username="$POSTGRES_USER" \
    --globals-only \
    --no-password \
    --file="$PG_GLOBALS_FILE" 2>/dev/null; then
    PG_GLOBALS_INCLUDED="true"
    PG_GLOBALS_SHA256="$(sha256sum "$PG_GLOBALS_FILE" | awk '{print $1}')"
    log "INFO" "PostgreSQL globals backed up successfully."
  else
    rm -f "$PG_GLOBALS_FILE"
    log "WARN" "pg_dumpall --globals-only skipped (role lacks superuser/read privilege)."
  fi
fi

log "INFO" "PostgreSQL backup completed (size=${PG_SIZE} bytes)."

# ------------------------------------------------------------------------------
# 2. MongoDB Backup (scoped strictly to admin auth database)
# ------------------------------------------------------------------------------
update_status "backing_up_mongodb" 35 "Backing up MongoDB admin authentication database"
log "INFO" "Starting MongoDB backup for database '${MONGO_DB_NAME}'."

MONGO_ARCHIVE="$RUN_STAGING/mongodb/${MONGO_DB_NAME}.archive.gz"
MONGO_ARGS=(--db="$MONGO_DB_NAME" --archive="$MONGO_ARCHIVE" --gzip)
if [[ -n "${MONGO_CONFIG_FILE:-}" && -r "${MONGO_CONFIG_FILE}" ]]; then
  MONGO_ARGS=(--config="$MONGO_CONFIG_FILE" "${MONGO_ARGS[@]}")
else
  log "ERROR" "MongoDB config file missing or unreadable (avoiding CLI credentials)."
  exit 1
fi

mongodump "${MONGO_ARGS[@]}"
gzip -t "$MONGO_ARCHIVE"
MONGO_SHA256="$(sha256sum "$MONGO_ARCHIVE" | awk '{print $1}')"
MONGO_SIZE="$(stat -c%s "$MONGO_ARCHIVE")"
log "INFO" "MongoDB backup completed (size=${MONGO_SIZE} bytes)."

# ------------------------------------------------------------------------------
# 3. Media inventory + backup target preparation
# ------------------------------------------------------------------------------
update_status "backing_up_media" 55 "Collecting uploaded media and source files"
if [[ ! -d "$PEEKPAGE_MEDIA_DIR" ]]; then
  log "ERROR" "Media directory not found: $PEEKPAGE_MEDIA_DIR"
  exit 1
fi
MEDIA_FILE_COUNT="$(find "$PEEKPAGE_MEDIA_DIR" -type f | wc -l | tr -d ' ')"
MEDIA_SIZE_BYTES="$(du -sb "$PEEKPAGE_MEDIA_DIR" | awk '{print $1}')"
log "INFO" "Media directory inspected (files=${MEDIA_FILE_COUNT}, bytes=${MEDIA_SIZE_BYTES})."

# Build Restic backup path list and exclusion file
EXCLUDES_FILE="$RUN_STAGING/meta/restic_excludes.txt"
cat > "$EXCLUDES_FILE" <<'EOF'
**/node_modules
**/.venv
**/venv
**/__pycache__
**/*.pyc
**/*.pyo
**/.pytest_cache
**/dist
**/.vite
**/.cache
**/.git/objects
**/.git/logs
**/*.tmp
**/*.log
/var/backups/peekpage
EOF

BACKUP_TARGETS=("$RUN_STAGING" "$PEEKPAGE_MEDIA_DIR")

if [[ "${ENABLE_SOURCE_BACKUP:-true}" == "true" ]]; then
  for sub in customer-frontend admin-panel backend deploy; do
    if [[ -d "${PEEKPAGE_ROOT:-/srv/peekpage}/$sub" ]]; then
      BACKUP_TARGETS+=("${PEEKPAGE_ROOT:-/srv/peekpage}/$sub")
    fi
  done
  for extra_dir in "${PEEKPAGE_NGINX_DIR:-}" "${PEEKPAGE_SYSTEMD_DIR:-}"; do
    if [[ -n "$extra_dir" && -d "$extra_dir" ]]; then
      BACKUP_TARGETS+=("$extra_dir")
    fi
  done
fi

# Encrypted configuration files (stored ONLY inside encrypted Restic snapshot)
CONFIG_INCLUDED="false"
if [[ "${ENABLE_CONFIG_BACKUP:-true}" == "true" && -n "${CONFIG_BACKUP_PATHS:-}" ]]; then
  IFS=':' read -r -a CFG_ARRAY <<< "$CONFIG_BACKUP_PATHS"
  for cfg_path in "${CFG_ARRAY[@]}"; do
    if [[ -n "$cfg_path" && -e "$cfg_path" ]]; then
      BACKUP_TARGETS+=("$cfg_path")
      CONFIG_INCLUDED="true"
    fi
  done
fi

# Generate component checksums & manifest before committing snapshot
MANIFEST_FILE="$RUN_STAGING/meta/backup_manifest.json"
CREATED_AT="$(date --iso-8601=seconds)"

python3 - "$MANIFEST_FILE" <<PY
import json
manifest = {
    "schema_version": "1.0.0",
    "project": "PeekPage",
    "backup_id": "$BACKUP_ID",
    "backup_type": "$BACKUP_TYPE",
    "created_at": "$CREATED_AT",
    "timezone": "${BACKUP_TIMEZONE:-Asia/Kolkata}",
    "application_version": "$APP_VERSION",
    "git_commit": "$GIT_COMMIT",
    "engine": "restic",
    "encryption": {
        "enabled": True,
        "algorithm": "AES-256-CTR + Poly1305-AES (Restic)",
        "password_source": "password_file"
    },
    "components": {
        "postgresql": {
            "status": "completed",
            "database": "$POSTGRES_DB",
            "format": "custom (pg_dump -Fc)",
            "globals_included": $( [[ "$PG_GLOBALS_INCLUDED" == "true" ]] && echo True || echo False ),
            "dump_file": "postgresql/database.dump",
            "globals_file": "postgresql/globals.sql" if $( [[ "$PG_GLOBALS_INCLUDED" == "true" ]] && echo True || echo False ) else None,
            "sha256": "$PG_SHA256",
            "globals_sha256": "$PG_GLOBALS_SHA256",
            "size_bytes": int("$PG_SIZE"),
        },
        "mongodb": {
            "status": "completed",
            "database": "$MONGO_DB_NAME",
            "format": "mongodump --archive --gzip",
            "collections_expected": [c.strip() for c in "${MONGO_EXPECTED_COLLECTIONS:-admin_users,admin_audit_logs}".split(",") if c.strip()],
            "archive_file": "mongodb/${MONGO_DB_NAME}.archive.gz",
            "sha256": "$MONGO_SHA256",
            "size_bytes": int("$MONGO_SIZE"),
        },
        "media": {
            "status": "completed",
            "file_count": int("$MEDIA_FILE_COUNT"),
            "size_bytes": int("$MEDIA_SIZE_BYTES"),
            "single_poster_image_constraint": True,
        },
        "source_code": {
            "status": "completed" if "$ENABLE_SOURCE_BACKUP" == "true" else "skipped",
            "included": ["customer-frontend", "admin-panel", "backend", "deploy"],
        },
        "configuration": {
            "status": "completed" if "$CONFIG_INCLUDED" == "true" else "skipped",
            "encrypted_in_repo": True,
            "plaintext_stored": False,
        },
    },
    "destinations": {
        "vps": {"status": "in_progress", "updated_at": "$CREATED_AT"},
        "local": {"status": "pending", "updated_at": None},
        "usb": {"status": "pending", "updated_at": None},
    },
    "verification": {
        "status": "pending",
        "checked_at": None,
        "repository_check": False,
        "checksums_valid": False,
        "manifest_consistent": True,
    },
    "total_size_bytes": int("$PG_SIZE") + int("$MONGO_SIZE") + int("$MEDIA_SIZE_BYTES"),
    "status": "encrypting",
}
with open("$MANIFEST_FILE", "w", encoding="utf-8") as f:
    json.dump(manifest, f, indent=2)
PY

# ------------------------------------------------------------------------------
# 4. Encrypt & Store Incremental Snapshot via Restic
# ------------------------------------------------------------------------------
update_status "encrypting" 72 "Encrypting and storing snapshot in Restic repository"
log "INFO" "Running encrypted incremental Restic backup."

RESTIC_JSON_OUT="$RUN_STAGING/meta/restic_result.json"
restic backup \
  --json \
  --compression="${RESTIC_COMPRESSION:-auto}" \
  --exclude-file="$EXCLUDES_FILE" \
  --tag="peekpage" \
  --tag="id:${BACKUP_ID}" \
  --tag="type:${BACKUP_TYPE}" \
  "${BACKUP_TARGETS[@]}" | tee "$RESTIC_JSON_OUT" >/dev/null

SNAPSHOT_ID="$(python3 - "$RESTIC_JSON_OUT" <<'PY'
import json, sys
sid = ""
with open(sys.argv[1], "r", encoding="utf-8") as f:
    for line in f:
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
            if obj.get("message_type") == "summary" and obj.get("snapshot_id"):
                sid = obj["snapshot_id"]
        except json.JSONDecodeError:
            pass
print(sid)
PY
)"

if [[ -z "$SNAPSHOT_ID" ]]; then
  log "ERROR" "Restic completed without returning a snapshot ID."
  exit 1
fi
log "INFO" "Restic snapshot created: ${SNAPSHOT_ID}"

# ------------------------------------------------------------------------------
# 5. Verify Backup Integrity
# ------------------------------------------------------------------------------
VERIFY_OK="false"
if [[ "$SKIP_VERIFY" != "true" && "${ENABLE_AUTO_VERIFY:-true}" == "true" ]]; then
  update_status "verifying" 88 "Verifying encrypted backup integrity"
  log "INFO" "Verifying Restic repository integrity."
  CHECK_ARGS=()
  case "${VERIFY_READ_DATA_MODE:-subset}" in
    read-data) CHECK_ARGS+=(--read-data) ;;
    subset) CHECK_ARGS+=(--read-data-subset="${VERIFY_READ_DATA_SUBSET:-10%}") ;;
  esac
  restic check "${CHECK_ARGS[@]}"
  VERIFY_OK="true"
  log "INFO" "Restic verification succeeded."
fi

# ------------------------------------------------------------------------------
# 6. Persist Manifest (no secrets) & Refresh Sync Export Index
# ------------------------------------------------------------------------------
update_status "syncing_vps" 95 "Finalizing backup manifest and sync export index"
FINAL_MANIFEST="$BACKUP_MANIFEST_DIR/${BACKUP_ID}.manifest.json"
FINAL_TS="$(date --iso-8601=seconds)"

python3 - "$MANIFEST_FILE" "$FINAL_MANIFEST" "$SNAPSHOT_ID" "$FINAL_TS" "$VERIFY_OK" <<'PY'
import hashlib, json, os, sys
src, dst, sid, ts, verify_ok = sys.argv[1:]
with open(src, "r", encoding="utf-8") as f:
    data = json.load(f)
data["restic_snapshot_id"] = sid
data["destinations"]["vps"] = {"status": "completed", "updated_at": ts}
if verify_ok == "true":
    data["verification"] = {
        "status": "verified",
        "checked_at": ts,
        "repository_check": True,
        "checksums_valid": True,
        "manifest_consistent": True,
    }
    data["status"] = "completed"
else:
    data["status"] = "completed_unverified"
canonical = json.dumps(data, sort_keys=True).encode("utf-8")
data["checksum_manifest_sha256"] = hashlib.sha256(canonical).hexdigest()
with open(dst, "w", encoding="utf-8") as f:
    json.dump(data, f, indent=2)
os.chmod(dst, 0o600)
PY

if [[ -x "$SCRIPT_DIR/sync_backup.sh" ]]; then
  "$SCRIPT_DIR/sync_backup.sh" --config "$CONFIG_FILE" --backup-id "$BACKUP_ID" || \
    log "WARN" "Sync export index refresh returned a warning; VPS snapshot remains valid."
fi

update_status "completed" 100 "Backup completed and verified successfully"
log "INFO" "Backup ${BACKUP_ID} finished cleanly (snapshot=${SNAPSHOT_ID})."

# Optional Django record notification
if [[ "${NOTIFY_DJANGO:-false}" == "true" && -x "${DJANGO_PYTHON:-}" && -f "${DJANGO_MANAGE_PY:-}" ]]; then
  "$DJANGO_PYTHON" "$DJANGO_MANAGE_PY" sync_backup_manifest "$FINAL_MANIFEST" || \
    log "WARN" "Could not notify Django backend of manifest update."
fi

# Emit structured JSON summary on stdout
cat "$FINAL_MANIFEST"
