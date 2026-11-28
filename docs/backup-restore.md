# Backup and restore operations

No backup or restore was executed. Define service ownership, retention, recovery point objective (RPO), and recovery time objective (RTO) before launch.

## What must be protected

- PostgreSQL: customer accounts, products, orders, order items, status history, and migration state.
- MongoDB `admin_portal_db`: administrator credentials and audit records.
- The API media volume: uploaded product artwork. This is separate from both databases.
- Deployment configuration and release identifiers, stored securely and separately from application data. Never include secret files in ordinary backups or Git.

Static frontend assets and collected Django static files are reproducible from a reviewed source revision and lockfiles. Keep deployable release artifacts, but they do not replace data/media backups.

## Backup safeguards

- Use provider-native encrypted backups or encrypted off-host snapshots, with separate backup credentials and narrowly scoped access.
- Maintain an immutable/offline recovery copy and documented retention. Keep database and media snapshots timestamped so the restore set is consistent.
- Do not put database passwords or MongoDB URIs in command-line arguments, terminal transcripts, source control, or backup filenames. Prefer provider backup tooling or protected credential/config files.
- Monitor backup completion and storage capacity. A successful command is not proof of recoverability; schedule regular isolated restore drills.
- Restrict access to backups because they contain customer PII, order/address data, password hashes, administrator credentials, and audit history.

## PostgreSQL example

Run from a protected host with PostgreSQL client tools installed. Let `pg_dump` request credentials through the configured secure mechanism; do not use `PGPASSWORD` in shell history.

```sh
pg_dump --host "$POSTGRES_HOST" --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
  --format=custom --file "bengali-poster-YYYYMMDD.dump"
```

Restore only into an isolated, verified target database after confirming the destination name and obtaining approval. `pg_restore --clean` is destructive to objects in that target; do not run it against an unverified or production database.

```sh
pg_restore --host "$RESTORE_POSTGRES_HOST" --username "$RESTORE_POSTGRES_USER" \
  --dbname "$RESTORE_POSTGRES_DB" --no-owner --no-privileges \
  "bengali-poster-YYYYMMDD.dump"
```

Allow libpq to request a password through the configured secure mechanism; do not embed it in a URL or command argument.

## MongoDB and uploaded media

Use MongoDB's managed backup/snapshot service where possible. If using `mongodump`, supply credentials through a protected MongoDB configuration file or secret manager, not a URI in the command line; back up only the intended admin database and verify the dump contains both `admin_users` and `admin_audit_logs`.

Back up the `peekpage_media` volume (or the chosen production media store) with the same encryption, access controls, and recovery schedule as database backups. Validate image counts and sample checksums during restore. Never restore untrusted media into executable paths.

## Restore drill

1. Select an isolated recovery environment; verify DNS, connection strings, and credentials cannot point to production.
2. Restore PostgreSQL, MongoDB, and media from one consistent recovery point.
3. Apply only reviewed migrations, then run `manage.py check`, database integrity checks, account/order ownership tests, and an administrator token/revocation test.
4. Verify product images, inventory/order relationships, audit logs, and password-reset flows without sending real email.
5. Record duration, missing data, operator steps, and corrective actions. Update RPO/RTO estimates from measured drills.

Backups do not provide point-in-time consistency across PostgreSQL, MongoDB, and media by themselves. Document the acceptable reconciliation process and rehearse it before relying on recovery.
