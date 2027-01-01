# PeekPage — Environment Variable Guide

**Security Rule:** Never commit real `.env` files or secrets to Git. Never place backend secrets (Razorpay secret, webhook secret, DB/Mongo passwords, SMTP password, signing keys) in `customer-frontend/.env` or `admin-panel/.env`.

## 1. Customer Frontend (`customer-frontend/.env` — build-time, public)

| Variable | Required | Example | Purpose |
| --- | --- | --- | --- |
| `VITE_API_URL` | Yes | `https://<API_DOMAIN>/api` | Django API base URL |
| `VITE_RECAPTCHA_SITE_KEY` | Yes (build fails without it) | `<RECAPTCHA_SITE_KEY>` | Google reCAPTCHA v2 site key |
| `VITE_SITE_URL` | Yes (sitemap) | `https://<SHOP_DOMAIN>` | Canonical HTTPS origin for sitemap generation |

## 2. Admin Panel (`admin-panel/.env` — build-time, public)

| Variable | Required | Example | Purpose |
| --- | --- | --- | --- |
| `VITE_API_URL` | Yes | `https://<API_DOMAIN>/api` | Django API base URL |
| `VITE_CUSTOMER_FRONTEND_URL` | Optional | `https://<SHOP_DOMAIN>` | Target URL for "Live store" button |

## 3. Backend (`deploy/.env.production` — runtime, `chmod 600`)

### Core & Auth
| Variable | Required | Secret | Notes |
| --- | --- | --- | --- |
| `APP_ENV` | Yes | No | Must be `production` |
| `DJANGO_DEBUG` | Yes | No | Must be `False` (startup fails otherwise) |
| `DJANGO_SECRET_KEY` | Yes | **YES** | Unique random string, ≥ 50 chars |
| `ADMIN_JWT_SIGNING_KEY` | Yes | **YES** | Separate unique string, ≥ 50 chars |
| `ADMIN_ACCESS_TOKEN_LIFETIME_MINUTES` | Optional | No | Default `90` (inactivity timeout) |
| `DJANGO_ALLOWED_HOSTS` | Yes | No | `<API_DOMAIN>` (no wildcards) |
| `CUSTOMER_FRONTEND_URL` | Yes | No | `https://<SHOP_DOMAIN>` (HTTPS, no path) |
| `ADMIN_FRONTEND_URL` | Yes | No | `https://<ADMIN_DOMAIN>` (HTTPS, no path) |
| `EXTRA_CORS_ALLOWED_ORIGINS` | Optional | No | Comma-separated additional HTTPS origins |
| `EXTRA_CSRF_TRUSTED_ORIGINS` | Optional | No | Comma-separated additional HTTPS origins |
| `DJANGO_TRUST_PROXY_SSL_HEADER` | Yes (Nginx) | No | `True` |
| `DJANGO_TRUST_PROXY_CLIENT_IP` | Yes (Nginx) | No | `True` |
| `DJANGO_HSTS_SECONDS` | Optional | No | `300` initially, raise to `31536000` once verified |
| `DJANGO_HSTS_INCLUDE_SUBDOMAINS` | Optional | No | `False` |
| `DJANGO_HSTS_PRELOAD` | Optional | No | `False` |
| `DJANGO_LOG_LEVEL` | Optional | No | `INFO` |
| `GUNICORN_WORKERS` / `GUNICORN_THREADS` / `GUNICORN_KEEP_ALIVE` / `GUNICORN_MAX_REQUESTS` | Optional | No | Defaults `4` / `4` / `5` / `1000` |

### PostgreSQL
`POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` (**secret**), `POSTGRES_HOST`, `POSTGRES_PORT` (`5432`), `POSTGRES_SSLMODE` (`verify-full` or `require` — TLS enforced in production), `POSTGRES_SSLROOTCERT` (`/run/secrets/postgres-ca.pem`), `POSTGRES_CONNECT_TIMEOUT` (`5`), `POSTGRES_CONN_MAX_AGE` (`60`).

### MongoDB (Admin Auth, Audit Logs, RBAC Roles ONLY)
`MONGO_URI` (**secret**, TLS forced automatically in production), `MONGO_DB_NAME` (`admin_portal_db`), `MONGO_CONNECT_TIMEOUT_MS` (`5000`).

### Redis Cache
`REDIS_URL` (optional; e.g., `redis://127.0.0.1:6379/1`; install `redis>=5.2,<6` first), `CACHE_DEFAULT_TIMEOUT` (`300`).

### Razorpay
`RAZORPAY_KEY_ID` (public-facing at checkout), `RAZORPAY_KEY_SECRET` (**secret**), `RAZORPAY_WEBHOOK_SECRET` (**secret**), `RAZORPAY_LIVE_MODE_REQUIRED` (`False` until ready; when `True`, rejects empty or `rzp_test_*` keys).

### Email (SMTP, TLS/SSL enforced in production)
`EMAIL_BACKEND` (`django.core.mail.backends.smtp.EmailBackend`), `EMAIL_HOST`, `EMAIL_PORT` (`587`), `EMAIL_USE_TLS` (`True`), `EMAIL_USE_SSL` (`False`), `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD` (**secret**), `EMAIL_TIMEOUT` (`10`), `DEFAULT_FROM_EMAIL`.

### Store Limits & Backups
`PASSWORD_RESET_TIMEOUT` (`1800`), `LOW_STOCK_THRESHOLD` (`5`), `MAX_PRODUCT_IMAGE_BYTES` (`10485760`), `MAX_PRODUCT_IMAGE_PIXELS` (`40000000`), `CUSTOMER_REGISTRATION_THROTTLE_RATE` (`20/hour`), `PEEKPAGE_BACKUP_BASE_DIR`, `PEEKPAGE_BACKUP_CONFIG`, `PEEKPAGE_BACKUP_LOG_DIR`, `PEEKPAGE_BACKUP_SCRIPTS_DIR`, `PEEKPAGE_LOCAL_RESTIC_REPO`, `PEEKPAGE_LOCAL_RESTIC_PASSWORD_FILE`, `PEEKPAGE_SYNC_REPORT_TOKEN` (**secret**).
