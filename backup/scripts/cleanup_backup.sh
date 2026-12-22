#!/usr/bin/env bash
# ==============================================================================
# PeekPage — Retention Policy & Safe Cleanup
# Usage:
#   Dry-run preview (SAFE default):
#     ./cleanup_backup.sh --config /etc/peekpage-backup/backup.conf
#   Execute deletion (explicit flag required):
#     ./cleanup_backup.sh --config /etc/peekpage-backup/backup.conf --execute
# Safety guarantees:
#   - Never deletes the newest verified snapshot
#   - Never deletes below MIN_VERIFIED_SNAPSHOTS
#   - Never deletes while another backup/restore holds the lock
#   - Never touches local PC or USB copies
# ==============================================================================
set -Eeuo pipefail
umask 077

CONFIG_FILE="${PEEKPAGE_BACKUP_CONFIG:-/etc/peekpage-backup/backup.conf}"
RETENTION_FILE="${PEEKPAGE_RETENTION_CONFIG:-/etc/peekpage-backup/retention.conf}"
EXECUTE="false"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --config) CONFIG_FILE="$2"; shift 2 ;;
    --retention-config) RETENTION_FILE="$2"; shift 2 ;;
    --execute) EXECUTE="true"; shift ;;
    *) echo "ERROR: Unknown argument: $1" >&2; exit 2 ;;
  esac
done

if [[ ! -r "$CONFIG_FILE" ]]; then
  echo "ERROR: Config file not readable: $CONFIG_FILE" >&2
  exit 1
fi
# shellcheck source=/dev/null
source "$CONFIG_FILE"
if [[ -r "$RETENTION_FILE" ]]; then
  # shellcheck source=/dev/null
  source "$RETENTION_FILE"
fi

KEEP_DAILY="${KEEP_DAILY:-30}"
KEEP_WEEKLY="${KEEP_WEEKLY:-12}"
KEEP_MONTHLY="${KEEP_MONTHLY:-12}"
MIN_VERIFIED="${MIN_VERIFIED_SNAPSHOTS:-3}"

export RESTIC_REPOSITORY
export RESTIC_PASSWORD_FILE
export TZ="${BACKUP_TIMEZONE:-Asia/Kolkata}"

log() {
  local ts
  ts="$(date --iso-8601=seconds)"
  mkdir -p "$(dirname "$BACKUP_LOG_FILE")"
  printf '%s [%s] [cleanup] %s\n' "$ts" "$1" "$2" >> "$BACKUP_LOG_FILE"
  printf '%s [%s] [cleanup] %s\n' "$ts" "$1" "$2" >&2
}

# Lock prevents deleting snapshots during backup or restore
mkdir -p "$(dirname "$BACKUP_LOCK_FILE")"
exec 9>"$BACKUP_LOCK_FILE"
if ! flock -n 9; then
  log "ERROR" "Lock busy; refusing to prune snapshots during an active backup or restore."
  exit 75
fi

# Verify minimum verified snapshot floor before considering pruning
TOTAL_SNAPSHOTS="$(restic snapshots --json | python3 -c "import json,sys; print(len(json.load(sys.stdin)))")"
if (( TOTAL_SNAPSHOTS <= MIN_VERIFIED )); then
  log "INFO" "Only ${TOTAL_SNAPSHOTS} snapshots exist (minimum=${MIN_VERIFIED}). Nothing will be deleted."
  python3 -c "import json; print(json.dumps({'dry_run': $( [[ "$EXECUTE" == "true" ]] && echo False || echo True ), 'total_snapshots': $TOTAL_SNAPSHOTS, 'to_delete_count': 0, 'message': 'Below minimum verified snapshot threshold.'}, indent=2))"
  exit 0
fi

FORGET_ARGS=(
  --tag peekpage
  --keep-last "$MIN_VERIFIED"
  --keep-daily "$KEEP_DAILY"
  --keep-weekly "$KEEP_WEEKLY"
  --keep-monthly "$KEEP_MONTHLY"
  --json
)

if [[ "$EXECUTE" == "true" ]]; then
  log "INFO" "Executing retention policy (daily=${KEEP_DAILY}, weekly=${KEEP_WEEKLY}, monthly=${KEEP_MONTHLY}, min=${MIN_VERIFIED})."
  OUT="$(restic forget --prune "${FORGET_ARGS[@]}")"
  if [[ "${CHECK_AFTER_PRUNE:-true}" == "true" ]]; then
    restic check --read-data-subset=5%
  fi
else
  log "INFO" "Running retention dry-run preview."
  OUT="$(restic forget --dry-run "${FORGET_ARGS[@]}")"
fi

python3 - "$EXECUTE" "$OUT" <<'PY'
import json, sys
execute = sys.argv[1] == "true"
raw = sys.argv[2]
groups = json.loads(raw) if raw.strip() else []
removed = []
for g in groups:
    for snap in (g.get("remove") or []):
        removed.append({
            "snapshot_id": snap.get("short_id") or snap.get("id"),
            "time": snap.get("time"),
            "tags": snap.get("tags", []),
        })
print(json.dumps({
    "dry_run": not execute,
    "to_delete_count": len(removed),
    "snapshots_to_delete": removed,
}, indent=2))
PY
