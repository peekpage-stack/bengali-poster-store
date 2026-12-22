#!/usr/bin/env bash
# ==============================================================================
# PeekPage — VPS Sync Export Index Helper
# Prepares a read-only JSON catalog of verified encrypted snapshots for the
# pull-based local PC synchronization client (`backup/local-sync/sync_client.py`).
# Does NOT push to the local computer and never exposes passwords or secrets.
# ==============================================================================
set -Eeuo pipefail
umask 077

CONFIG_FILE="${PEEKPAGE_BACKUP_CONFIG:-/etc/peekpage-backup/backup.conf}"
BACKUP_ID=""

while [[ $# -gt 0 ]]; do
  case "$1" in
    --config) CONFIG_FILE="$2"; shift 2 ;;
    --backup-id) BACKUP_ID="$2"; shift 2 ;;
    *) echo "ERROR: Unknown argument: $1" >&2; exit 2 ;;
  esac
done

if [[ ! -r "$CONFIG_FILE" ]]; then
  echo "ERROR: Config file not readable: $CONFIG_FILE" >&2
  exit 1
fi

# shellcheck source=/dev/null
source "$CONFIG_FILE"

EXPORT_DIR="${SYNC_EXPORT_DIR:-/var/backups/peekpage/sync-export}"
mkdir -p "$EXPORT_DIR/manifests"

INDEX_FILE="$EXPORT_DIR/sync_index.json"

python3 - "$BACKUP_MANIFEST_DIR" "$EXPORT_DIR/manifests" "$INDEX_FILE" <<'PY'
import hashlib, json, os, shutil, sys
from datetime import datetime, timezone

src_dir, dst_manifests, index_file = sys.argv[1:]
items = []

if os.path.isdir(src_dir):
    for name in sorted(os.listdir(src_dir)):
        if not name.endswith(".manifest.json"):
            continue
        src_path = os.path.join(src_dir, name)
        with open(src_path, "r", encoding="utf-8") as f:
            manifest = json.load(f)
        # Only expose manifests (never secrets) for verified or completed snapshots
        if manifest.get("status") not in ("completed", "completed_unverified", "verified"):
            continue
        dst_path = os.path.join(dst_manifests, name)
        shutil.copy2(src_path, dst_path)
        os.chmod(dst_path, 0o640)
        with open(dst_path, "rb") as f:
            file_sha = hashlib.sha256(f.read()).hexdigest()
        items.append({
            "backup_id": manifest.get("backup_id"),
            "backup_type": manifest.get("backup_type"),
            "created_at": manifest.get("created_at"),
            "restic_snapshot_id": manifest.get("restic_snapshot_id"),
            "total_size_bytes": manifest.get("total_size_bytes", 0),
            "verification_status": manifest.get("verification", {}).get("status", "pending"),
            "manifest_file": name,
            "manifest_sha256": file_sha,
        })

payload = {
    "generated_at": datetime.now(timezone.utc).isoformat(),
    "project": "PeekPage",
    "snapshot_count": len(items),
    "snapshots": items,
}
with open(index_file, "w", encoding="utf-8") as f:
    json.dump(payload, f, indent=2)
os.chmod(index_file, 0o640)
print(json.dumps(payload, indent=2))
PY
