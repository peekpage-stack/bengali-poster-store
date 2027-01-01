# PeekPage — Production Test Report

**Date:** 2027-01-01  
**Environment:** Windows PowerShell sandbox (offline; no Docker daemon, no Nginx binary, no external network, `localhost:5432` PostgreSQL unreachable).

## 1. Passed Automated Verifications

| Test / Check | Result | Details |
| --- | --- | --- |
| `customer-frontend` production build (`vite.cmd build` with offline reCAPTCHA key) | **PASSED** | `2194` modules in `1.13s`; `dist/index.html` emits `/assets/...` (zero `./assets/`, zero hardcoded `₹69`). |
| `admin-panel` production build (`npm.cmd run build`) | **PASSED** | `1702` modules in `2.40s` (`index` `806.98 kB`, `react-vendor` `177.35 kB`, `ui-vendor` `81.22 kB`). |
| Backend runtime imports + ReportLab PDF + Razorpay SDK smoke test | **PASSED** | Verified `django`, `rest_framework`, `whitenoise`, `psycopg2`, `pymongo`, `dns`, `bcrypt`, `jwt`, `dotenv`, `PIL`, `reportlab` (PDF `1362` bytes), `razorpay.Client`. |
| `apps.admin_auth.test_session_timeout` | **7/7 PASSED** | 90-min default, polling doesn't extend, activity extends, expired rejected/unextendable, expired JWT rejected, mismatched `sid` rejected, logout clears metadata. |
| `apps.products.test_quickview_images` | **2/2 PASSED** | Absolute unframed/framed URLs; missing framed image returns `""` instead of unframed image. |
| `apps.site_content.test_centralized_shipping` | **5/5 PASSED** | ₹69→₹79→₹49 updates + audit log + placeholders + `llms.txt`, free-shipping/active toggles, historical order snapshot protection, manipulation defense, HTML escaping. |
| `apps.accounts.tests.test_admin_address_deletion` | **5/5 PASSED** | Completed-order address delete preserves snapshots, default promotion, ongoing-order `409` guard, cross-customer `404`, serializer eligibility. |
| `apps.orders.test_mrp_and_coupons` | **7/7 PASSED** | Exact MRP/selling price, coupon scope/limits/usage, historical MRP snapshot. |
| `apps.orders.test_razorpay` | **16/16 PASSED** | Server-locked paise order, signature verification, idempotent webhooks, amount/currency checks, refunds. |
| **Total Django suite above** | **42/42 PASSED** | Completed in `4.393s` (`--settings=config.test_sqlite_settings`). |
| Production Django settings check (`APP_ENV=production`) | **PASSED** | Clean startup with valid prod env; `RAZORPAY_LIVE_MODE_REQUIRED=True` properly rejects `rzp_test_123`. |
| Health endpoints (`config/health.py`) | **PASSED** | `/health/live/` `200`; `/health/ready/` `200` when PG+Mongo up and `503` (`mongodb: down`) when Mongo unreachable. |

## 2. Marked `NOT VERIFIED` (Requires Real VPS / Services / Network)

| Check | Status | Reason |
| --- | --- | --- |
| Docker image build (`docker compose build api`) | **NOT VERIFIED** | Docker daemon not running in this environment. |
| Nginx syntax & routing (`nginx -t`) | **NOT VERIFIED** | `nginx` binary not installed locally. |
| Nested URL refresh in live browser (`/product/42`, `/collections/heritage`, `/merchandise/slug`, `/reset-password/...`) | **NOT VERIFIED** | Requires running Nginx serving `dist/`. Static `dist/index.html` now verified to emit root-relative `/assets/...`. |
| Live PostgreSQL connection & `manage.py migrate` | **NOT VERIFIED** | Host PostgreSQL (`localhost:5432`) unreachable. |
| Live MongoDB Atlas TLS connection | **NOT VERIFIED** | Outbound network disabled in sandbox. |
| Live Redis connection | **NOT VERIFIED** | No Redis server running; `redis` client package not installed locally. |
| Live Razorpay Checkout popup, live mode keys, webhook delivery | **NOT VERIFIED** | Requires public HTTPS domain + live/test credentials. |
| `pip-audit` & `npm audit` CVE scans | **NOT VERIFIED** | Require outbound internet access. |
| Full VPS backup & isolated restore drill | **NOT VERIFIED** | Requires Ubuntu Linux host with `restic`, `pg_dump`, `mongodump`. |
| End-to-end interactive UI tests (customer & admin flows) | **NOT VERIFIED** | Require running backend + frontends + databases. |

## 3. Known Pre-Existing Unrelated Test Issues

- 5 tests in `apps.admin_auth.tests.MongoAdminAuthenticationTests` fail with `400` because they predate the login CAPTCHA requirement.
- Fixture issues exist in `test_store_settings`, `test_policies_and_contact`, and `test_order_id_consent_pdf_invoice` (missing `PosterSizePricing` / `invalid_pricing_profile` / hasher prefix assertion). None were introduced by this production-readiness update.
