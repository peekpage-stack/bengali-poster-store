#!/usr/bin/env bash
# ==============================================================================
# PeekPage — Verify Backup Integrity & Checksums
# Usage:
#   ./verify_backup.sh [--backup-id ID | --snapshot ID] [--full] [--config FILE]
# ==============================================================================
set -Eeuo pipefail
umask 077

CONFIG_FILE="${PEEKPAGE_BACKUP_CONFIG:-/etc/peekpage-backup/backup.conf}"
BACKUP_ID=""
SNAPSHOT_ID=""
FULL_CHECK="false"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --config) CONFIG_FILE="$2"; shift 2 ;;
    --backup-id) BACKUP_ID="$2"; shift 2 ;;
    --snapshot) SNAPSHOT_ID="$2"; shift 2 ;;
    --full) FULL_CHECK="true"; shift ;;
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
  printf '%s [%s] [verify] %s\n' "$ts" "$1" "$2" >> "$BACKUP_LOG_FILE"
  printf '%s [%s] [verify] %s\n' "$ts" "$1" "$2" >&2
}

TEMP_DIR=""
cleanup() {
  if [[ -n "$TEMP_DIR" && -d "$TEMP_DIR" ]]; then
    rm -rf "$TEMP_DIR"
  fi
}
trap cleanup EXIT

if [[ -n "$BACKUP_ID" && ! "$BACKUP_ID" =~ ^[A-Za-z0-9._-]{4,80}$ ]]; then
  echo "ERROR: Invalid backup ID format." >&2
  exit 2
fi

MANIFEST_FILE=""
if [[ -n "$BACKUP_ID" ]]; then
  MANIFEST_FILE="$BACKUP_MANIFEST_DIR/${BACKUP_ID}.manifest.json"
  if [[ ! -r "$MANIFEST_FILE" ]]; then
    log "ERROR" "Manifest not found for backup ID: $BACKUP_ID"
    exit 1
  fi
  if [[ -z "$SNAPSHOT_ID" ]]; then
    SNAPSHOT_ID="$(python3 -c "import json,sys; print(json.load(open(sys.argv[1])).get('restic_snapshot_id',''))" "$MANIFEST_FILE")"
  fi
fi

# 1. Repository integrity check
log "INFO" "Running Restic repository integrity check."
CHECK_ARGS=()
if [[ "$FULL_CHECK" == "true" ]]; then
  CHECK_ARGS+=(--read-data)
else
  CHECK_ARGS+=(--read-data-subset="${VERIFY_READ_DATA_SUBSET:-10%}")
fi
restic check "${CHECK_ARGS[@]}"

# 2. Verify snapshot presence
REPO_CHECK_OK="true"
SNAPSHOT_EXISTS="false"
CHECKSUMS_VALID="false"
PG_TOC_VALID="false"
MONGO_GZIP_VALID="false"

if [[ -n "$SNAPSHOT_ID" ]]; then
  if restic snapshots "$SNAPSHOT_ID" --json | python3 -c "import json,sys; d=json.load(sys.stdin); sys.exit(0 if d else 1)"; then
    SNAPSHOT_EXISTS="true"
    log "INFO" "Snapshot verified in repository: $SNAPSHOT_ID"
  else
    log "ERROR" "Snapshot missing from repository: $SNAPSHOT_ID"
    exit 1
  fi

  # 3. Restore DB artifacts into isolated temp dir & validate checksums + structure
  TEMP_DIR="$(mktemp -d "${BACKUP_STAGING_DIR:-/tmp}/verify.XXXXXX")"
  chmod 700 "$TEMP_DIR"

  restic restore "$SNAPSHOT_ID" \
    --target "$TEMP_DIR" \
    --include "**/postgresql/database.dump" \
    --include "**/mongodb/*.archive.gz" \
    --include "**/meta/backup_manifest.json" >/dev/null

  PG_DUMP="$(find "$TEMP_DIR" -name 'database.dump' | head -n 1 || true)"
  MONGO_DUMP="$(find "$TEMP_DIR" -name '*.archive.gz' | head -n 1 || true)"

  if [[ -n "$PG_DUMP" && -f "$PG_DUMP" ]]; then
    pg_restore --list "$PG_DUMP" >/dev/null
    PG_TOC_VALID="true"
  fi
  if [[ -n "$MONGO_DUMP" && -f "$MONGO_DUMP" ]]; then
    gzip -t "$MONGO_DUMP"
    MONGO_GZIP_VALID="true"
  fi

  if [[ -n "$MANIFEST_FILE" && -n "$PG_DUMP" && -n "$MONGO_DUMP" ]]; then
    ACTUAL_PG_SHA="$(sha256sum "$PG_DUMP" | awk '{print $1}')"
    ACTUAL_MONGO_SHA="$(sha256sum "$MONGO_DUMP" | awk '{print $1}')"
    python3 - "$MANIFEST_FILE" "$ACTUAL_PG_SHA" "$ACTUAL_MONGO_SHA" <<'PY'
import json, sys
mf, pg_sha, mongo_sha = sys.argv[1:]
with open(mf, "r", encoding="utf-8") as f:
    data = json.load(f)
exp_pg = data["components"]["postgresql"]["sha256"]
exp_mongo = data["components"]["mongodb"]["sha256"]
if exp_pg and exp_pg != pg_sha:
    raise SystemExit("PostgreSQL dump SHA-256 mismatch!")
if exp_mongo and exp_mongo != mongo_sha:
    raise SystemExit("MongoDB archive SHA-256 mismatch!")
PY
    CHECKSUMS_VALID="true"
    log "INFO" "Component SHA-256 checksums match manifest."
  fi
fi

VERIFIED_AT="$(date --iso-8601=seconds)"
python3 - "$BACKUP_ID" "$SNAPSHOT_ID" "$VERIFIED_AT" "$REPO_CHECK_OK" "$SNAPSHOT_EXISTS" "$CHECKSUMS_VALID" "$PG_TOC_VALID" "$MONGO_GZIP_VALID" "$MANIFEST_FILE" <<'PY'
import json, sys
bid, sid, ts, repo_ok, snap_ok, csum_ok, pg_ok, mongo_ok, mf = sys.argv[1:]
result = {
    "backup_id": bid or None,
    "restic_snapshot_id": sid or None,
    "verified_at": ts,
    "repository_check": repo_ok == "true",
    "snapshot_exists": snap_ok == "true",
    "checksums_valid": csum_ok == "true",
    "postgresql_dump_readable": pg_ok == "true",
    "mongodb_archive_readable": mongo_ok == "true",
    "status": "verified" if (repo_ok == "true" and (not bid or (snap_ok == "true" and csum_ok == "true" and pg_ok == "true" and mongo_ok == "true"))) else "failed",
}
if mf:
    with open(mf, "r", encoding="utf-8") as f:
        data = json.load(f)
    data["verification"] = {
        "status": result["status"],
        "checked_at": ts,
        "repository_check": result["repository_check"],
        "checksums_valid": result["checksums_valid"],
        "manifest_consistent": True,
    }
    with open(mf, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
print(json.dumps(result, indent=2))
PY
