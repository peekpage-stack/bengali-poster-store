# PeekPage — Disaster Recovery Runbook (Full VPS Loss / DB Deletion)

Use this runbook when the original Ubuntu VPS is completely inaccessible, compromised, or its PostgreSQL/MongoDB databases are deleted or corrupted.

## Recovery Objectives (Configure & Measure in Drills)

- **RPO (Recovery Point Objective):** ≤ 24 hours (daily 02:00 AM IST backup).
- **RTO (Recovery Time Objective):** Target 1–2 hours on a freshly provisioned Ubuntu LTS VPS.

## Step-by-Step Full Rebuild

### Phase 1: Isolate & Provision
1. If compromise/ransomware is suspected, **power off or isolate** the old VPS immediately — do not connect recovery keys to it.
2. Provision a fresh Ubuntu LTS VPS with firewall rules (`22` restricted to admin IP, `80`, `443` only).
3. Install runtime packages: Docker / Python 3.11+, PostgreSQL, MongoDB, Nginx, Certbot, Restic, `rsync`, and MongoDB Database Tools.

### Phase 2: Retrieve Encrypted Backup & Recovery Key
1. Obtain the latest verified encrypted repository from your **local computer** (`D:\PeekPageBackups\restic-repo`) or **offline USB pendrive** (`PeekPageBackups/restic-repo`).
2. Transfer the encrypted repository securely (`scp`/`rsync` over SSH) to `/var/backups/peekpage/restic-repo` on the new VPS.
3. Retrieve the Restic recovery password from your offline vault and temporarily place it at `/etc/peekpage-backup/restic.pass` (`chmod 600`).
4. Verify repository integrity before restoring:
   ```bash
   export RESTIC_REPOSITORY=/var/backups/peekpage/restic-repo
   export RESTIC_PASSWORD_FILE=/etc/peekpage-backup/restic.pass
   restic snapshots
   restic check --read-data
   ```

### Phase 3: Extract Snapshot
```bash
mkdir -p /root/dr-extract && chmod 700 /root/dr-extract
restic restore latest --target /root/dr-extract
```

### Phase 4: Restore Databases
1. Create fresh PostgreSQL database and least-privilege user (or apply `postgresql/globals.sql` after reviewing roles).
2. Restore PostgreSQL:
   ```bash
   pg_restore --host=127.0.0.1 --username=<PG_USER> --dbname=bengali_poster_db \
     --no-owner --no-privileges --exit-on-error \
     /root/dr-extract/.../postgresql/database.dump
   ```
3. Restore MongoDB admin auth database:
   ```bash
   mongorestore --config=/etc/peekpage-backup/mongodump.conf \
     --gzip --archive=/root/dr-extract/.../mongodb/admin_portal_db.archive.gz
   ```

### Phase 5: Restore Application, Media & Secrets
1. Restore `customer-frontend/`, `admin-panel/`, `backend/`, and `deploy/` from the snapshot (or re-clone reviewed Git commit).
2. Rebuild dependencies from lockfiles:
   - `backend`: `pip install -r requirements.lock` and `python manage.py collectstatic --noinput`
   - `customer-frontend`: `npm ci && npm run build`
   - `admin-panel`: `npm ci && npm run build`
3. Restore uploaded media into `/srv/peekpage/media/` (or the `peekpage_media` Docker volume), preserving permissions.
4. Restore reviewed `.env.production` / `.env` files. **If recovery followed a security breach, rotate ALL secrets immediately:**
   - `DJANGO_SECRET_KEY`, `ADMIN_JWT_SIGNING_KEY`
   - PostgreSQL password, MongoDB password
   - Razorpay keys, SMTP password, SSH keys, `PEEKPAGE_SYNC_REPORT_TOKEN`

### Phase 6: Validate Before Reopening Traffic
1. Keep Nginx in maintenance mode while checking:
   - `python manage.py check --deploy`
   - `curl -H "X-Forwarded-Proto: https" http://127.0.0.1:8000/health/ready/`
   - Admin login against restored MongoDB `admin_users`
   - Product catalog, Bengali poster images, customer accounts, orders, and payment records
   - Single-poster-image upload restriction still enforced
2. Point DNS to the new VPS, issue/restore TLS certificates via Certbot, and disable maintenance mode.
3. Re-enable `peekpage-backup.timer` and `peekpage-backup-verify.timer`.
4. Securely delete `/root/dr-extract`.
5. Run a fresh manual backup on the rebuilt VPS and verify it syncs cleanly to local PC and USB.
