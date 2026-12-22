#!/usr/bin/env bash
# ==============================================================================
# PeekPage — Backup Status Reporter (JSON, secret-free)
# ==============================================================================
set -Eeuo pipefail

CONFIG_FILE="${PEEKPAGE_BACKUP_CONFIG:-/etc/peekpage-backup/backup.conf}"
if [[ "${1:-}" == "--config" && -n "${2:-}" ]]; then
  CONFIG_FILE="$2"
fi

if [[ ! -r "$CONFIG_FILE" ]]; then
  echo '{"available": false, "error": "Backup configuration file not found."}'
  exit 1
fi

# shellcheck source=/dev/null
source "$CONFIG_FILE"

STATUS_FILE="${BACKUP_STATE_DIR:-/var/backups/peekpage/state}/current_job.json"
MAINTENANCE_FLAG="${BACKUP_STATE_DIR:-/var/backups/peekpage/state}/maintenance.flag"
TARGET_DIR="${RESTIC_REPOSITORY:-/var/backups/peekpage}"
if [[ ! -d "$TARGET_DIR" ]]; then
  TARGET_DIR="$(dirname "$TARGET_DIR")"
fi

DISK_TOTAL_KB="$(df -Pk "$TARGET_DIR" 2>/dev/null | awk 'NR==2 {print $2}' || echo 0)"
DISK_USED_KB="$(df -Pk "$TARGET_DIR" 2>/dev/null | awk 'NR==2 {print $3}' || echo 0)"
DISK_AVAIL_KB="$(df -Pk "$TARGET_DIR" 2>/dev/null | awk 'NR==2 {print $4}' || echo 0)"
REPO_BYTES=0
if [[ -d "${RESTIC_REPOSITORY:-}" ]]; then
  REPO_BYTES="$(du -sb "$RESTIC_REPOSITORY" 2>/dev/null | awk '{print $1}' || echo 0)"
fi

python3 - "$STATUS_FILE" "$MAINTENANCE_FLAG" "$DISK_TOTAL_KB" "$DISK_USED_KB" "$DISK_AVAIL_KB" "$REPO_BYTES" "$BACKUP_MANIFEST_DIR" <<'PY'
import json, os, sys
status_file, maint_flag, dt, du, da, repo_bytes, mdir = sys.argv[1:]
current_job = None
if os.path.isfile(status_file):
    try:
        with open(status_file, "r", encoding="utf-8") as f:
            current_job = json.load(f)
    except Exception:
        current_job = None

manifest_count = 0
latest = None
if os.path.isdir(mdir):
    files = sorted([n for n in os.listdir(mdir) if n.endswith(".manifest.json")])
    manifest_count = len(files)
    if files:
        try:
            with open(os.path.join(mdir, files[-1]), "r", encoding="utf-8") as f:
                latest = json.load(f)
        except Exception:
            latest = None

print(json.dumps({
    "available": True,
    "maintenance_mode": os.path.isfile(maint_flag),
    "storage": {
        "disk_total_bytes": int(dt) * 1024,
        "disk_used_bytes": int(du) * 1024,
        "disk_available_bytes": int(da) * 1024,
        "repository_size_bytes": int(repo_bytes),
    },
    "manifest_count": manifest_count,
    "latest_backup_id": latest.get("backup_id") if latest else None,
    "latest_backup_status": latest.get("status") if latest else None,
    "latest_backup_at": latest.get("created_at") if latest else None,
    "current_job": current_job,
}, indent=2))
PY
