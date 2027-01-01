# PeekPage — Security Hardening Report

**Date:** 2027-01-01

## 1. Controls Implemented & Verified

- **Fail-closed production settings (`backend/config/settings.py`):**
  - Requires `DJANGO_DEBUG=False`, unique `DJANGO_SECRET_KEY` (≥50 chars), separate `ADMIN_JWT_SIGNING_KEY` (≥50 chars), explicit non-wildcard `DJANGO_ALLOWED_HOSTS`, HTTPS frontend origins, TLS PostgreSQL, TLS MongoDB, and TLS/SSL SMTP.
  - Removed hardcoded dev IP `100.76.116.53` and `.ngrok-free.dev` from production fallback defaults.
  - Added opt-in `RAZORPAY_LIVE_MODE_REQUIRED` safeguard rejecting empty or `rzp_test_*` keys in production.
- **Admin authentication & session security (`backend/apps/admin_auth/`):**
  - MongoDB-isolated credentials (`bcrypt`), HttpOnly HS256 JWT cookie, CSRF enforced on mutations, `token_version` revocation, RBAC checks, and server-enforced 90-minute inactivity expiry (`sid` match, background polling cannot extend session).
  - Expired-session `403` handling fixed across admin panel.
- **Razorpay payment & webhook security:**
  - Server-side DB total locking in paise (frontend amounts never trusted).
  - `@csrf_exempt` strictly on `POST /api/payments/razorpay/webhook/` only.
  - HMAC SHA256 constant-time signature comparison, amount/currency verification, and idempotent `RazorpayWebhookEvent` processing.
  - Dedicated Nginx webhook location (`webhook_per_ip`) prevents accidental throttling of retries.
- **Nginx & Container Hardening (`deploy/`):**
  - TLS 1.2/1.3 only, HTTP→HTTPS 301 redirect, strict CSP allowing only self + Google reCAPTCHA + Razorpay Checkout (`checkout.razorpay.com`, `api.razorpay.com`, `lumberjack.razorpay.com`, `cdn.razorpay.com`).
  - Blocks dotfiles (`.env`, `.git`, `.ht*`), DB dumps/backups/keys (`.sql`, `.bak`, `.dump`, `.log`, `.key`, `.pem`, `.pass`), and executable uploads under `/media/`.
  - `admin.<domain>` restricted to localhost by default (supports static IP, VPN, or Cloudflare Access).
  - Docker container runs non-root (`USER 10001:10001`), `read_only: true`, `tmpfs: [/tmp]`, `cap_drop: [ALL]`, `no-new-privileges:true`, `pids_limit: 256`, internal localhost port bindings only.
  - Redis binds strictly to `127.0.0.1:6379` with `--protected-mode yes`.
- **Health endpoint privacy (`backend/config/health.py`):**
  - Returns only generic statuses (`ok`/`down`/`degraded`); never leaks URIs, credentials, or tracebacks.
- **Historical order & XSS protections:**
  - Shipping placeholders escape HTML server-side (`html.escape`) when substituted into content blocks.
  - Orders snapshot prices, MRP, discounts, shipping charge/rule, and full shipping address independently of live catalogs or customer address deletions.

## 2. Dependency Vulnerability Audits (`pip-audit` / `npm audit`)

- **`pip-audit`:** **`NOT VERIFIED`** — requires outbound network access to PyPI/OSV advisory databases (unavailable in this sandbox). Run on the VPS/CI before go-live:
  ```bash
  backend/.venv/bin/pip-audit -r backend/requirements.lock
  ```
- **`npm audit` (customer-frontend & admin-panel):** **`NOT VERIFIED`** — requires outbound network access to the npm registry. Run before go-live:
  ```bash
  (cd customer-frontend && npm audit --omit=dev)
  (cd admin-panel && npm audit --omit=dev)
  ```
- Do not run `npm audit fix --force` blindly; review major version compatibility first.

## 3. Recommended Post-Launch Hardening

- Raise `DJANGO_HSTS_SECONDS` from `300` to `31536000` after confirming HTTPS works cleanly across all three hostnames.
- Raise password `min_length` validator from `6` to `8+` or `10+` in a planned release.
- Configure Cloudflare Access or WireGuard VPN for `<ADMIN_DOMAIN>`.
- Rotate `DJANGO_SECRET_KEY`, `ADMIN_JWT_SIGNING_KEY`, DB/Mongo passwords, and Razorpay secrets on a regular schedule.
