# PeekPage — Backup Security & Encryption Guide

## 1. Encryption & Key Management

- All backup snapshots are encrypted at rest by **Restic** (AES-256-CTR + Poly1305-AES authenticated encryption) before leaving the VPS.
- Production `.env` files, `DJANGO_SECRET_KEY`, `ADMIN_JWT_SIGNING_KEY`, database passwords, MongoDB URIs, SMTP credentials, and Razorpay secrets are stored **only** inside the encrypted Restic repository — never in plaintext, never in Git, never in frontend code, and never in logs.
- **Recovery Key Procedure (Critical):**
  1. Keep `/etc/peekpage-backup/restic.pass` readable only by `peekpage-backup` (`chmod 600`).
  2. Immediately store an **offline copy** in two separate secure places:
     - A dedicated password manager vault (e.g., Bitwarden/1Password) with MFA.
     - A printed sealed envelope or hardware-encrypted USB stored separately from the backup USB pendrive.
  3. Test decrypting a snapshot with the offline copy quarterly (`restic snapshots` with a temp password file).
  4. Never email or chat the recovery password in plaintext.

## 2. Ransomware & Tamper Protection

- Separate OS account (`peekpage-backup`) owns `/var/backups/peekpage`; the Django web app does not have permission to delete the backup repository.
- Pull-based sync: the VPS **never** has SSH or filesystem access to the local PC or USB pendrive.
- Keep the USB pendrive **offline** (disconnected) between scheduled syncs for true air-gapped recovery.
- Optional immutable/append-only backend: mirror Restic data to an append-only S3/B2 bucket with object lock or run `restic-rest-server --append-only` on a separate backup host.

## 3. Access Control & API Hardening

- Only administrators authenticated via MongoDB AND holding the `backups` permission (or `super_admin`) can access `/api/admin-portal/backups/*`.
- All mutating endpoints enforce CSRF verification, input regex validation (`^[A-Za-z0-9._-]{4,80}$`), rate limiting, and `shell=False` execution.
- Restore, delete, and retention cleanup execution require explicit confirmation **plus** administrator password re-verification against MongoDB bcrypt hashes.
- `/api/admin-portal/backups/sync-report/` requires a dedicated constant-time token (`X-PeekPage-Sync-Token` matching `PEEKPAGE_SYNC_REPORT_TOKEN`) and fails closed (`403`) if unconfigured.

## 4. Audit Logging & Secret Scrubbing

- Every sensitive event (create, verify, restore, delete, retention change, cleanup, failed re-auth) is logged to both PostgreSQL `backups_audit_event` and MongoDB `admin_audit_logs`.
- Log sanitization automatically redacts URIs containing credentials, passwords, tokens, and API keys.
- Nginx blocks public HTTP access to backup directories and archive extensions (`backup/deploy/nginx-deny-backups.conf`).
