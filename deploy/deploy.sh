#!/usr/bin/env bash
# ==============================================================================
# PeekPage — Safe VPS Production Deployment Script
# Usage: ./deploy/deploy.sh [--skip-build] [--skip-backup-check]
# SAFETY:
#   - Never drops databases, deletes media, removes backups, or changes DNS/SSL
#   - Never auto-switches Razorpay to live mode
#   - Aborts immediately on missing env vars or failing health checks
# ==============================================================================
set -Eeuo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_FILE="$ROOT_DIR/deploy/.env.production"
COMPOSE_FILE="$ROOT_DIR/deploy/compose.yaml"
MEDIA_DIR="/srv/peekpage/media"
SKIP_BUILD=0
SKIP_BACKUP_CHECK=0

for arg in "$@"; do
  case "$arg" in
    --skip-build) SKIP_BUILD=1 ;;
    --skip-backup-check) SKIP_BACKUP_CHECK=1 ;;
    *) echo "ERROR: Unknown flag: $arg" >&2; exit 2 ;;
  esac
done

echo "[1/9] Validating environment file..."
if [[ ! -r "$ENV_FILE" ]]; then
  echo "ERROR: Missing $ENV_FILE. Copy deploy/.env.production.example and populate secrets." >&2
  exit 1
fi
for required in APP_ENV DJANGO_SECRET_KEY ADMIN_JWT_SIGNING_KEY DJANGO_ALLOWED_HOSTS POSTGRES_DB POSTGRES_USER POSTGRES_PASSWORD POSTGRES_HOST MONGO_URI CUSTOMER_FRONTEND_URL ADMIN_FRONTEND_URL; do
  if ! grep -Eq "^${required}=.+" "$ENV_FILE"; then
    echo "ERROR: Required variable '$required' is missing or empty in $ENV_FILE" >&2
    exit 1
  fi
done
if grep -Eq "<[A-Z0-9_]+>" "$ENV_FILE"; then
  echo "ERROR: Replace all <PLACEHOLDER> values in $ENV_FILE before deploying." >&2
  exit 1
fi

echo "[2/9] Verifying backup readiness..."
if [[ "$SKIP_BACKUP_CHECK" -eq 0 ]]; then
  if [[ -x "$ROOT_DIR/backup/scripts/backup_status.sh" && -r /etc/peekpage-backup/backup.conf ]]; then
    "$ROOT_DIR/backup/scripts/backup_status.sh" || echo "WARN: Check backup status before running migrations."
  else
    echo "WARN: Backup config not found at /etc/peekpage-backup/backup.conf. Ensure a fresh DB backup exists before migrating."
  fi
fi

echo "[3/9] Ensuring persistent media directory exists..."
mkdir -p "$MEDIA_DIR"
chown -R 10001:10001 "$MEDIA_DIR" 2>/dev/null || echo "INFO: Run chown 10001:10001 $MEDIA_DIR as root if needed."
chmod -R u+rwX,go+rX "$MEDIA_DIR"

if [[ "$SKIP_BUILD" -eq 0 ]]; then
  echo "[4/9] Building customer-frontend and admin-panel static bundles..."
  (cd "$ROOT_DIR/customer-frontend" && npm ci && npm run build)
  (cd "$ROOT_DIR/admin-panel" && npm ci && npm run build)
fi

echo "[5/9] Building backend Docker image..."
docker compose -f "$COMPOSE_FILE" build api

echo "[6/9] Starting API container..."
docker compose -f "$COMPOSE_FILE" up -d api

echo "[7/9] Waiting for PostgreSQL & MongoDB readiness..."
docker compose -f "$COMPOSE_FILE" exec -T api python manage.py check --deploy

echo "[8/9] Running safe additive migrations and static collection..."
docker compose -f "$COMPOSE_FILE" exec -T api python manage.py migrate --noinput
if ! grep -Eq "^REDIS_URL=.+" "$ENV_FILE"; then
  docker compose -f "$COMPOSE_FILE" exec -T api python manage.py createcachetable
fi
docker compose -f "$COMPOSE_FILE" exec -T api python manage.py collectstatic --noinput
docker compose -f "$COMPOSE_FILE" exec -T api python manage.py showmigrations --plan | tail -n 20

echo "[9/9] Verifying live/ready health endpoints..."
"$ROOT_DIR/deploy/healthcheck.sh"
echo "Deployment complete. Remember to run 'sudo nginx -t && sudo systemctl reload nginx' after Nginx edits."
