# Verification, release, and rollback

These are release gates, not a claim that the current application has passed all of them. Run them in a clean CI environment and a staging environment before any release.

## Local verification commands

Run backend commands from `backend/` with the project's Windows virtual environment:

```powershell
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe manage.py makemigrations --check --dry-run
.\.venv\Scripts\python.exe manage.py test apps.accounts apps.admin_auth apps.products apps.orders config
```

Run frontend checks from the repository root:

```powershell
npm --prefix .\customer-frontend ci
npm --prefix .\customer-frontend run build
npm --prefix .\customer-frontend run lint
npm --prefix .\customer-frontend audit
npm --prefix .\admin-panel ci
npm --prefix .\admin-panel run build
npm --prefix .\admin-panel audit
```

The backend dependency install is pinned by `backend/requirements.lock`; verify an environment with `python -m pip install -r requirements.lock`. Run `pip-audit` in CI when the scanner is available; it is not a runtime dependency. The Docker and Nginx examples require their respective tools for image/config validation. They were not validated in this Windows environment because Docker CLI is unavailable.

## Staging release gates

- Run production settings checks (`manage.py check --deploy`) with generated, disposable validation values; never print them. Confirm production startup fails when required variables are missing or invalid.
- Review every migration and its SQL before applying. Take and verify a restorable backup first. No automatic migrations run at container startup.
- Exercise customer/admin authentication, admin HttpOnly-cookie and CSRF behavior, wrong-purpose JWT rejection, token refresh rotation, logout/revocation, reset token replay/expiry, inactive accounts, rate limits, IDOR boundaries, and all admin permissions.
- Test checkout quotes, stock contention, idempotency, and the production `503` payment-disabled response. Do not create real unpaid production orders.
- Test image byte/pixel limits, image content/type mismatch, edge request-size limits, CSP and all current routes in real browsers.
- Test database unavailability and health probes, mail provider delivery, structured logs for secret/PII leakage, upload persistence, and backup/restore.
- Keep independent PostgreSQL, MongoDB, and media recovery procedures. Alert on audit-write warnings, health failures, throttling spikes, and failed backup jobs.

## Rollback principles

1. Keep each release's immutable image digest, frontend artifact, lockfiles, migration list, and configuration version. Do not roll back by rebuilding mutable dependency ranges.
2. Prefer forward-compatible expand/contract migrations. A previous app image may not work with a destructive/new-only schema.
3. If an application release fails, stop new traffic, preserve logs, and roll back only to a release known to be compatible with the applied schema. Do not run reverse migrations blindly.
4. Restore data only after identifying the exact target and obtaining approval. Restores overwrite data; test them in isolation first.
5. After recovery, verify customer ownership, inventory/order consistency, administrator authorization/revocation, and audit reconciliation before reopening traffic.

No rollback was performed, no history was rewritten, and no deployment was attempted.
