# PeekPage — Ubuntu VPS Deployment Guide

Replace every `<PLACEHOLDER>` with your real values before executing. **Never run destructive database commands or commit `.env.production` to Git.**

## 1. Prerequisites / Placeholders

- `<VPS_IP>` — Your Ubuntu 22.04/24.04 LTS server public IP
- `<SHOP_DOMAIN>` — Customer storefront (e.g., `shop.yourdomain.com`)
- `<ADMIN_DOMAIN>` — Admin panel (e.g., `admin.yourdomain.com`)
- `<API_DOMAIN>` — Django API (e.g., `api.yourdomain.com`)
- `<ADMIN_PUBLIC_IP>` — Optional static IP (or use SSH tunnel / VPN)

## 2. DNS Configuration

Create `A` records pointing to `<VPS_IP>`:
- `<SHOP_DOMAIN>` → `<VPS_IP>`
- `<ADMIN_DOMAIN>` → `<VPS_IP>`
- `<API_DOMAIN>` → `<VPS_IP>`

> Keep all three on the same registrable domain so HttpOnly `SameSite=Lax` admin cookies work smoothly.

## 3. Initial VPS Setup & Firewall

```bash
sudo apt update && sudo apt upgrade -y
sudo apt install -y curl git nginx certbot python3-certbot-nginx ufw restic postgresql-client
sudo ufw default deny incoming
sudo ufw default allow outgoing
sudo ufw allow OpenSSH
sudo ufw allow 'Nginx Full'
sudo ufw enable
```

## 4. Install Docker & Node.js (for frontend builds)

```bash
curl -fsSL https://get.docker.com | sh
sudo usermod -aG docker $USER
# Log out and back in, then verify: docker compose version

curl -fsSL https://deb.nodesource.com/setup_22.x | sudo -E bash -
sudo apt install -y nodejs
```

## 5. Clone Project & Prepare Persistent Directories

```bash
sudo mkdir -p /srv/peekpage/media /etc/peekpage
sudo chown -R $USER:$USER /srv/peekpage
git clone <YOUR_REPO_URL> /srv/peekpage
sudo chown -R 10001:10001 /srv/peekpage/media
sudo chmod -R u+rwX,go+rX /srv/peekpage/media
```

## 6. Database Setup

### PostgreSQL
- Use managed PostgreSQL (with TLS + CA cert at `/etc/peekpage/postgres-ca.pem`) **or** local PostgreSQL 16 with SSL enabled.
- Create least-privilege user & DB (do not use `postgres` superuser in production).
- Keep port `5432` closed to the public internet.

### MongoDB Atlas (Recommended — Admin Auth ONLY)
1. Preserve collections `admin_users`, `admin_audit_logs`, `admin_roles`.
2. Add `<VPS_IP>` to Atlas Network Access allowlist.
3. Copy the TLS-enabled `mongodb+srv://...` URI into `MONGO_URI`.

### Redis (Optional Recommended)
- To enable local Redis via Compose:
  1. Add `redis>=5.2,<6` in `backend/requirements.lock` and rebuild the API image.
  2. Set `REDIS_URL=redis://127.0.0.1:6379/1` in `deploy/.env.production`.
  3. Start with `docker compose -f deploy/compose.yaml --profile with-redis up -d`.
- If omitting Redis, `deploy/deploy.sh` automatically runs `python manage.py createcachetable` on PostgreSQL.

## 7. Generate Secrets & Create Environment Files

```bash
python3 -c "import secrets; print(secrets.token_urlsafe(48))"  # DJANGO_SECRET_KEY
python3 -c "import secrets; print(secrets.token_urlsafe(48))"  # ADMIN_JWT_SIGNING_KEY (different!)

cp /srv/peekpage/deploy/.env.production.example /srv/peekpage/deploy/.env.production
nano /srv/peekpage/deploy/.env.production
chmod 600 /srv/peekpage/deploy/.env.production
```

Create frontend build-time `.env` files:
```bash
cp /srv/peekpage/customer-frontend/.env.example /srv/peekpage/customer-frontend/.env
cp /srv/peekpage/admin-panel/.env.example /srv/peekpage/admin-panel/.env
# Fill HTTPS URLs and production reCAPTCHA v2 site key
```

## 8. SSL Certificates (Certbot) & Nginx

```bash
sudo cp /srv/peekpage/deploy/nginx/peekpage-proxy-headers.conf /etc/nginx/snippets/
sudo cp /srv/peekpage/backup/deploy/nginx-deny-backups.conf /etc/nginx/snippets/
sudo cp /srv/peekpage/deploy/nginx/peekpage.conf /etc/nginx/sites-available/peekpage
# Replace <SHOP_DOMAIN>, <ADMIN_DOMAIN>, <API_DOMAIN>, and choose admin access option!
sudo ln -s /etc/nginx/sites-available/peekpage /etc/nginx/sites-enabled/peekpage

sudo certbot certonly --nginx -d <SHOP_DOMAIN> -d <ADMIN_DOMAIN> -d <API_DOMAIN>
sudo nginx -t && sudo systemctl reload nginx
```

### Remote Admin Access Options
- **SSH Tunnel (default, safest):** `ssh -L 8443:127.0.0.1:443 user@<VPS_IP>` and access locally.
- **Static IP / VPN:** Uncomment `allow <ADMIN_PUBLIC_IP>/32;` or `allow <VPN_CIDR>;` in `peekpage.conf`.
- **Cloudflare Access:** Restrict origin to Cloudflare IPs + enable Zero Trust JWT policy.

## 9. Deploy Application

```bash
cd /srv/peekpage
chmod +x deploy/deploy.sh deploy/healthcheck.sh
./deploy/deploy.sh
```

The script validates env vars, checks backup readiness, builds both React apps, builds the API Docker image, runs `manage.py check --deploy`, runs additive `migrate --noinput`, creates cache table (if no Redis), collects static files, and verifies `/health/live/` and `/health/ready/`.

## 10. Configure Razorpay Webhook (Live Go-Live)

1. In Razorpay Dashboard → Webhooks, register:
   `https://<API_DOMAIN>/api/payments/razorpay/webhook/`
2. Enable events: `payment.authorized`, `payment.captured`, `payment.failed`, `order.paid`, `refund.created`, `refund.processed`, `refund.failed`.
3. Store the signing secret in `RAZORPAY_WEBHOOK_SECRET`.
4. Only after verifying live KYC and `rzp_live_*` keys, set `RAZORPAY_LIVE_MODE_REQUIRED=True` and restart the API container.

## 11. Backups & Rollback

- Install systemd timers from `backup/deploy/` (`peekpage-backup.timer`, `peekpage-backup-verify.timer`). See `PEEKPAGE_BACKUP_AND_RECOVERY_GUIDE.md`.
- **Rollback:**
  1. Keep previous Docker image tag before updating (`docker tag deploy-api:latest deploy-api:prev`).
  2. Roll back code (`git checkout <prev-tag>`), rebuild frontends, restart container.
  3. Never run destructive DB rollbacks on live order data — restore from pre-deploy Restic snapshot if schema/data recovery is required.
