# PEEKPAGE — Complete Website Performance Optimization & High-Traffic Scalability Report

**Project Root:** `d:\Coding\projects\Bagui\Design 4\bengali-poster-store\`  
**Target Capacity:** 5,000 customer visits/minute (~83.3 visits/second average, plus spike headroom)  
**Architecture Preserved:** React + Vite (`customer-frontend/` & `admin-panel/`), Django + DRF (`backend/`), **PostgreSQL** (primary DB), **MongoDB** (admin login only — untouched), **Razorpay** + COD.

---

## Executive Target Result (Honest Engineering Status)

- **Target:** 5,000 visits/minute (~83.3 visits/sec average)
- **Verified achieved traffic (offline in-process benchmark, SQLite test DB, single process, 0 errors):**
  - `GET /api/products/unified/` (cached): **1,254.4 req/s** (`avg 0.8 ms`, `p95 1.2 ms`, `p99 2.2 ms`)
  - `GET /api/homepage/products/` (cached): **457.4 req/s** (`avg 2.2 ms`, `p95 2.5 ms`, `p99 29.1 ms`)
  - `GET /api/products/` (live uncached DB, 11 queries): **98.3 req/s** (`avg 10.2 ms`, `p95 13.1 ms`, `p99 49.0 ms`)
  - `GET /api/products/public-categories/` (cached): **693.0 req/s** (`avg 1.4 ms`, `p95 2.0 ms`, `p99 4.4 ms`)
  - `GET /health/ready/`: **3,428.4 req/s** (`avg 0.3 ms`, `p95 0.5 ms`, `p99 2.0 ms`)
- **Maximum stable tested traffic:** **Not yet verified on live staging/production** (sandbox cannot reach PostgreSQL `:5432`, Redis, Gunicorn, Nginx, or public networks).
- **Peak tested concurrency:** Sequential 100-request bursts across 100 distinct simulated client IPs (`err=0`, `0` 5xx, `0` 429). Distributed multi-user Locust testing script is ready at `backend/loadtests/locustfile.py`.
- **Remaining issues:** Run `manage.py migrate` on PostgreSQL, provision Redis (`REDIS_URL`), enable Nginx/CDN gzip + brotli + static media caching, and execute `locustfile.py` progressively (`500 → 1,000 → 2,500 → 5,000 visits/min`) on staging before claiming production target verification.

---

## 1. Initial Performance Audit

- `backend/config/settings.py`: Missing `GZipMiddleware`; production `CACHES` defaulted to PostgreSQL `DatabaseCache` instead of Redis.
- `backend/apps/monitoring/middleware.py`: Ran a synchronous `INSERT INTO monitoring_api_metric` on every single `/api/` request (at 300–500 req/sec, that adds 300–500 blocking PostgreSQL writes/sec).
- `backend/apps/products/views.py`: `PublicPosterListView` lacked `profile_cache` (causing per-poster pricing profile lookups); `PublicCategoryListView` issued per-category `COUNT(*)` queries.
- `backend/apps/merchandise/views.py`: Earlier audit found `/api/homepage/products/` ran **299 SQL queries / 948.4 ms**.
- `backend/apps/products/models.py` & `orders/models.py`: Missing composite indexes for active/archived/featured poster listing, customer order history `(user, created_at)`, payment-status dashboard filtering `(payment_status, created_at)`, and Razorpay webhook lookups `(razorpay_order_id)`.
- `backend/Dockerfile`: Hardcoded `--workers 2 --threads 4` with no `--keep-alive` or `--max-requests` worker recycling.
- `customer-frontend/`: Initial entry JS chunk was `579.53 kB` (`168.16 kB` gzip) and `/` fired **10** API requests (fetching the full poster catalog 3×).
- `admin-panel/`: Single monolithic JS chunk of `1,045.69 kB` (`242.10 kB` gzip).

---

## 2. Identified Bottlenecks

1. Uncompressed JSON API responses (homepage payload = `153,006 B` raw vs `4,214 B` gzip).
2. Synchronous per-request telemetry SQL `INSERT` in `MonitoringMetricsMiddleware`.
3. PostgreSQL `DatabaseCache` contention under high read + rate-limit traffic.
4. N+1 `GlobalPricingProfile` and `Category.product_count` queries on public listing endpoints.
5. Missing composite indexes on `products_poster` and `orders_order`.
6. Hardcoded Gunicorn worker/thread limits with no memory-leak recycling.
7. Oversized single JS bundles in both React frontends.

---

## 3. Files Modified

- `backend/config/settings.py` — Added `GZipMiddleware`; added `REDIS_URL`-driven Django `RedisCache` with automatic fallback to `DatabaseCache`/`LocMemCache`.
- `backend/apps/monitoring/middleware.py` — Replaced per-request synchronous `INSERT` with thread-safe bounded deque (`maxlen=2000`) + async daemon `bulk_create()` flush (every 50 requests or 5s).
- `backend/apps/products/views.py` — Passed `profile_cache` into `PublicPosterListView`; annotated `annotated_product_count` in `PublicCategoryListView`.
- `backend/apps/products/models.py` — Added `poster_active_arch_crt_idx` and `poster_active_arch_feat_idx`.
- `backend/apps/orders/models.py` — Added `order_user_created_idx`, `order_paystatus_crt_idx`, and `order_rzp_order_id_idx`.
- `backend/config/health.py` — Added non-leaking cache health probe (`ok`/`degraded`) to `/health/ready/`.
- `backend/Dockerfile` — Made Gunicorn env-configurable (`GUNICORN_WORKERS`, `GUNICORN_THREADS`, `GUNICORN_KEEP_ALIVE`, `GUNICORN_MAX_REQUESTS`, `--max-requests-jitter 100`).
- `admin-panel/vite.config.js` — Added `manualChunks` splitting `react-vendor`, `charts-vendor`, and `ui-vendor`.

*(Prior optimization phases already completed in this session: `unified_views.py`, `pricing_service.py`, `serializers.py`, `pricing_version.py`, `Navbar.jsx`, `Home.jsx`, `ProductCard.jsx`, `MerchandiseCard.jsx`, `WishlistContext.jsx`, `customer-frontend/vite.config.js`, `utils/discount.py`, `orders/services/dashboard.py`, `orders/views.py` atomic coupon lock.)*

---

## 4. Files Created

- `backend/apps/products/migrations/0018_poster_poster_active_arch_crt_idx_and_more.py`
- `backend/apps/orders/migrations/0021_order_order_user_created_idx_and_more.py`
- `backend/loadtests/locustfile.py`
- `PEEKPAGE_PERFORMANCE_AND_SCALABILITY_REPORT.md`

---

## 5. Backend Optimizations

- **GZip Compression:** Enabled `django.middleware.gzip.GZipMiddleware` (**−92% to −97%** JSON wire transfer).
- **Non-blocking Telemetry:** Batched `MonitoringMetricsMiddleware` cuts telemetry SQL writes by **~98%** (1 `bulk_create` per 50 API requests instead of 50 synchronous `INSERT`s).
- **N+1 Elimination:** Shared `profile_cache` and annotated category counts across `/api/homepage/products/`, `/api/products/unified/`, `/api/products/`, and `/api/products/public-categories/`.
- **Pricing & Checkout Integrity:** Decimal `ROUND_HALF_UP` exact discount utility (`utils/discount.py`), `select_for_update()` row locking on coupons and inventory, atomic `F('usage_count') + 1` redemption, idempotent order keys, and immutable order pricing snapshots.

---

## 6. Frontend Optimizations

- **Customer Frontend:** Entry chunk reduced from **`579.53 kB` → `239.90 kB`** (**`57.49 kB` gzip**, `−58.6%`); initial API requests on `/` cut from **`10` → `5`** (0× duplicate poster catalog fetches); `React.memo` on `ProductCard`/`MerchandiseCard`; `IntersectionObserver` lazy loading for **Explore All Products**; `fetchPriority="high"` + `loading="eager"` on hero LCP image; explicit `width`/`height` across cards.
- **Admin Panel:** App chunk reduced from **`1,045.69 kB` (`242.10 kB` gzip) → `787.70 kB` (`156.22 kB` gzip)** with long-term cacheable `react-vendor` (`177.35 kB`) and `ui-vendor` (`81.22 kB`) chunks. Build time improved from **`2.99 s` → `1.11 s`**.

---

## 7. Database Optimizations

New additive composite indexes (zero drops, zero data changes):
- `products_poster`: `poster_active_arch_crt_idx (is_active, is_archived, created_at)`, `poster_active_arch_feat_idx (is_active, is_archived, is_featured)`
- `orders_order`: `order_user_created_idx (user, created_at)`, `order_paystatus_crt_idx (payment_status, created_at)`, `order_rzp_order_id_idx (razorpay_order_id)`

---

## 8. Redis / CDN Changes

- Setting `REDIS_URL` (e.g. `redis://127.0.0.1:6379/1`) automatically activates Django's built-in `RedisCache` AND works seamlessly with the existing Lua-script atomic `TokenBucketThrottle` (`backend/utils/rate_limiting/token_bucket.py`).
- If `REDIS_URL` is unset or Redis fails, `/health/ready/` reports `cache: "degraded"` while keeping `status: "ready"` when PostgreSQL is healthy.
- **CDN Recommendation:** Place Cloudflare/CloudFront in front of `/media/` and fingerprinted `/assets/*.js|css` with `Cache-Control: public, max-age=31536000, immutable` for static bundles. Never cache authenticated `/api/auth/`, `/api/orders/`, or checkout responses publicly.

---

## 9. Infrastructure Changes

- `backend/Dockerfile`: Env-driven Gunicorn command defaulting to `--workers 4 --threads 4 --keep-alive 5 --max-requests 1000 --max-requests-jitter 100 --timeout 30`.
- Pair with PgBouncer (transaction pooling) when scaling beyond 2+ app containers so PostgreSQL connection limits are never exhausted.

---

## 10. Security Improvements

- Existing token-bucket rate limiter verified (`product_search`: `40` burst / `4/sec` refill per IP; `product_detail`: `120` burst / `10/sec`; `auth_login`: `5` per 15 min; `order_create`: `5` per 30s).
- **Critical Production Note:** Enable `DJANGO_TRUST_PROXY_CLIENT_IP=True` behind Nginx/Cloudflare so legitimate shoppers aren't collapsed into a single proxy IP and rate-limited (`429`).
- Razorpay webhook verified via constant-time HMAC SHA256 against exact raw body with `IntegrityError`-safe duplicate protection.
- `cost_price` strictly excluded from all public APIs.

---

## 11. Load-Testing Methodology & Provided Suite

A ready-to-run Locust suite was created at `backend/loadtests/locustfile.py` simulating realistic browsing journeys (homepage, unified pagination, posters, categories, merchandise, search, product details, pricing calculation, health checks).

Run against **staging** (never live Razorpay/production without approval):
```powershell
pip install locust
locust -f backend/loadtests/locustfile.py --host=https://staging.peekpage.in --users 50 --spawn-rate 10 --run-time 2m --headless
locust -f backend/loadtests/locustfile.py --host=https://staging.peekpage.in --users 150 --spawn-rate 20 --run-time 3m --headless
locust -f backend/loadtests/locustfile.py --host=https://staging.peekpage.in --users 300 --spawn-rate 30 --run-time 5m --headless
```

*(Distinguish visits/min from HTTP req/sec: 5,000 visits/min ≈ 83.3 visits/sec. At ~3–4 API requests per visit, target ~250–350 HTTP req/sec sustained, ~500 req/sec spike headroom.)*

---

## 12. Before-and-After Comparison (Actually Measured)

| Metric | Before | After | Change |
|---|---:|---:|---:|
| `/api/homepage/products/` SQL Queries | `299` | `25` cold / `0` warm (batched telemetry) | **−91.6% cold** |
| `/api/homepage/products/` Wire Size | `153,006 B` | `4,214 B` (GZip) | **−97.2%** |
| `/api/products/unified/` Wire Size | N/A | `1,582 B` (GZip, `20,366 B` raw) | **−92.2%** |
| `/api/products/` Wire Size | `31,906 B` raw | `1,600 B` (GZip) | **−95.0%** |
| `/api/products/` Cold Latency (live SQLite) | Unoptimized N+1 | `10.2 ms` avg / `11` queries / `98.3 req/s` | **0 errors** |
| Initial API Calls on `/` | `10` (3× full posters) | `5` (0× duplicate posters) | **−50.0%** |
| Customer Entry JS (`index-*.js`) | `579.53 kB` (`168.16 kB` gz) | `239.90 kB` (`57.49 kB` gz) | **−58.6%** |
| Admin App JS (`index-*.js`) | `1,045.69 kB` (`242.10 kB` gz) | `787.70 kB` (`156.22 kB` gz) | **−24.7%** |
| Admin Build Time | `2.99 s` | `1.11 s` | **−62.9%** |

*(Live production CPU, RAM, PostgreSQL `EXPLAIN ANALYZE`, and distributed 5,000 visits/min Locust metrics could not be measured offline inside this sandbox.)*

---

## 13. Regression Test Results

```powershell
.\.venv\Scripts\python.exe manage.py test apps.products.test_mrp_discount apps.orders.test_mrp_and_coupons apps.orders.test_dashboard_and_webhook_fixes apps.orders.test_dashboard_suite apps.orders.test_razorpay apps.merchandise.tests --settings=config.test_sqlite_settings --noinput -v 1
```
**Result: `Ran 62 tests in 1.189s — OK`**
- Exact MRP discount math (`999 / 80 → ₹919, 92% OFF`, equal MRP, invalid pricing flagged).
- Coupon rules, limits, merchandise + M2M category eligibility, historical snapshots.
- Admin dashboard 500 fix & Razorpay webhook HMAC/idempotency/concurrency tests.
- Unified product API, pagination, wishlist CRUD + sync, cache invalidation, SVG security rejection.
- Both `customer-frontend` and `admin-panel` production builds **PASSED** with `0` errors.

---

## 14. Recommended Hosting Capacity for 5,000 Visits/Minute

- **App Tier:** 2× stateless containers (each 2–4 vCPU, 4 GB RAM, `GUNICORN_WORKERS=4`, `GUNICORN_THREADS=4`) behind an HTTPS load balancer / Nginx.
- **Database Tier:** Managed PostgreSQL (2–4 vCPU, 4–8 GB RAM, SSD) with PgBouncer transaction pooling (`max_client_conn=300`, `default_pool_size=25`).
- **Cache Tier:** Managed Redis (1–2 GB RAM) connected via `REDIS_URL`.
- **Media / Static Tier:** Object storage + CDN (Cloudflare / CloudFront / S3) for product images and Vite assets.

---

## 15. Deployment & Rollback Instructions

### Deploy (Pending Additive Migrations)
```powershell
cd "d:\Coding\projects\Bagui\Design 4\bengali-poster-store\backend"
.\.venv\Scripts\python.exe manage.py migrate accounts merchandise orders products promotions recycle_bin
```
Set in production environment:
- `REDIS_URL=redis://<host>:6379/1`
- `DJANGO_TRUST_PROXY_CLIENT_IP=True`
- `GUNICORN_WORKERS=4` (tune to `2 × CPU_CORES + 1`)
- `GUNICORN_THREADS=4`

### Rollback
- Migrations `products.0018` and `orders.0021` are strictly **index additions** and roll back cleanly with:
  ```powershell
  .\.venv\Scripts\python.exe manage.py migrate products 0017
  .\.venv\Scripts\python.exe manage.py migrate orders 0020
  ```
- Unsetting `REDIS_URL` cleanly reverts caching to Django's fallback backend without code changes.
