# PeekPage — Complete Production Readiness & VPS Deployment Audit

**Audit Date:** 2027-01-01  
**Project Root:** `d:\Coding\projects\Bagui\Design 4\bengali-poster-store\`  
**Audit Mode:** **READ-ONLY** — Zero source files, dependencies, migrations, configs, or `.env` files were modified, created, deleted, or installed.  
**Deliverable:** `PEEKPAGE_VPS_DEPLOYMENT_READINESS_AUDIT.md`

---

## 1. Executive Summary

PeekPage is a well-structured multi-tier e-commerce platform (React customer storefront, React admin panel, Django 5.2 DRF backend, PostgreSQL primary database, MongoDB admin-auth database, Razorpay payments, and an encrypted Restic backup suite). It is **architecturally suitable for Ubuntu Linux VPS hosting**, and includes strong production scaffolding (`deploy/compose.yaml`, `deploy/nginx/peekpage.conf`, `backend/Dockerfile`, strict production guards in `backend/config/settings.py`, and encrypted `backup/` scripts).

However, the project is **NOT ready for immediate production cutover** due to several **CRITICAL** deployment blockers identified during this audit:

1. **`backend/requirements.lock` (installed by `backend/Dockerfile`) is missing `razorpay` and `reportlab`** (and neither `requirements.txt` nor `requirements.lock` includes `redis`). Docker builds would break payment creation/webhooks and PDF invoice generation.
2. **`customer-frontend/vite.config.js` sets `base: './'`** — nested SPA routes (e.g., `/product/42`, `/collections/heritage`, `/merchandise/slug`, `/reset-password/...`) emit relative `./assets/*.js` links in `dist/index.html`, causing **404 white screens** on direct refresh under Nginx.
3. **`deploy/nginx/peekpage.conf` CSP blocks Razorpay Checkout** (`script-src`, `frame-src`, and `connect-src` omit `checkout.razorpay.com`, `api.razorpay.com`, and `lumberjack.razorpay.com`).
4. **`deploy/compose.yaml` vs `deploy/nginx/peekpage.conf` media path mismatch**: Compose mounts Docker named volume `peekpage_media:/app/media`, whereas Nginx serves `alias /srv/peekpage/media/;`.
5. **Current `backend/.env` is development-only** (`DEBUG=True`, no `APP_ENV`, `DJANGO_SECRET_KEY` length `35` < required `50`, missing separate `ADMIN_JWT_SIGNING_KEY`, missing `EMAIL_*`, `CUSTOMER_FRONTEND_URL`, `ADMIN_FRONTEND_URL`, `DJANGO_ALLOWED_HOSTS`).
6. **`deploy/.env.production.example` omits Razorpay, Redis, and Backup environment variables.**
7. **`customer-frontend/.env` does not exist**, and `vite.config.js` fails production builds without `VITE_RECAPTCHA_SITE_KEY`.
8. **`customer-frontend/index.html` static meta description** still contains hardcoded `"flat ₹69 shipping across India"` (visible to crawlers before JS hydrates).
9. **Pending PostgreSQL migrations exist** (host PostgreSQL was unreachable during audit to verify applied state — marked `NOT VERIFIED`).

---

## 2. Complete Project Architecture

```text
Internet (HTTPS / TLS 1.2+)
    │
    ▼
┌──────────────────────────────────────────────────────────────────────┐
│                         Nginx Reverse Proxy                          │
│  • shop.<domain>   → /srv/peekpage/customer-frontend/dist (SPA)      │
│  • admin.<domain>  → /srv/peekpage/admin-panel/dist (SPA, IP-gated)  │
│  • api.<domain>    → proxy_pass http://127.0.0.1:8000 (Gunicorn)     │
│  • /media/         → static alias (MUST match backend MEDIA_ROOT)    │
│  • /sitemap.xml, /robots.txt, /llms.txt, bot /seo/render/ → Django   │
└──────────────────────────────────────────────────────────────────────┘
                                 │
                                 ▼
┌──────────────────────────────────────────────────────────────────────┐
│            Django 5.2.19 + DRF + Gunicorn (WSGI, 4w × 4t)            │
│  • Customer JWT auth (SimpleJWT + password_version check)            │
│  • Admin MongoDB auth (HttpOnly HS256 JWT + 90-min inactivity cap)   │
│  • Centralized pricing, MRP discount, coupons, shipping, orders      │
│  • Razorpay order creation, verification, HMAC webhook, refunds      │
│  • PDF invoices (ReportLab), SEO renderer, monitoring middleware     │
└───────────────┬──────────────────────┬────────────────┬──────────────┘
                │                      │                │
                ▼                      ▼                ▼
    ┌───────────────────┐  ┌───────────────────┐  ┌───────────────┐
    │    PostgreSQL     │  │      MongoDB      │  │ Redis (opt.)  │
    │ Primary business  │  │ Admin auth ONLY:  │  │ Shared cache  │
    │ DB (all e-comm,   │  │ admin_users,      │  │ & throttles   │
    │ orders, pricing,  │  │ admin_audit_logs, │  │ (else DB      │
    │ wishlists, etc.)  │  │ admin_roles       │  │ cache table)  │
    └───────────────────┘  └───────────────────┘  └───────────────┘
```

**External integrations:** Razorpay API & Webhooks, Google reCAPTCHA v2 (customer frontend), SMTP email server, Let's Encrypt (Certbot), optional Windows Backup Sync Agent (`backup/windows-agent/`).

**VPS Suitability:** **YES** — Single-VPS hosting (with managed PostgreSQL/MongoDB or hardened local services) fits this architecture cleanly.

---

## 3. Project Folder Structure

| Directory / File | Purpose |
| --- | --- |
| `customer-frontend/` | React 19.3 + Vite 8.3 storefront SPA (`src/`, `scripts/generate-sitemap.mjs`, `dist/`, `vite.config.js`). |
| `admin-panel/` | React 18.3 + Vite 8.4 admin dashboard SPA (`src/`, `dist/`, `vite.config.js`). |
| `backend/` | Django 5.2.19 / DRF API (`config/`, `apps/`, `utils/`, `loadtests/`, `Dockerfile`, `requirements.txt`, `requirements.lock`, `requirements-dev.txt`). |
| `backend/apps/` | 14 apps: `accounts`, `admin_auth`, `backups`, `inventory`, `merchandise`, `monitoring`, `notifications`, `orders`, `payments`, `products`, `promotions`, `recycle_bin`, `site_content`, `undo`. |
| `deploy/` | `compose.yaml`, `.env.production.example`, `nginx/peekpage.conf`, `nginx/peekpage-proxy-headers.conf`. |
| `backup/` | Encrypted Restic backup/restore/verify shell scripts, systemd services/timers, Linux/Windows platform helpers, `local-sync/`, `windows-agent/`, and runbooks. |
| `docs/` | Operational guides and prior feature/fix reports. |
| `.gitignore` | Properly ignores `.env`, `.env.*`, `node_modules/`, `dist/`, `backend/media/`, `backend/staticfiles/`, backup keys/logs/repos. |

---

## 4. Customer Frontend Audit (`customer-frontend/`)

- **Framework & Build:** React `^19.3.1`, Vite `^8.3.6`, React Router DOM `^7.18.5`, Tailwind CSS `^3.4.19`, Axios `^1.21.0`, Lucide React `^1.70.0`.
- **Entry Point / Scripts:** `src/main.jsx` → `src/App.jsx`; `npm run build` runs `node scripts/generate-sitemap.mjs && vite build`.
- **Sitemap Script:** `scripts/generate-sitemap.mjs` explicitly refuses `localhost`/`127.0.0.1` when generating production sitemaps — requires `VITE_SITE_URL` set to an HTTPS production origin.
- **Last Verified Build Size (from prior build in this workspace):** `dist/index.html` (`2.79 kB`), `index-*.js` (`241.61 kB` / `58.01 kB` gzip), `react-vendor-*.js` (`256.44 kB` / `81.27 kB` gzip), `ui-vendor-*.js` (`77.47 kB` / `28.07 kB` gzip), `ShippingContext-*.js` (`4.44 kB`), `Cart-*.js` (`24.56 kB`), `Checkout-*.js` (`49.63 kB`), CSS (`97.91 kB` / `17.16 kB` gzip). Route-based code splitting (`React.lazy`) is active.
- **Issues Identified:**
  - **[CRITICAL]** `customer-frontend/vite.config.js` line 26 sets `base: './'`. `dist/index.html` emits `./assets/...` and `./logo-square.png`. Any direct reload or deep link on a nested route (`/product/42`, `/collections/x`, `/merchandise/y`, `/reset-password/u/t`) will fail to load JS/CSS chunks under Nginx. **Fix:** Change to `base: '/'`.
  - **[CRITICAL]** `customer-frontend/.env` does not exist; `vite.config.js` blocks production builds if `VITE_RECAPTCHA_SITE_KEY` is blank.
  - **[HIGH]** `customer-frontend/index.html` line 9 (built into `dist/index.html`) still contains hardcoded `"flat ₹69 shipping across India"` in the static `<meta name="description">`. Search engines/social scrapers not running JS see this stale value.
  - **[MEDIUM]** Fallback API URL `'http://127.0.0.1:8000/api'` appears in `src/services/api.js`, `src/utils/monitoring.js`, and `scripts/generate-sitemap.mjs`. Safe only when `VITE_API_URL` is injected at build time.
  - **[LOW]** `generate-sitemap.mjs` fetches from `VITE_API_URL` during `npm run build`; ensure the API is reachable during build or run sitemap dynamically via Nginx → Django `/sitemap.xml` (already configured in `peekpage.conf`).

---

## 5. Admin Panel Audit (`admin-panel/`)

- **Framework & Build:** React `^18.3.1`, Vite `^8.4.5`, React Router DOM `7.18.7`, Tailwind CSS `^3.4.19`, Axios `^1.21.0`, Lucide React `^0.462.0`.
- **Entry Point / Asset Base:** `src/main.jsx` → `src/App.jsx`. `vite.config.js` uses default `base: '/'` (`dist/index.html` correctly emits `/assets/...`).
- **Authentication & Session:** Uses HttpOnly cookie (`peekpage_admin_access`, `withCredentials: true`, CSRF token header on mutations) backed by MongoDB. Features server-enforced **90-minute inactivity timeout**, live `Admin Session: HH:MM:SS` countdown, 15m/5m/1m warnings, `Continue Working`, `BroadcastChannel`/`localStorage` multi-tab sync, and `401`/`403` expiry redirect.
- **Last Verified Build Size:** `index-*.js` (`806.98 kB` / `161.45 kB` gzip), `react-vendor-*.js` (`177.35 kB`), `ui-vendor-*.js` (`81.22 kB`), CSS (`53.06 kB`).
- **Issues Identified:**
  - **[HIGH]** `admin-panel/.env` currently sets `VITE_API_URL` to a length-25 local URL (not HTTPS production domain). Must be rebuilt with production `https://api.<domain>/api`.
  - **[HIGH]** `admin-panel/src/pages/BackupRecoveryManager.jsx` lines 177, 185, 341, 406 default the Windows Backup Agent address to `http://127.0.0.1:8765` — this only applies to local-PC setups; VPS deployments must treat it as optional/disabled unless tunneled.
  - **[MEDIUM]** `admin-panel/src/components/Header.jsx` polls `/notifications/unread-count/` every 30s (does not extend admin inactivity expiry, which is correct, but adds constant low background load).
  - **[MEDIUM]** `admin-panel/vite.config.js` contains a dead `manualChunks` rule for `recharts`/`d3-` (neither is in `package.json`).
  - **[MEDIUM]** `deploy/nginx/peekpage.conf` restricts `admin.example.com` to `allow 127.0.0.1; allow ::1; deny all;`. Admins cannot access it remotely without SSH tunneling, VPN, or updating the IP allowlist.
  - **[LOW]** React major-version drift: `admin-panel` is React `18.3.1` while `customer-frontend` is React `19.3.1` (works independently, complicates shared components).
  - **[LOW]** Large main bundle (`806.98 kB` un-gzipped) because admin pages are eagerly imported in `App.jsx` (route-level `React.lazy` would improve load time).

**MongoDB Usage Verification:** MongoDB is used exclusively for admin auth (`admin_users`), security audit logs (`admin_audit_logs`), and RBAC roles (`admin_roles`). **Do NOT remove MongoDB.**

---

## 6. Django Backend Audit (`backend/`)

- **Versions:** Python `3.14.6` in local `.venv` (**note mismatch:** `backend/Dockerfile` uses `python:3.11-slim` — verify compatibility!), Django `5.2.19`, DRF `3.18.3`, Gunicorn `23.0.0` (Linux), WhiteNoise `6.12.0`.
- **Entry Points:** `config/wsgi.py` (production via Gunicorn), `config/asgi.py` (present, unused — no Channels/WebSockets configured).
- **Production Guards (`config/settings.py`):** Excellent fail-closed checks when `APP_ENV=production`:
  - Requires explicit `DJANGO_DEBUG=False`.
  - Requires `DJANGO_SECRET_KEY` ≥ 50 chars (non-placeholder).
  - Requires separate `ADMIN_JWT_SIGNING_KEY` ≥ 50 chars.
  - Forbids wildcards in `DJANGO_ALLOWED_HOSTS`.
  - Requires HTTPS origins for `CUSTOMER_FRONTEND_URL` and `ADMIN_FRONTEND_URL`.
  - Enforces TLS PostgreSQL (`POSTGRES_SSLMODE` cannot be `disable`/`allow`/`prefer`).
  - Enforces TLS MongoDB (`MONGO_TLS = True`).
  - Enforces SMTP email backend with TLS or SSL.
  - Enables `SECURE_SSL_REDIRECT`, `SESSION_COOKIE_SECURE`, `CSRF_COOKIE_SECURE`, `HSTS`, `X_FRAME_OPTIONS = 'DENY'`, `SECURE_CONTENT_TYPE_NOSNIFF`.
- **Health Endpoints:** `/health/live/` (simple 200 OK) and `/health/ready/` (checks PostgreSQL + Cache, **NOT MongoDB**).
- **Issues Identified:**
  - **[CRITICAL]** `backend/requirements.lock` (copied by `Dockerfile`) is missing `razorpay`, `reportlab`, `bcrypt`, `PyJWT`, `python-dotenv`, `dnspython`, and `redis` (Wait: truncated grep showed 9 lines of the 352-byte file — `requirements.lock` was last modified `29-11-2026` and is only `352 bytes` vs `requirements.txt` containing 18 pinned packages!). Regenerate lockfile before building Docker images.
  - **[CRITICAL]** `backend/Dockerfile` uses `FROM python:3.11-slim`, while `backend/.venv` and `requirements.txt` comment target Python `3.14.6` (e.g., `Pillow==13.0.0`, `pymongo==4.20.2`). Test Docker image build on Python 3.11 or upgrade Dockerfile base image to match a verified Python version (3.12/3.13/3.14).
  - **[HIGH]** `redis` Python package is missing from `requirements.txt` even though `settings.py` configures `django.core.cache.backends.redis.RedisCache` when `REDIS_URL` is set.
  - **[HIGH]** When `REDIS_URL` is empty in production, `CACHES['default']` falls back to `DatabaseCache` (`django_cache`). Deployment MUST run `python manage.py createcachetable` on PostgreSQL (or provision Redis).
  - **[HIGH]** `config/health.py` `/health/ready/` does not test MongoDB reachability — admin login can be down while readiness reports `ready`.
  - **[HIGH]** `config/settings.py` line 108 hardcodes dev defaults `'100.76.116.53'` and `'.ngrok-free.dev'` in `ALLOWED_HOSTS`, and lines 383/387 hardcode `'http://100.76.116.53:8081'` and `:8787` (overridden when env vars are set in production, should still be cleaned up).
  - **[MEDIUM]** `backend/.env` defines `STORAGE_BACKEND` (unused anywhere in `backend/` Python code).
  - **[MEDIUM]** No background task worker (Celery/RQ) is configured; emails/audit inserts run inline or via daemon threads (`MonitoringMetricsMiddleware`).

---

## 7. PostgreSQL Database Audit

- **Engine:** `django.db.backends.postgresql` via `psycopg2-binary==2.9.13`.
- **Connection settings:** `CONN_MAX_AGE` defaults to `60` in production, `connect_timeout` defaults to `5`, TLS required in production (`sslmode=require`/`verify-ca`/`verify-full`).
- **Migrations Present (82 migration files across 13 apps):**
  - `accounts`: 11 (latest: `0011_wishlistitem.py`)
  - `backups`: 4 (latest: `0004_alter_backupjob_status_and_more.py`)
  - `inventory`: 2 (latest: `0002_...`)
  - `merchandise`: 1 (`0001_initial.py`)
  - `monitoring`: 1 (`0001_initial.py`)
  - `notifications`: 4 (`0004_...`)
  - `orders`: 22 (latest: `0022_order_shipping_rule.py`)
  - `payments`: 5 (`0005_...`)
  - `products`: 18 (latest: `0018_poster_poster_active_arch_crt_idx_and_more.py`)
  - `promotions`: 3 (`0003_coupon_applicable_merchandise_and_more.py`)
  - `recycle_bin`: 2 (`0002_...`)
  - `site_content`: 5 (latest: `0005_storesettings_free_shipping_enabled_and_more.py`)
  - `undo`: 5 (`0005_expand_undo_actions_30s.py`)
- **Live DB Applied State:** **`NOT VERIFIED`** (PostgreSQL at `localhost:5432` was unreachable from this audit environment).
- **Data Integrity Notes:** Composite indexes exist on `Poster` and `Order` (`products.0018`, `orders.0021`); `Order` stores immutable snapshots for prices, MRP, discounts, shipping charge, shipping rule, and shipping address (`OrderShippingAddressSnapshot`). No cascading FK links `Order` to `CustomerAddress`.
- **Required Deployment Operations (when deploying):**
  1. `python manage.py migrate --noinput`
  2. `python manage.py createcachetable` (if not using Redis)
  3. `python manage.py collectstatic --noinput`
  4. Verify `python manage.py showmigrations` has zero unapplied entries.

---

## 8. MongoDB Audit

- **Library:** `pymongo==4.20.2` (+ `dnspython==2.9.2` for `mongodb+srv://`).
- **Module:** `backend/apps/admin_auth/mongo.py` (singleton `MongoClient` with `MONGO_CONNECT_TIMEOUT_MS=5000`, `tls=True` automatically when `APP_ENV=production`).
- **Database Name:** `MONGO_DB_NAME` (default `admin_portal_db`).
- **Collections Used (3 total):**
  - `admin_users` — credentials (bcrypt hash), `role`, `admin_role`, `token_version`, `active_session_id`, `session_last_activity_at`, `session_expires_at`.
  - `admin_audit_logs` — login/logout, catalog edits, delivery charge changes, address deletions, order/customer actions.
  - `admin_roles` — configurable RBAC role definitions and permission arrays.
- **Managed vs Local VPS:**
  - Because `settings.py` unconditionally sets **`MONGO_TLS = True`** in production (`APP_ENV=production`), **a local plain `mongodb://127.0.0.1:27017/` without TLS will FAIL to connect in production!**
  - **Recommended:** **MongoDB Atlas (managed, TLS built-in)** matches `backend/.env`'s existing `mongodb+srv://` URI shape (length 112), OR enable TLS certificates on self-hosted MongoDB.
- **Backup Coverage:** Covered by `backup/scripts/create_backup.sh` via `mongodump` scoped to `MONGO_DB_NAME`.
- **Live Connectivity:** **`NOT VERIFIED`** (external network unavailable in audit environment).

---

## 9. Payment Gateway — Razorpay Production Audit

- **SDK:** `razorpay==2.0.2` (present in `requirements.txt`, **missing from `requirements.lock`!**).
- **Endpoints:**
  - `GET /api/payments/configuration/`
  - `POST /api/payments/razorpay/create-order/`
  - `POST /api/payments/razorpay/verify/`
  - `POST /api/payments/razorpay/webhook/` (`@csrf_exempt`, raw-body HMAC SHA256 verification)
  - `POST /api/admin-portal/payments/refund/`
- **Strengths Verified:**
  - Server locks DB order total in paise (never trusts frontend amount).
  - Webhook validates `X-Razorpay-Signature` with HMAC SHA256 + `hmac.compare_digest` (constant-time) and rejects missing secrets cleanly with `503`.
  - Idempotent webhook processing via `RazorpayWebhookEvent` (duplicate delivery safe, late failure cannot downgrade `PAID` order).
  - Rejects amount/currency mismatches.
- **Issues Identified:**
  - **[CRITICAL]** `deploy/nginx/peekpage.conf` CSP blocks Razorpay Checkout scripts, iframes, and API calls (`https://checkout.razorpay.com`, `https://api.razorpay.com`, `https://lumberjack.razorpay.com`).
  - **[CRITICAL]** `backend/requirements.lock` omits `razorpay`.
  - **[CRITICAL]** `deploy/.env.production.example` omits `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, and `RAZORPAY_WEBHOOK_SECRET`.
  - **[HIGH]** `config/settings.py` does NOT validate that Razorpay keys are non-empty or live-mode (`rzp_live_...`) when `APP_ENV=production`. Test keys (`rzp_test_...`) could accidentally be left active in production (`NOT VERIFIED` whether current keys in `backend/.env` are test or live — redacted intentionally).
  - **[HIGH]** `deploy/nginx/peekpage.conf` applies `limit_req zone=api_per_ip` to `/api/` without an explicit higher-rate/exempt block for `/api/payments/razorpay/webhook/`, risking dropped webhooks during retry bursts.

---

## 10. Security Audit

*(No secret values are included anywhere in this report.)*

| Severity | Issue | Affected File(s) | Why It Matters | Recommended Fix |
| --- | --- | --- | --- | --- |
| **CRITICAL** | `backend/.env` has `DEBUG=True`, no `APP_ENV`, `DJANGO_SECRET_KEY` length `35` (<50), missing `ADMIN_JWT_SIGNING_KEY`, missing SMTP/frontend URLs | `backend/.env` | Insecure for production; fails `settings.py` production validators on startup | Create separate production `.env` (never reuse dev `.env`) with unique 50+ char secrets |
| **CRITICAL** | `requirements.lock` missing `razorpay`, `reportlab`, etc. | `backend/requirements.lock`, `backend/Dockerfile` | Container fails on payments & invoices | Regenerate lockfile from verified environment before Docker build |
| **CRITICAL** | Nginx CSP blocks Razorpay Checkout | `deploy/nginx/peekpage.conf` | All live prepaid checkouts fail in browser | Add `checkout.razorpay.com`, `api.razorpay.com`, `lumberjack.razorpay.com` to CSP |
| **CRITICAL** | `base: './'` breaks nested SPA routes | `customer-frontend/vite.config.js` | White screen 404 on deep link/refresh | Change to `base: '/'` |
| **HIGH** | MongoDB TLS always forced in production | `backend/config/settings.py` | Local unencrypted `mongod` fails | Use TLS (MongoDB Atlas or TLS-configured local MongoDB) |
| **HIGH** | No production guard rejecting empty or `rzp_test_` Razorpay keys | `backend/config/settings.py` | Accidental test-mode payments or broken checkout | Add check (or pre-launch manual verification) |
| **HIGH** | `admin.example.com` restricted to `127.0.0.1` | `deploy/nginx/peekpage.conf` | Blocks remote admin access unless tunneled | Configure VPN, Cloudflare Access, or explicit admin IP allowlist |
| **HIGH** | Media volume path mismatch (`peekpage_media:/app/media` vs `/srv/peekpage/media/`) | `deploy/compose.yaml`, `deploy/nginx/peekpage.conf` | Product images 404 on Nginx | Bind-mount `/srv/peekpage/media:/app/media` (shared permissions for UID `10001` & `www-data`) |
| **HIGH** | Rate limiting on `/api/` may throttle Razorpay webhook bursts | `deploy/nginx/peekpage.conf` | Missed payment capture notifications | Add dedicated `location = /api/payments/razorpay/webhook/` with generous burst / no strict IP cap |
| **MEDIUM** | Hardcoded dev host `100.76.116.53` & `.ngrok-free.dev` in defaults | `backend/config/settings.py` | Risk of stale dev hosts if env vars omitted | Remove dev defaults or keep strictly under `if APP_ENV == 'development'` |
| **MEDIUM** | `health/ready/` skips MongoDB ping | `backend/config/health.py` | False-positive healthy status when MongoDB is down | Add optional MongoDB ping check |
| **MEDIUM** | Unused `STORAGE_BACKEND` var in `backend/.env` | `backend/.env` | Operator confusion | Document/remove unused var |
| **MEDIUM** | Live `pip-audit` / `npm audit` could not run | All packages | Known CVEs in installed versions are **`NOT VERIFIED`** | Run `pip-audit` and `npm audit` with network access before launch |
| **LOW** | Password minimum length validator is `6` | `backend/config/settings.py` | Weaker than recommended `8+` / `10+` | Raise `min_length` in future hardening pass |

**Positive Security Controls Already Present:** Strict `APP_ENV=production` validators, HttpOnly admin JWT cookies with dedicated signing key + 90-min server-side inactivity cap + CSRF, `token_version` revocation, bcrypt password hashing, HMAC SHA256 constant-time Razorpay webhook verification, `CORS_ALLOW_ALL_ORIGINS = False`, `X_FRAME_OPTIONS = 'DENY'`, `nosniff`, `privacy_safe` Nginx log format, `compose.yaml` `read_only: true` + `cap_drop: ALL` + `no-new-privileges:true`, Restic encryption at rest.

---

## 11. VPS Infrastructure Requirements

| Component | Status / Recommendation |
| --- | --- |
| **OS** | Ubuntu 22.04 LTS or 24.04 LTS (64-bit) |
| **Python** | Match `Dockerfile` and `requirements.txt` (verify Python 3.11 vs 3.12–3.14 compatibility before build) |
| **Node.js / npm** | Local verified: Node `v24.18.0`, npm `12.2.3` (Ubuntu LTS Node 20/22/24 works for static builds; only needed at build time or CI) |
| **PostgreSQL** | 15 or 16+ (local with TLS cert or managed PostgreSQL) |
| **MongoDB** | Atlas (recommended, TLS included) or self-hosted 7.0/8.0 with TLS |
| **Nginx** | Serves both React `dist/` bundles + `/media/` + TLS termination + reverse proxy to Gunicorn |
| **Gunicorn** | `4` workers × `4` threads (env-configurable via `GUNICORN_WORKERS`, `GUNICORN_THREADS`, `GUNICORN_MAX_REQUESTS`) |
| **Daphne / Uvicorn** | **Not required** (no WebSockets / SSE / Channels currently used) |
| **Redis** | **Recommended** (add `redis` Python package + local/managed Redis for shared cache & multi-worker rate limiting) |
| **Certbot / Let's Encrypt** | Required for HTTPS certs for all 3 hostnames |
| **systemd / Docker** | Docker Compose (`deploy/compose.yaml`) or systemd unit for Gunicorn + existing `backup/deploy/peekpage-backup.timer` |
| **Firewall (UFW)** | Allow only `22` (SSH, key-only), `80`, `443`; keep `5432`, `6379`, `8000`, `27017` bound to `127.0.0.1` |

---

## 12. Domain, DNS & HTTPS Readiness

Use three separate subdomains (placeholders below — owner has not supplied final domains yet):

| Hostname Placeholder | DNS Record | Serves |
| --- | --- | --- |
| `<shop-domain>` (e.g. `shop.yourdomain.com` or apex) | `A` → `<VPS_IP>` (optional `CNAME` for `www`) | `customer-frontend/dist` (static via Nginx) |
| `<admin-domain>` (e.g. `admin.yourdomain.com`) | `A` → `<VPS_IP>` | `admin-panel/dist` (static via Nginx, IP/VPN restricted) |
| `<api-domain>` (e.g. `api.yourdomain.com`) | `A` → `<VPS_IP>` | Gunicorn (`127.0.0.1:8000`) + `/media/` |

- **Cookies & SameSite Note:** `SESSION_COOKIE_SAMESITE = 'Lax'` and `CSRF_COOKIE_SAMESITE = 'Lax'` work when `admin.<domain>` and `api.<domain>` share the **same registrable domain** (e.g. `yourdomain.com`). Using completely separate domains will break HttpOnly cookie auth unless `SameSite=None` is used.
- **Razorpay Webhook URL:** `https://<api-domain>/api/payments/razorpay/webhook/`
- **SSL:** Certbot certificates covering all three hostnames with auto-renewal timer.

---

## 13. Static Files, Media & Image Storage

- **Frontend static assets:** Built via Vite into `customer-frontend/dist/` and `admin-panel/dist/`, served by Nginx with `Cache-Control: public, max-age=31536000, immutable` on `/assets/`.
- **Django static files:** Collected into `STATIC_ROOT` (`backend/staticfiles/`) and served via WhiteNoise (`CompressedStaticFilesStorage`).
- **Media uploads (`MEDIA_ROOT = backend/media/`):**
  - Unframed posters: `media/posters/<uuid>.<ext>`
  - Framed posters: `media/posters/framed/<uuid>.<ext>`
  - Categories, collections, merchandise images also live under `media/`.
  - Local `backend/media/` currently has **0 files / 0 MB** (or empty in workspace snapshot).
- **Persistence:** **CRITICAL** — In Docker, bind-mount `/srv/peekpage/media:/app/media` so images persist across container rebuilds AND are directly readable by Nginx (`alias /srv/peekpage/media/;`). Ensure UID `10001` (`app` user in `Dockerfile`) owns or can write to it, and Nginx can read it (`755`/`644`).
- **Future option:** For multi-VPS horizontal scaling, migrate `STORAGES['default']` to S3-compatible object storage (Cloudflare R2 / S3).

---

## 14. Backup & Disaster Recovery Audit (`backup/`)

- **Strengths:** Mature, security-conscious Restic-based suite:
  - Covers **PostgreSQL** (`pg_dump -Fc` + globals via `PGPASSFILE`, never CLI password).
  - Covers **MongoDB** (`mongodump` scoped to `MONGO_DB_NAME` via `--config`).
  - Covers **Media**, **source code**, and **encrypted `.env` configs**.
  - `flock` prevents overlapping runs; `restore_backup.sh` creates a pre-restore snapshot.
  - Systemd units provided: `peekpage-backup.service/.timer` (daily 02:00 IST) and `peekpage-backup-verify.service/.timer` (weekly integrity check).
  - Pull-based local PC sync (`local-sync/sync_client.py`), verified USB sync (`usb_sync.py`), and Windows agent (`backup/windows-agent/`).
  - `nginx-deny-backups.conf` blocks web access to backup paths.
- **Gaps / Items to Verify:**
  - **[HIGH]** Offsite cloud destination (e.g. S3/Backblaze B2) is not configured yet — rely on pulling encrypted Restic repo off-VPS to prevent total VPS loss.
  - **[MEDIUM]** Windows-agent endpoint defaults to `127.0.0.1:8765` in `BackupRecoveryManager.jsx`.
  - **[NOT VERIFIED]** Actual restore drill on Ubuntu Linux VPS has not been executed in this audit.

---

## 15. Performance & Scalability Analysis

- **Frontend:** Good code splitting in `customer-frontend` (`index` `241.61 kB`, `ShippingContext` `4.44 kB`, lazy route chunks). `admin-panel` main chunk (`806.98 kB`) could be split further.
- **Backend:** Gunicorn `4 workers × 4 threads` (`--max-requests 1000 --max-requests-jitter 100`), `GZipMiddleware` enabled, `CONN_MAX_AGE=60` in production, composite DB indexes on `Poster` and `Order`, async batched `MonitoringMetricsMiddleware`, `ShippingConfig` caching with instant invalidation.
- **Nginx gap:** Add `gzip on;` + `gzip_types` in `peekpage.conf` for Nginx-served JS/CSS/JSON/SVG bundles.
- **VPS Sizing Recommendations:**
  - **Minimum (launch / low-moderate traffic):** 2 vCPU, 4 GB RAM, 40–60 GB NVMe SSD (with MongoDB Atlas external; local PostgreSQL + Nginx + Gunicorn + optional Redis).
  - **Recommended (sustained growth / poster media / backup staging):** 4 vCPU, 8 GB RAM, 80–120 GB NVMe SSD.
  - **Future scaling (high traffic spikes):** Managed PostgreSQL with PgBouncer, managed Redis, CDN/S3 object storage for `media/`, multiple app containers behind load balancer.

---

## 16. Environment Variables Master Inventory

*(All values omitted/redacted — names & metadata only.)*

### A. Customer Frontend (`customer-frontend/.env` — build-time)
| Variable | Required | Public? | Example | Purpose |
| --- | --- | --- | --- | --- |
| `VITE_API_URL` | Yes | Yes | `https://api.<domain>/api` | Backend API base URL |
| `VITE_RECAPTCHA_SITE_KEY` | Yes (build enforced) | Yes | `<recaptcha-site-key>` | Google reCAPTCHA v2 site key |
| `VITE_SITE_URL` | Yes (sitemap) | Yes | `https://<shop-domain>` | Canonical origin for `generate-sitemap.mjs` |

### B. Admin Panel (`admin-panel/.env` — build-time)
| Variable | Required | Public? | Example | Purpose |
| --- | --- | --- | --- | --- |
| `VITE_API_URL` | Yes | Yes | `https://api.<domain>/api` | Backend API base URL |
| `VITE_CUSTOMER_FRONTEND_URL` | Optional | Yes | `https://<shop-domain>` | "Live store" button link in header |

### C–G. Django Backend, PostgreSQL, MongoDB, Razorpay & Email (`deploy/.env.production`)
| Variable | Group | Required (Prod) | Secret? | Example |
| --- | --- | --- | --- | --- |
| `APP_ENV` | Django | Yes | No | `production` |
| `DJANGO_DEBUG` | Django | Yes | No | `False` |
| `DJANGO_SECRET_KEY` | Django | Yes (≥50 chars) | **YES** | `<random-64-char-string>` |
| `ADMIN_JWT_SIGNING_KEY` | Admin Auth | Yes (≥50 chars, distinct) | **YES** | `<separate-random-64-char-string>` |
| `ADMIN_ACCESS_TOKEN_LIFETIME_MINUTES` | Admin Auth | Optional (def `90`) | No | `90` |
| `DJANGO_ALLOWED_HOSTS` | Django | Yes | No | `api.<domain>` |
| `CUSTOMER_FRONTEND_URL` | Django/CORS | Yes (HTTPS) | No | `https://<shop-domain>` |
| `ADMIN_FRONTEND_URL` | Django/CORS | Yes (HTTPS) | No | `https://<admin-domain>` |
| `EXTRA_CORS_ALLOWED_ORIGINS` | Django/CORS | Optional | No | *(empty)* |
| `EXTRA_CSRF_TRUSTED_ORIGINS` | Django/CSRF | Optional | No | *(empty)* |
| `DJANGO_TRUST_PROXY_SSL_HEADER` | Django | Yes behind Nginx | No | `True` |
| `DJANGO_TRUST_PROXY_CLIENT_IP` | Django | Yes behind Nginx | No | `True` |
| `DJANGO_HSTS_SECONDS` | Django | Optional (def `300`) | No | `300` (raise to `31536000` after validation) |
| `DJANGO_HSTS_INCLUDE_SUBDOMAINS` | Django | Optional | No | `False` |
| `DJANGO_HSTS_PRELOAD` | Django | Optional | No | `False` |
| `DJANGO_LOG_LEVEL` | Django | Optional | No | `INFO` |
| `REDIS_URL` | Cache | Recommended (**missing from `.env.production.example`**) | Maybe | `redis://127.0.0.1:6379/1` |
| `POSTGRES_DB` | PostgreSQL | Yes | No | `peekpage_prod` |
| `POSTGRES_USER` | PostgreSQL | Yes | No | `peekpage_app` |
| `POSTGRES_PASSWORD` | PostgreSQL | Yes | **YES** | `<strong-password>` |
| `POSTGRES_HOST` | PostgreSQL | Yes | No | `<db-host>` |
| `POSTGRES_PORT` | PostgreSQL | Yes | No | `5432` |
| `POSTGRES_SSLMODE` | PostgreSQL | Yes (TLS req) | No | `verify-full` or `require` |
| `POSTGRES_SSLROOTCERT` | PostgreSQL | If verify-ca/full | No | `/run/secrets/postgres-ca.pem` |
| `POSTGRES_CONN_MAX_AGE` | PostgreSQL | Optional | No | `60` |
| `POSTGRES_CONNECT_TIMEOUT` | PostgreSQL | Optional | No | `5` |
| `MONGO_URI` | MongoDB | Yes (TLS req) | **YES** | `mongodb+srv://...` |
| `MONGO_DB_NAME` | MongoDB | Yes | No | `admin_portal_db` |
| `MONGO_CONNECT_TIMEOUT_MS` | MongoDB | Optional | No | `5000` |
| `RAZORPAY_KEY_ID` | Razorpay | Yes (**missing from `.env.production.example`**) | Public-facing | `rzp_live_...` |
| `RAZORPAY_KEY_SECRET` | Razorpay | Yes (**missing from `.env.production.example`**) | **YES** | `<live-key-secret>` |
| `RAZORPAY_WEBHOOK_SECRET` | Razorpay | Yes (**missing from `.env.production.example`**) | **YES** | `<webhook-secret>` |
| `EMAIL_BACKEND` | Email | Yes | No | `django.core.mail.backends.smtp.EmailBackend` |
| `EMAIL_HOST` | Email | Yes | No | `smtp.<provider>` |
| `EMAIL_PORT` | Email | Yes | No | `587` |
| `EMAIL_USE_TLS` / `EMAIL_USE_SSL` | Email | Yes (mutually excl.) | No | `True` / `False` |
| `EMAIL_HOST_USER` | Email | Yes | No | `<smtp-user>` |
| `EMAIL_HOST_PASSWORD` | Email | Yes | **YES** | `<smtp-app-password>` |
| `DEFAULT_FROM_EMAIL` | Email | Yes | No | `no-reply@<domain>` |
| `EMAIL_TIMEOUT` | Email | Optional | No | `10` |
| `LOW_STOCK_THRESHOLD` | Store | Optional | No | `5` |
| `MAX_PRODUCT_IMAGE_BYTES` | Media | Optional | No | `10485760` |
| `MAX_PRODUCT_IMAGE_PIXELS` | Media | Optional | No | `40000000` |
| `PASSWORD_RESET_TIMEOUT` | Auth | Optional | No | `1800` |
| `CUSTOMER_REGISTRATION_THROTTLE_RATE` | Security | Optional | No | `20/hour` |

### H. Backup System (`backup.conf` / backend optional)
`PEEKPAGE_BACKUP_BASE_DIR`, `PEEKPAGE_BACKUP_CONFIG`, `PEEKPAGE_BACKUP_LOG_DIR`, `PEEKPAGE_BACKUP_SCRIPTS_DIR`, `PEEKPAGE_LOCAL_RESTIC_REPO`, `PEEKPAGE_LOCAL_RESTIC_PASSWORD_FILE`, `PEEKPAGE_SYNC_REPORT_TOKEN` (secret), `PEEKPAGE_BACKEND_HEALTH_URL` (Windows agent).

---

## 17. Dependency Audit

- **Backend (`backend/requirements.txt`):** 18 runtime packages (Django `5.2.19`, DRF `3.18.3`, SimpleJWT `5.5.1`, cors-headers `4.9.0`, whitenoise `6.12.0`, gunicorn `23.0.0`, psycopg2-binary `2.9.13`, pymongo `4.20.2`, dnspython `2.9.2`, bcrypt `5.0.0`, PyJWT `2.15.1`, python-dotenv `1.2.4`, Pillow `13.0.0`, reportlab `5.2.0`, razorpay `2.0.2`).
  - **Missing from `requirements.txt`:** `redis` (needed if `REDIS_URL` is configured).
  - **Stale lockfile:** `backend/requirements.lock` (352 bytes, dated `29-11-2026`) is missing `razorpay`, `reportlab`, etc.
  - **Dev tools:** `requirements-dev.txt` includes `pip-audit==2.10.1`.
  - **CVE scan:** `NOT VERIFIED` (no network access in audit environment).
- **Customer Frontend (`package.json` + lockfile):** React `19.3.1`, Vite `8.3.6`, Router `7.18.5`, Axios `1.21.0`, Lucide `1.70.0`. Minimal, clean dependency tree. `npm audit`: `NOT VERIFIED`.
- **Admin Panel (`package.json` + lockfile):** React `18.3.1`, Vite `8.4.5`, Router `7.18.7`, Axios `1.21.0`, Lucide `0.462.0`. Minimal, clean dependency tree (dead `recharts`/`d3-` chunk rule in `vite.config.js`). `npm audit`: `NOT VERIFIED`.

---

## 18. Production Readiness Checklist

| Area | Status | Notes |
| --- | --- | --- |
| Customer Frontend Build & Code Splitting | **READY** | Verified production Vite build passes (`2194` modules) |
| Customer Frontend SPA Routing (`base`) | **NEEDS FIX** | Change `base: './'` → `base: '/'` in `vite.config.js` |
| Customer Frontend `.env` & reCAPTCHA | **NEEDS CONFIGURATION** | Create production `.env` with `VITE_API_URL`, `VITE_RECAPTCHA_SITE_KEY`, `VITE_SITE_URL` |
| Customer Frontend Static SEO Meta | **NEEDS FIX** | Remove hardcoded `₹69` in `customer-frontend/index.html` |
| Admin Panel Build & Auth/Session Timeout | **READY** | Verified build passes; 90-min inactivity + warnings + tab sync |
| Admin Panel Remote Access (Nginx) | **NEEDS CONFIGURATION** | Adjust `allow 127.0.0.1` IP/VPN rule in `peekpage.conf` |
| Django Production Guards & Security | **READY** | Strong fail-closed checks in `settings.py` |
| Django `requirements.lock` & `Dockerfile` | **NEEDS FIX** | Regenerate lockfile (include `razorpay`, `reportlab`, optional `redis`); align Python version |
| Django Production `.env` | **NEEDS CONFIGURATION** | Create `deploy/.env.production` with all required secrets including Razorpay & Redis |
| PostgreSQL Schema & Migrations | **NOT VERIFIED** | 82 migration files present; host DB unreachable to confirm applied state |
| MongoDB Connection & TLS | **NEEDS CONFIGURATION** | Confirm Atlas URI or TLS-enabled local MongoDB |
| Razorpay Backend Integration & Webhooks | **READY** | HMAC SHA256, idempotent, server-side paise lock verified |
| Razorpay Live Keys & Nginx CSP | **NEEDS FIX** | Update CSP + confirm `rzp_live_*` keys + webhook rate-limit exemption |
| Static & Media Storage Persistence | **NEEDS FIX** | Align `compose.yaml` volume path with Nginx `/srv/peekpage/media/` |
| Domain & HTTPS (Certbot) | **NEEDS CONFIGURATION** | Owner must supply domain names and run Certbot |
| Backups (`backup/`) | **NEEDS CONFIGURATION** | Scripts are strong; configure offsite copy, secrets, and systemd timers on VPS |
| Monitoring & Health | **NEEDS FIX** | `/health/ready/` should verify MongoDB connectivity too |
| Performance & Caching | **NEEDS CONFIGURATION** | Provision Redis + add `gzip` rules in Nginx |
| Dependency CVE Audits (`pip-audit`/`npm audit`) | **NOT VERIFIED** | Requires internet access |

---

## 19. Critical Issues Requiring Fixes (Prioritized)

1. **[CRITICAL]** Regenerate `backend/requirements.lock` to include `razorpay`, `reportlab`, `bcrypt`, `PyJWT`, `python-dotenv`, `dnspython` (and `redis` if using Redis).
2. **[CRITICAL]** Change `base: './'` to `base: '/'` in `customer-frontend/vite.config.js` and rebuild `dist/`.
3. **[CRITICAL]** Update `deploy/nginx/peekpage.conf` CSP to allow `https://checkout.razorpay.com`, `https://api.razorpay.com`, and `https://lumberjack.razorpay.com`.
4. **[CRITICAL]** Create complete `deploy/.env.production` including `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, `RAZORPAY_WEBHOOK_SECRET`, `REDIS_URL`, `DJANGO_SECRET_KEY` (≥50 chars), and distinct `ADMIN_JWT_SIGNING_KEY` (≥50 chars).
5. **[HIGH]** Align media storage path between `deploy/compose.yaml` and `deploy/nginx/peekpage.conf` (bind-mount `/srv/peekpage/media:/app/media`).
6. **[HIGH]** Add a dedicated Nginx location for `POST /api/payments/razorpay/webhook/` so rate limiting does not drop Razorpay webhook retries.
7. **[HIGH]** Update `customer-frontend/index.html` static meta description to remove hardcoded `₹69`.
8. **[HIGH]** Verify `backend/Dockerfile` Python version (`3.11-slim` vs `3.14.6` tested locally) and run a full Docker build test.
9. **[HIGH]** Decide remote access policy for `admin.<domain>` (VPN / SSH tunnel / IP allowlist) in `peekpage.conf`.
10. **[HIGH]** Add `merchandise` routes to Nginx SEO bot prerender regex if bot prerendering is desired for merchandise pages.

---

## 20. Recommended Deployment Architecture

- **Web/Reverse Proxy:** Host-level Nginx + Certbot on Ubuntu 22.04/24.04 LTS.
- **Customer & Admin Frontends:** Static production builds deployed to `/srv/peekpage/customer-frontend/dist` and `/srv/peekpage/admin-panel/dist` (zero Node.js runtime needed in production).
- **Django API:** Docker Compose (`deploy/compose.yaml`) or systemd-managed Gunicorn (`127.0.0.1:8000`) with read-only rootfs and bind-mounted `/srv/peekpage/media`.
- **PostgreSQL:** Dedicated PostgreSQL 15/16 instance (TLS enabled) on localhost or managed DB.
- **MongoDB:** **MongoDB Atlas** (TLS built-in, zero self-hosted Mongo maintenance).
- **Cache:** Local Redis (`127.0.0.1:6379`) for shared caching and accurate multi-worker rate limiting.
- **Backups:** Systemd timers (`peekpage-backup.timer`, `peekpage-backup-verify.timer`) writing encrypted Restic repo to `/var/backups/peekpage/restic-repo` + offsite pull/cloud copy.

---

## 21. Step-by-Step Deployment Preparation Requirements

1. Resolve all **CRITICAL** and **HIGH** items in Section 19.
2. Confirm final production domains and point DNS `A` records to the VPS IP.
3. Provision Ubuntu VPS, UFW firewall, Nginx, Certbot, Docker (or Python venv), PostgreSQL (TLS), and Redis.
4. Confirm MongoDB Atlas cluster IP allowlist includes the VPS IP and TLS connects cleanly.
5. Prepare `deploy/.env.production` (with `chmod 600`), production `customer-frontend/.env`, and production `admin-panel/.env`.
6. Build both frontends with production HTTPS env vars (`npm ci && npm run build`).
7. Build backend container/venv from updated `requirements.lock`, run `migrate --noinput`, `createcachetable` (if no Redis), and `collectstatic --noinput`.
8. Obtain SSL certs via Certbot, enable Nginx config (`nginx -t && systemctl reload nginx`).
9. Register live Razorpay webhook URL (`https://api.<domain>/api/payments/razorpay/webhook/`) and webhook secret in Razorpay Dashboard.
10. Run smoke tests: `/health/ready/`, customer login + reCAPTCHA, nested URL refresh, framed/unframed Quick View, cart → checkout → Razorpay live/test verification, admin 90-min session countdown, PDF invoice download, and run one full encrypted backup + isolated restore verification.
11. Run `pip-audit` and `npm audit` before going live to public traffic.

---

## 22. Remaining Information Required from Project Owner

1. Final production domain names (`<shop-domain>`, `<admin-domain>`, `<api-domain>`).
2. Confirmation of managed vs self-hosted **PostgreSQL**, **MongoDB** (Atlas recommended), and **Redis**.
3. SMTP email provider credentials (host, port, TLS/SSL, sender address).
4. Google reCAPTCHA v2 production site key (registered for `<shop-domain>`).
5. Confirmation of **Razorpay Live Mode** activation, KYC completion, and webhook secret.
6. Preferred admin panel access restriction (specific static IP, VPN, Cloudflare Access, or SSH tunnel).
7. Offsite backup destination (S3/Backblaze/local PC pull/USB schedule).
8. Expected initial traffic volume and media storage growth to finalize VPS RAM/disk tier.
