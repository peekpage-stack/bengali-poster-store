# PeekPage — Backup & Disaster Recovery Guide

## 1. Existing Restic Backup Architecture (`backup/`)

PeekPage already includes an encrypted, deduplicated Restic backup suite:
- `backup/scripts/create_backup.sh` — consistent snapshot covering:
  1. **PostgreSQL** (`pg_dump -Fc` + `pg_dumpall --globals-only` via `PGPASSFILE`, never CLI passwords).
  2. **MongoDB** (`mongodump` scoped to `MONGO_DB_NAME`: `admin_users`, `admin_audit_logs`, `admin_roles` via `--config`).
  3. **Uploaded Media** (`/srv/peekpage/media/` — unframed posters, framed images, collections, merchandise).
  4. **Application Source & Deploy Configs** (`customer-frontend/`, `admin-panel/`, `backend/`, `deploy/`).
  5. **Encrypted Secrets/Env** stored inside Restic (never plaintext in Git or logs).
- `backup/scripts/verify_backup.sh` — Restic repository & manifest checksum verification.
- `backup/scripts/restore_backup.sh` — controlled restore with pre-restore snapshot.
- `backup/scripts/cleanup_backup.sh` — retention preview & safe pruning.
- `backup/local-sync/` — optional pull-based PC sync (`sync_client.py`) & USB sync (`usb_sync.py`).
- `backup/windows-agent/` — **strictly optional local-PC utility**; VPS production does **NOT** depend on `127.0.0.1:8765`.

## 2. Installing Scheduled Backups on Ubuntu VPS

```bash
sudo mkdir -p /etc/peekpage-backup /var/backups/peekpage/restic-repo /var/log/peekpage-backup
sudo cp backup/config/backup_config.example /etc/peekpage-backup/backup.conf
# Edit backup.conf: set PEEKPAGE_MEDIA_DIR=/srv/peekpage/media, DB hosts, Mongo config, Restic repo
sudo chmod 600 /etc/peekpage-backup/backup.conf

# Store strong Restic password offline too (password manager + printed recovery copy!)
sudo sh -c 'openssl rand -base64 48 > /etc/peekpage-backup/restic-password'
sudo chmod 600 /etc/peekpage-backup/restic-password

sudo restic -r /var/backups/peekpage/restic-repo \
  --password-file /etc/peekpage-backup/restic-password init

sudo cp backup/deploy/peekpage-backup.service backup/deploy/peekpage-backup.timer /etc/systemd/system/
sudo cp backup/deploy/peekpage-backup-verify.service backup/deploy/peekpage-backup-verify.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now peekpage-backup.timer peekpage-backup-verify.timer
```

## 3. Offsite Backup Copy (Critical Against Total VPS Loss)

Always replicate `/var/backups/peekpage/restic-repo` off the VPS using either:
- Existing pull-based `backup/local-sync/sync_client.py` (to local PC / USB drive), **or**
- Restic S3/Backblaze B2/Wasabi offsite repository.

## 4. Pre-Migration Backup Checklist

Before any production migration:
1. Run `sudo /srv/peekpage/backup/scripts/create_backup.sh --type manual`.
2. Run `sudo /srv/peekpage/backup/scripts/verify_backup.sh`.
3. Confirm exit code `0` and snapshot ID logged before executing `deploy/deploy.sh`.

## 5. Full VPS Disaster Recovery Procedure

1. Provision fresh Ubuntu VPS and install Docker, Nginx, PostgreSQL, Certbot, and `restic`.
2. Restore the encrypted Restic repository from offsite storage (PC, USB, or cloud bucket).
3. Restore the latest snapshot to a staging folder via `restic restore latest --target /tmp/peekpage-restore`.
4. Restore PostgreSQL (`pg_restore` into target DB) and MongoDB (`mongorestore` for `admin_portal_db`).
5. Restore `/srv/peekpage/media/` with permissions `chown -R 10001:10001` and `chmod -R u+rwX,go+rX`.
6. Restore `deploy/.env.production` (`chmod 600`) and Nginx config; verify DNS + Certbot SSL certs.
7. Run `docker compose -f deploy/compose.yaml up -d api` and verify `./deploy/healthcheck.sh`.
8. Test storefront, framed images, admin login, historical orders, invoices, and Razorpay webhooks.
