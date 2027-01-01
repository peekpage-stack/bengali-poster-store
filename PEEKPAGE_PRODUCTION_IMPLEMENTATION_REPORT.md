# PeekPage — Production Implementation Report

**Date:** 2027-01-01  
**Workspace:** `d:\Coding\projects\Bagui\Design 4\bengali-poster-store\`  
**Reference Audit:** `PEEKPAGE_VPS_DEPLOYMENT_READINESS_AUDIT.md`

## 1. Summary

All actionable code, build, dependency lockfile, Docker, Nginx, health-check, environment-template, and deployment-automation fixes from the VPS audit have been implemented without modifying databases, deleting media, changing themes, or exposing secrets. No deployment to a public VPS was initiated.

## 2. Modified Files

| File | Change |
| --- | --- |
| `customer-frontend/vite.config.js` | Changed `base: './'` → `base: '/'` so nested SPA routes (`/product/42`, `/collections/heritage`, `/merchandise/slug`, `/reset-password/...`) load `/assets/*` cleanly on direct refresh under Nginx. |
| `customer-frontend/index.html` | Replaced hardcoded `"flat ₹69 shipping across India"` in static `<meta name="description">` with `"with transparent India-wide shipping."` |
| `customer-frontend/.env.example` | Clean placeholder template for `VITE_API_URL`, `VITE_RECAPTCHA_SITE_KEY`, `VITE_SITE_URL` (no invented domains/keys). |
| `admin-panel/vite.config.js` | Removed dead `manualChunks` rule referencing uninstalled `recharts`/`d3-`. |
| `admin-panel/.env.example` | Clean placeholder template for `VITE_API_URL` and `VITE_CUSTOMER_FRONTEND_URL`. |
| `backend/requirements.txt` | Documented explicit transitive deps (`requests`, `certifi`, `idna`, `urllib3`) and optional commented `redis>=5.2,<6`. |
| `backend/requirements.lock` | Rebuilt lockfile to include `razorpay==2.0.2`, `reportlab==5.2.0`, `requests==2.34.2`, `certifi==2026.11.20`, `charset-normalizer==3.5.3`, `idna==3.20`, `urllib3==2.8.0` alongside all existing pinned runtime packages. |
| `backend/Dockerfile` | Upgraded `python:3.11-slim` → `python:3.12-slim` (satisfies `Pillow>=3.11`, `PyMongo>=3.11`, `Django>=3.10`, `ReportLab>=3.10`), added `ca-certificates` + `libpq5`, kept non-root `USER 10001:10001` and `collectstatic`. |
| `backend/config/settings.py` | Removed hardcoded dev IP `100.76.116.53` / `.ngrok-free.dev` from production defaults; stripped Razorpay env values; added opt-in `RAZORPAY_LIVE_MODE_REQUIRED` guard rejecting empty or `rzp_test_*` keys when enabled in production (default `False` — never auto-switches mode). |
| `backend/config/health.py` | Added `mongo_is_ready()` ping check to `/health/ready/`; returns HTTP `503` when PostgreSQL or MongoDB is unreachable without leaking secrets or URIs. Cache remains gracefully degradable. |
| `deploy/nginx/peekpage.conf` | Added `TLSv1.2 TLSv1.3`, `gzip` compression, Razorpay CSP origins (`checkout.razorpay.com`, `api.razorpay.com`, `lumberjack.razorpay.com`, `cdn.razorpay.com`), dedicated `webhook_per_ip` block for `POST /api/payments/razorpay/webhook/`, `merchandise` SEO bot prerender paths, dotfile/dump/script deny rules, `/assets/` immutable caching, and documented IP/VPN/Cloudflare options for `<ADMIN_DOMAIN>`. |
| `deploy/compose.yaml` | Fixed media path mismatch (`peekpage_media:/app/media` → `/srv/peekpage/media:/app/media`), added resource limits (`mem_limit: 2g`, `cpus: "2.0"`), and added optional `with-redis` service bound strictly to `127.0.0.1:6379`. |
| `deploy/.env.production.example` | Added `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, `RAZORPAY_WEBHOOK_SECRET`, `RAZORPAY_LIVE_MODE_REQUIRED`, `REDIS_URL`, `CACHE_DEFAULT_TIMEOUT`, `ADMIN_ACCESS_TOKEN_LIFETIME_MINUTES`, `GUNICORN_*`, `DJANGO_LOG_LEVEL`, and `PEEKPAGE_BACKUP_*` placeholders. |

## 3. Created Files

- `deploy/deploy.sh` — safe, non-destructive step-by-step deployment script.
- `deploy/healthcheck.sh` — live/ready + frontend dist verification helper.
- `PEEKPAGE_PRODUCTION_IMPLEMENTATION_REPORT.md`
- `PEEKPAGE_VPS_DEPLOYMENT_GUIDE.md`
- `PEEKPAGE_ENVIRONMENT_VARIABLE_GUIDE.md`
- `PEEKPAGE_SECURITY_HARDENING_REPORT.md`
- `PEEKPAGE_BACKUP_AND_RECOVERY_GUIDE.md`
- `PEEKPAGE_PRODUCTION_TEST_REPORT.md`

## 4. Database Migration Changes

- **No new migrations created and no destructive changes performed.** All 82 existing migration files remain intact (including `accounts.0011`, `orders.0022`, `products.0018`, `promotions.0003`, `site_content.0005`).
- Historical order snapshots (`shipping_charge`, `shipping_rule`, `OrderShippingAddressSnapshot`, `total_mrp`, `product_discount_amount`, `discount_amount`) remain permanently preserved.

## 5. Build & Verification Highlights

- `customer-frontend` build: **PASSED** (`2194` modules, `1.13s`), `dist/index.html` emits `/assets/...` (zero `./assets/`, zero `₹69`).
- `admin-panel` build: **PASSED** (`1702` modules, `2.40s`).
- Python runtime imports + ReportLab PDF generation (`1362` bytes) + Razorpay SDK client smoke check: **PASSED**.
- Django targeted suite (42 tests across admin session timeout, Quick View framed images, centralized shipping, admin address deletion, MRP/coupons, Razorpay): **42/42 PASSED** (`4.393s`).
- Production settings check (`APP_ENV=production`) + `RAZORPAY_LIVE_MODE_REQUIRED=True` test-key rejection: **PASSED**.
- Health liveness & readiness checks (including MongoDB down → `503`): **PASSED**.

## 6. Unresolved / Environment-Blocked Items (`NOT VERIFIED`)

- **Docker image build (`docker compose build api`):** Docker daemon was not running in this environment.
- **Nginx syntax test (`nginx -t`):** `nginx` binary is not installed on Windows host.
- **Live PostgreSQL / MongoDB Atlas / Redis connectivity & `migrate`:** External services and `localhost:5432` are unreachable in this sandbox.
- **`pip-audit` & `npm audit` live CVE queries:** Require internet access.
- **Final production domains, SSL certs, SMTP credentials, reCAPTCHA production key, Razorpay Live Mode keys:** Must be supplied by the project owner.
