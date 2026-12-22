# PeekPage — Restore Guide

> **Always run an isolated test restore before overwriting production data.**

## 1. Verify Snapshot Integrity First

```bash
sudo -u peekpage-backup /srv/peekpage/backup/scripts/verify_backup.sh \
  --backup-id <BACKUP_ID> --full
```

Or click **Verify Backup** inside **Admin Panel → Backup & Recovery**.

## 2. Isolated Test Restore (Safe — Recommended Drill)

Create temporary PostgreSQL and MongoDB databases distinct from production:

```bash
sudo -u postgres createdb peekpage_restore_test
sudo -u peekpage-backup /srv/peekpage/backup/scripts/restore_backup.sh \
  --backup-id <BACKUP_ID> \
  --mode isolated \
  --target-pg-db peekpage_restore_test \
  --target-mongo-db admin_portal_restore_test \
  --target-media-dir /tmp/peekpage-restore-media
```

Validate:
- Row counts in `products_poster`, `accounts_user`, `orders_order`, `payments_payment`.
- Collections `admin_users`, `admin_audit_logs`, `admin_roles` in `admin_portal_restore_test`.
- Poster image count and visual sampling in `/tmp/peekpage-restore-media/posters/`.
- Clean up the temporary test databases and directory afterward.

## 3. Production Restore Sequence

1. Open **Admin Panel → Backup & Recovery**, verify the target snapshot, click **Restore Backup**, select **Production Disaster Recovery**, type `RESTORE_PRODUCTION`, enter your admin password, and confirm.
2. Or run directly on the VPS:
   ```bash
   sudo -u peekpage-backup /srv/peekpage/backup/scripts/restore_backup.sh \
     --backup-id <BACKUP_ID> \
     --mode production \
     --confirm-production RESTORE_PRODUCTION
   ```
3. The script automatically:
   - Acquires the exclusive lock.
   - Runs `verify_backup.sh` on the target snapshot.
   - Checks free disk space.
   - Creates a **pre-restore safety snapshot**.
   - Enables the maintenance mode flag.
   - Restores PostgreSQL (`pg_restore --clean --if-exists --no-owner --no-privileges --exit-on-error`).
   - Restores MongoDB (`mongorestore --drop` scoped strictly to `admin_portal_db`).
   - Restores uploaded media (`rsync -a --delete-delay`).
   - Runs database connectivity and `/health/ready/` checks.
   - Disables maintenance mode **only after** all checks pass.

## 4. Restoring Application Source & Encrypted Configuration

Extract the snapshot into a private staging directory for operator review:

```bash
mkdir -p /root/peekpage-extract && chmod 700 /root/peekpage-extract
RESTIC_REPOSITORY=/var/backups/peekpage/restic-repo \
RESTIC_PASSWORD_FILE=/etc/peekpage-backup/restic.pass \
restic restore <SNAPSHOT_ID> --target /root/peekpage-extract
```

Review `.env`, `.env.production`, Nginx configs, and systemd units before copying them into place, then rebuild dependencies (`npm ci && npm run build`, `pip install -r requirements.lock`).

## 5. Restoring from USB Pendrive

1. Connect the verified USB pendrive to the recovery machine.
2. Point `RESTIC_REPOSITORY` directly to the USB copy:
   ```bash
   export RESTIC_REPOSITORY="/media/<user>/PEEKPAGE_BKP/PeekPageBackups/restic-repo"
   export RESTIC_PASSWORD_FILE="/path/to/offline/restic.pass"
   restic snapshots
   restic check
   ```
3. Follow Section 2 or Section 3 using the USB repository path.

## 6. If a Restore Fails

- **Do NOT delete the backup or the pre-restore safety snapshot.**
- Maintenance mode remains ON intentionally to prevent serving partial data.
- Inspect `/var/backups/peekpage/logs/backup_activity.log` for the exact failure step.
- To roll back, run `restore_backup.sh` targeting the `pre-restore-*` snapshot created before the attempt.
