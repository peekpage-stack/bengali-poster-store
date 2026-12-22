# PeekPage — Backup Guide

## 1. Ubuntu VPS Prerequisites & Installation

Install Restic, PostgreSQL client tools, MongoDB Database Tools, `rsync`, and `jq`:

```bash
sudo apt-get update
sudo apt-get install -y restic postgresql-client rsync python3 jq curl ca-certificates gnupg
# Install MongoDB Database Tools (mongodump / mongorestore) from the official MongoDB apt repo
# matching your Ubuntu LTS release and MongoDB server major version.
```

Create the dedicated backup account and protected directories:

```bash
sudo useradd --system --shell /usr/sbin/nologin --home-dir /var/backups/peekpage peekpage-backup
sudo useradd --system --shell /bin/bash --home-dir /home/peekpage-sync peekpage-sync

sudo mkdir -p /var/backups/peekpage/{restic-repo,staging,manifests,logs,locks,state,sync-export}
sudo mkdir -p /etc/peekpage-backup

sudo chown -R peekpage-backup:peekpage-backup /var/backups/peekpage /etc/peekpage-backup
sudo chmod 700 /var/backups/peekpage /var/backups/peekpage/{restic-repo,staging,manifests,logs,locks,state} /etc/peekpage-backup
sudo chmod 750 /var/backups/peekpage/sync-export
sudo usermod -aG peekpage-backup peekpage-sync
```

> **Storage recommendation:** Mount a **separate block volume** (not the root OS disk) at `/var/backups/peekpage` whenever possible so a single VPS disk failure does not destroy both production and VPS backups.

## 2. Configure Encryption & Database Credentials

```bash
# Copy templates
sudo cp /srv/peekpage/backup/config/backup_config.example /etc/peekpage-backup/backup.conf
sudo cp /srv/peekpage/backup/config/retention_config.example /etc/peekpage-backup/retention.conf

# Generate a strong Restic encryption password (save an offline copy immediately!)
openssl rand -base64 48 | sudo tee /etc/peekpage-backup/restic.pass >/dev/null
sudo chown peekpage-backup:peekpage-backup /etc/peekpage-backup/restic.pass /etc/peekpage-backup/backup.conf /etc/peekpage-backup/retention.conf
sudo chmod 600 /etc/peekpage-backup/restic.pass /etc/peekpage-backup/backup.conf /etc/peekpage-backup/retention.conf
```

Create `/etc/peekpage-backup/.pgpass` (`chmod 600`):
```text
127.0.0.1:5432:bengali_poster_db:peekpage_backup:<STRONG_PASSWORD>
```

Create `/etc/peekpage-backup/mongodump.conf` (`chmod 600`):
```yaml
uri: "mongodb://<BACKUP_USER>:<STRONG_PASSWORD>@127.0.0.1:27017/admin_portal_db?authSource=admin"
```

Initialize the encrypted Restic repository:
```bash
sudo -u peekpage-backup env RESTIC_REPOSITORY=/var/backups/peekpage/restic-repo \
  RESTIC_PASSWORD_FILE=/etc/peekpage-backup/restic.pass restic init
```

## 3. Manual Backups (CLI & Admin Panel)

- **From Admin Panel:** Navigate to **System Management → Backup & Recovery**, click **Create New Backup**, confirm the modal, and watch live progress.
- **From CLI:**
```bash
sudo -u peekpage-backup /srv/peekpage/backup/scripts/create_backup.sh --type manual
```

## 4. Automatic Daily Backup (2:00 AM Asia/Kolkata)

Install and enable the systemd timer:
```bash
sudo cp /srv/peekpage/backup/deploy/peekpage-backup.service /etc/systemd/system/
sudo cp /srv/peekpage/backup/deploy/peekpage-backup.timer /etc/systemd/system/
sudo cp /srv/peekpage/backup/deploy/peekpage-backup-verify.service /etc/systemd/system/
sudo cp /srv/peekpage/backup/deploy/peekpage-backup-verify.timer /etc/systemd/system/

sudo systemctl daemon-reload
sudo systemctl enable --now peekpage-backup.timer peekpage-backup-verify.timer
sudo systemctl list-timers peekpage-backup*
```

Set `NOTIFY_DJANGO="true"` in `/etc/peekpage-backup/backup.conf` so scheduled runs automatically register inside the Admin Panel history table.

Include `backup/deploy/nginx-deny-backups.conf` inside your Nginx `server {}` blocks and reload Nginx.

## 5. Local Computer Pull-Based Synchronization (Windows & Linux)

The local computer pulls encrypted snapshots from the VPS over SSH keys (the VPS never connects back to your PC).

1. Generate a dedicated Ed25519 key on your local computer:
   ```bash
   ssh-keygen -t ed25519 -f ~/.ssh/peekpage_backup_sync_ed25519 -C "peekpage-local-sync"
   ```
2. Add the **public** key to `/home/peekpage-sync/.ssh/authorized_keys` on the VPS with strict options:
   ```text
   restrict,from="<YOUR_OPTIONAL_IP>" ssh-ed25519 AAAA... peekpage-local-sync
   ```
3. Copy `backup/local-sync/sync_config.example` to `backup/local-sync/sync_config.json` and fill in your VPS host, key path, local folders, and Restic password file path.
4. Set `PEEKPAGE_SYNC_REPORT_TOKEN` on both Django backend and local PC if you want live sync status reported back to the Admin Panel.
5. Run manually:
   ```bash
   python backup/local-sync/sync_client.py --config backup/local-sync/sync_config.json
   ```
6. Automate daily:
   - **Windows:** Task Scheduler → trigger daily (e.g. 08:00 AM) → run `python.exe` with arguments `"D:\...\backup\local-sync\sync_client.py" --config "D:\...\sync_config.json"`.
   - **Linux:** Add a user cron entry or systemd user timer running `sync_client.py` once daily.

If the local computer is offline, snapshots remain safely retained on the VPS and are pulled automatically on the next run.

## 6. USB Pendrive Synchronization

1. Plug in your dedicated backup USB drive and check its mount path (e.g., `E:\` on Windows or `/media/user/PEEKPAGE_BKP` on Linux).
2. Register the drive once (does NOT format or erase existing files):
   ```bash
   python backup/local-sync/sync_client.py --config backup/local-sync/sync_config.json --init-usb E:/
   ```
3. Copy the printed `marker_token` into `usb.marker_token` inside `sync_config.json`.
4. Optionally record the OS volume serial (`vol E:` on Windows or `findmnt -n -o UUID --target /media/...` on Linux) into `usb.expected_drive_id`.
5. Run sync:
   ```bash
   python backup/local-sync/sync_client.py --config backup/local-sync/sync_config.json --usb-only
   ```

When the USB drive is disconnected, snapshots remain queued in `pending_usb` inside `sync_state.json` and sync automatically once the verified drive is plugged back in.

## 7. Retention Policy Management

- Configure presets (`7`, `15`, `30`, `60`, `90` days, or custom), weekly/monthly buckets, and `min_verified_snapshots` inside **Admin Panel → Backup & Recovery → Schedule & Retention**.
- Always preview with **Apply Retention Policy** (dry-run modal) before confirming deletion.
- CLI dry-run / execute:
  ```bash
  sudo -u peekpage-backup /srv/peekpage/backup/scripts/cleanup_backup.sh
  sudo -u peekpage-backup /srv/peekpage/backup/scripts/cleanup_backup.sh --execute
  ```
- Local PC and USB copies are **never** pruned automatically unless you explicitly opt in.
