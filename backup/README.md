# PeekPage — Secure Backup, Synchronization & Disaster Recovery System

This folder contains backup management scripts, configuration templates, local/USB synchronization tools, deployment units, and operational runbooks for **PeekPage** (`customer-frontend`, `admin-panel`, and `backend`).

> **Security notice:** Never store actual backup archives, encryption passwords, recovery keys, database credentials, SSH private keys, or production `.env` files in this Git-tracked folder. Actual encrypted repositories live in protected storage outside the web root (default VPS path: `/var/backups/peekpage/restic-repo`).

## Directory Structure

```text
backup/
├── README.md
├── config/
│   ├── backup_config.example         # VPS backup paths, DB targets, Restic settings
│   └── retention_config.example      # Daily/weekly/monthly retention & safety thresholds
├── scripts/
│   ├── create_backup.sh              # Consistent PostgreSQL + MongoDB + media + source + encrypted config backup
│   ├── restore_backup.sh             # Controlled disaster recovery with pre-restore snapshot & checks
│   ├── verify_backup.sh              # Restic integrity + manifest checksum verification
│   ├── sync_backup.sh                # VPS-side sync readiness & immutable staging helper
│   ├── cleanup_backup.sh             # Retention policy dry-run preview & safe pruning
│   └── backup_status.sh              # JSON status summary for monitoring / Django API
├── manifests/
│   └── backup_manifest.json          # Reference schema for per-snapshot manifests
├── logs/
│   └── .gitkeep                      # Runtime logs ignored by Git (*.log)
├── local-sync/
│   ├── sync_client.py                # Pull-based SSH/SFTP/Restic local PC sync client
│   ├── usb_sync.py                   # Verified USB pendrive sync with drive-ID validation
│   └── sync_config.example           # Template for local PC & USB configuration
├── deploy/
│   ├── peekpage-backup.service       # Systemd oneshot backup service
│   ├── peekpage-backup.timer         # Systemd daily 02:00 Asia/Kolkata timer
│   ├── peekpage-backup-verify.service
│   ├── peekpage-backup-verify.timer  # Weekly repository integrity check
│   ├── peekpage-backup.cron.example  # Alternative cron schedule
│   └── nginx-deny-backups.conf       # Defense-in-depth Nginx rule blocking backup paths
└── documentation/
    ├── BACKUP_GUIDE.md
    ├── RESTORE_GUIDE.md
    ├── SECURITY_GUIDE.md
    └── DISASTER_RECOVERY.md
```

## Protected Data Coverage

1. **PostgreSQL** (`pg_dump -Fc` + `pg_dumpall --globals-only`): customers, profiles, addresses, products, categories, collections, inventory, pricing, orders, order items, payments, refunds, coupons, shipping, site content, notifications, undo actions, backup records, schema, indexes, sequences, and roles.
2. **MongoDB** (`mongodump` scoped to `MONGO_DB_NAME`, default `admin_portal_db`): `admin_users`, `admin_audit_logs`, `admin_roles`, indexes, and metadata.
3. **Uploaded Media**: `backend/media/` (or Docker volume `peekpage_media` / `/srv/peekpage/media/`), preserving poster images, filenames, permissions, and the single-image-per-product constraint.
4. **Application Source Code**: `customer-frontend/`, `admin-panel/`, `backend/`, `deploy/`, excluding `node_modules`, `.venv`/`venv`, `__pycache__`, build caches, temp files, and `.git` objects.
5. **Configuration & Secrets**: encrypted inside the Restic repository (never plaintext `.env` in Git or logs).

## Quick Start

Read the guides in `documentation/` in order:

1. `documentation/SECURITY_GUIDE.md` — Dedicated backup user, Restic password, offline recovery key.
2. `documentation/BACKUP_GUIDE.md` — VPS setup, automatic daily backup, local PC sync, USB pendrive sync.
3. `documentation/RESTORE_GUIDE.md` — Isolated test restores and production restore sequence.
4. `documentation/DISASTER_RECOVERY.md` — Full VPS rebuild from local PC or USB pendrive.
