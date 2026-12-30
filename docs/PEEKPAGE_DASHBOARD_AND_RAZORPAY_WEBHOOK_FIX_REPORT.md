# PEEKPAGE — Admin Dashboard 500 Error & Razorpay Webhook Fix Report

**Project Root:** `d:\Coding\projects\Bagui\Design 4\bengali-poster-store\`  
**Architecture Preserved:** React + Vite (`customer-frontend/` & `admin-panel/`), Django + DRF (`backend/`), **PostgreSQL** (primary DB), **MongoDB** (admin login only — untouched), **Razorpay** (prepaid payments + webhooks).

---

## 1. Exact Root Cause of the Dashboard 500 Error

`GET /api/orders/admin/dashboard-stats/?start_date=2026-12-02&end_date=2026-12-31` crashed with **HTTP 500 Internal Server Error** whenever the selected date range contained **any non-cancelled order with a merchandise item** (`OrderItem.poster_id IS NULL`).

After the Merchandise Marketplace migration (`orders.0019_orderitem_merchandise_product_and_more`) made `OrderItem.poster` nullable, `qualifying_items.values('poster__category')` returned `None` as a dictionary key inside `category_sales`, crashing Python's `sorted(...)` call.

Three secondary logic issues were also found and fixed in the same service:
1. `best_selling_products` queried `qualifying_items` without excluding `poster__isnull=True`, grouping merchandise items under `poster_id=None`.
2. `payment_summary` and `revenue_trends` counted `status__in=['SUCCESS', 'PARTIALLY_REFUNDED', 'REFUNDED']`, omitting **`CAPTURED`** (set by Razorpay webhooks) and **`COLLECTED`** (set for collected COD orders).
3. `paid_orders_revenue` counted only `payment_status='PAID'`, omitting **`CAPTURED`** and **`COLLECTED`**.

---

## 2. Actual Django Traceback Analysis

Reproduced directly against `build_dashboard_analytics(start_date=date(2026,12,2), end_date=date(2026,12,31), request=None)` with a mixed poster + merchandise order:

```text
Traceback (most recent call last):
  File "D:\Coding\projects\Bagui\Design 4\bengali-poster-store\backend\apps\orders\services\dashboard.py", line 491, in build_dashboard_analytics
    all_categories = sorted(set(category_labels) | set(category_stats) | set(category_sales))
TypeError: '<' not supported between instances of 'NoneType' and 'str'
```

*(Note: when no orders existed in the date range, the endpoint returned HTTP 200; as soon as a merchandise `OrderItem` existed, `None` entered `set(category_sales)` and triggered `TypeError`.)*

---

## 3. Backend Files Modified

- `backend/apps/orders/services/dashboard.py` — Fixed `NoneType` category sorting crash; separated `poster_items` (`poster__isnull=False`) from `merch_items` (`product_type='MERCHANDISE'`); fixed `CAPTURED`/`COLLECTED` revenue counting; added `today_orders`, `monthly_orders`, `prepaid_orders`, `cod_orders`, poster/merchandise sales totals, and `razorpay_stats`; made `recent_orders` null-safe for `customer_name` and `created_at`.
- `backend/apps/orders/razorpay_views.py` — Hardened `razorpay_webhook` with explicit missing-signature `400` check, UTF-8 decoding guard, non-dict JSON guard, constant-time HMAC SHA256 verification fallback when API keys are omitted (only `RAZORPAY_WEBHOOK_SECRET` is required for signature verification), and `IntegrityError` handling for concurrent duplicate event deliveries.
- `backend/apps/orders/test_dashboard_suite.py` — Added `MerchandiseProduct` and aggregate mock dicts for the isolated `SimpleTestCase` unit test.

### New Test File Created
- `backend/apps/orders/test_dashboard_and_webhook_fixes.py` — 14 regression and security tests covering both fixes.

---

## 4. Frontend Files Modified

**None required.** Inspection confirmed:
- `admin-panel/src/services/adminService.js` already calls `GET /orders/admin/dashboard-stats/` with `start_date`, `end_date`, and `AbortSignal`.
- `admin-panel/src/pages/Dashboard.jsx` already handles loading states, displays meaningful error alerts on API failures, provides a manual **Retry** button without infinite retry loops, and safely renders zero values only from valid backend payloads.
- `customer-frontend/` has **zero payment polling** (`OrderConfirmation.jsx` performs a single fetch with manual Retry; `CartContext.jsx` only refreshes catalog pricing every 60s when the Razorpay modal is closed).

---

## 5. Database Models Inspected

- `apps.orders.models.Order` (`STATUS_CHOICES`, `PAYMENT_STATUS_CHOICES`, `payment_method`, `razorpay_order_id`, `razorpay_payment_id`, `created_at`)
- `apps.orders.models.OrderItem` (`product_type`, nullable `poster`, `merchandise_product`, `price`, `quantity`, `total_price`)
- `apps.payments.models.PaymentTransaction` (`status`, `payment_gateway`, `payment_method`, `amount`, `refunded_amount`, `razorpay_order_id`, `razorpay_payment_id`)
- `apps.payments.models.RazorpayWebhookEvent` (`event_id` unique, `event_type`, `status`, `payload_snapshot`)
- `apps.payments.models.RefundRequest` (`status`, `amount`, `requested_at`, `refund_transaction_id`)
- `apps.payments.models.PaymentSettings` (`cod_enabled`, `prepaid_enabled`, `max_failed_attempts_alert`)
- `apps.products.models.Poster` (`CATEGORY_CHOICES`, `stock`, `is_active`)
- `apps.merchandise.models.MerchandiseProduct` (`is_active`, `is_archived`)
- `apps.accounts.models.User` (`is_staff`, `is_superuser`, `is_active`, `created_at`, `full_name`)

---

## 6. Database Migrations

**None required** for these fixes. Existing schema supports all dashboard queries and `RazorpayWebhookEvent` uniqueness/idempotency.

---

## 7. SQL Queries Required for Manual Execution

**None required.**

---

## 8. Dashboard API Changes

`GET /api/orders/admin/dashboard-stats/` preserves **100%** of existing response keys and adds backward-compatible metrics:

- In `summary`:
  - `today_orders`, `monthly_orders`
  - `prepaid_orders`, `cod_orders`
  - `poster_units_sold`, `poster_sales_value`
  - `merchandise_units_sold`, `merchandise_sales_value`, `merchandise_orders_count`
  - `total_merchandise_products`, `active_merchandise_products`
- Top-level `razorpay_stats`:
  - `total_transactions`, `captured_count`, `authorized_count`, `failed_count`, `refunded_count`, `captured_amount`

---

## 9. Date Filtering Fixes

- `DashboardDateRangeSerializer` strictly validates `YYYY-MM-DD`, rejects partial ranges (`start_date` without `end_date`), inverted ranges (`start_date > end_date`), future `end_date`, and invalid formats with **HTTP 400**.
- `_date_bounds()` uses `timezone.get_current_timezone()` (`Asia/Kolkata`) with `created_at__gte` start-of-day (`00:00:00`) and `created_at__lt` next-day-start (making `end_date` fully inclusive).
- Empty date ranges return valid zero values (`total_orders: 0`, `verified_revenue: "0.00"`, `razorpay_stats.total_transactions: 0`).

---

## 10. Performance Improvements

- All dashboard statistics use single-query conditional ORM aggregations (`Count(..., filter=Q(...))`, `Sum(..., filter=Q(...))`, `ExpressionWrapper`) — zero Python loops over full order lists.
- No stale caching was added for financial statistics.

---

## 11. Exact Razorpay Webhook URL

**Canonical registered URL:**
```text
POST /api/payments/razorpay/webhook/
```
*(Django URL name: `razorpay-webhook`, defined in `backend/config/urls.py` line 74.)*

> **Why this URL was retained instead of adding `/api/payments/webhooks/razorpay/`:**  
> `POST /api/payments/razorpay/webhook/` was already registered, wired to `apps.orders.razorpay_views.razorpay_webhook`, and referenced by 3 existing automated test suites (`test_razorpay.py`, `apps/payments/tests.py`, and `test_monitoring_suite.py`). Per instructions not to create duplicate routes or break existing architecture, this single canonical route was kept and hardened. Configure `https://<your-domain>/api/payments/razorpay/webhook/` in the Razorpay Dashboard.

---

## 12. Django `urls.py` Changes

No duplicate route was added. `backend/config/urls.py` already maps:
```python
path('api/payments/razorpay/webhook/', razorpay_webhook, name='razorpay-webhook'),
```
Verified via `django.urls.reverse('razorpay-webhook')` and `django.urls.resolve('/api/payments/razorpay/webhook/')`.

---

## 13. Signature Verification Implementation

- Decorated with `@csrf_exempt` strictly on `razorpay_webhook` only (CSRF untouched everywhere else).
- Accepts `POST` only (`405 Method Not Allowed` otherwise).
- Reads `RAZORPAY_WEBHOOK_SECRET` strictly from Django settings / environment (never confused with `RAZORPAY_KEY_SECRET`; never logged or returned).
- Returns `503` safely if `RAZORPAY_WEBHOOK_SECRET` is unset/empty.
- Returns `400` if `X-Razorpay-Signature` header is missing.
- Verifies exact raw `request.body` bytes via HMAC SHA256 + constant-time comparison (`hmac.compare_digest` directly when API keys are absent, or Razorpay SDK `utility.verify_webhook_signature` when API keys are configured).
- Logs invalid signature attempts as `INVALID_WEBHOOK_SIGNATURE` security alerts without exposing tracebacks or secrets.

---

## 14. Idempotency Implementation

- Uses `RazorpayWebhookEvent` with unique `event_id` (from `X-Razorpay-Event-Id` header or SHA-256 hash of raw payload).
- Runs `select_for_update().get_or_create(...)` inside `transaction.atomic()`.
- Returns `200 {"status": "duplicate_ignored"}` for previously `PROCESSED` events.
- Catches `IntegrityError` if two concurrent deliveries race on PostgreSQL's `UNIQUE(event_id)` constraint, returning `200 {"status": "duplicate_ignored"}` safely.
- Stores only allow-listed metadata via `sanitize_webhook_payload()`.

---

## 15. Supported Webhook Events

Processed by `apps.payments.services.webhook_processor.process_razorpay_event`:
- **Payment lifecycle:** `payment.authorized`, `payment.captured`, `payment.failed`, `order.paid`
- **Refund lifecycle:** `refund.created`, `refund.processed`, `refund.failed`, `refund.speed_changed`
- **Disputes:** `payment.dispute.{created,under_review,action_required,won,lost,closed}`
- **Gateway downtime:** `payment.downtime.{started,updated,resolved,scheduled,cancelled}`
- **Health monitoring:** `health.payment_{success_rate,volume}_decline.{created,updated,resolved}`

Unsupported events are recorded as `IGNORED` and return `200 {"status": "ignored"}` safely.

---

## 16. Automated Test Results

```powershell
cd "d:\Coding\projects\Bagui\Design 4\bengali-poster-store\backend"
.\.venv\Scripts\python.exe manage.py test apps.orders.test_dashboard_and_webhook_fixes apps.orders.test_dashboard_suite apps.orders.test_razorpay apps.merchandise.tests --settings=config.test_sqlite_settings --noinput -v 1
```

**Result: `Ran 51 tests in 1.189s — OK`**
- `apps.orders.test_dashboard_and_webhook_fixes`: **14/14 passed** (mixed poster+merchandise regression, empty range, invalid date 400s, exact user range `2026-12-02`→`2026-12-31` 200, URL resolve, GET 405, missing/invalid sig 400, malformed JSON 400, `payment.captured` + duplicate idempotency, `payment.failed`, `refund.processed`, unknown event, missing order ref, concurrent `IntegrityError` race).
- `apps.orders.test_dashboard_suite`: **All passed**.
- `apps.orders.test_razorpay`: **All passed**.
- `apps.merchandise.tests`: **15/15 passed**.

---

## 17. Remaining Issues & Configuration Requirements

- **Environment Variables:** Ensure `backend/.env` on your host sets distinct values for `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, and `RAZORPAY_WEBHOOK_SECRET` (Test Mode secret for Test webhooks; Live Mode secret for Live webhooks).
- **Public Webhook Exposure:** Razorpay requires a publicly reachable HTTPS URL to deliver live webhooks. For local development, use a tunnel (e.g., ngrok / Cloudflare Tunnel) pointing to `http://localhost:8000/api/payments/razorpay/webhook/` and register that HTTPS URL in the Razorpay Dashboard.
- **No Browser Push Dependency:** Server-to-server webhooks update PostgreSQL asynchronously. No polling was added; customers see updated payment status when revisiting **My Orders**, refreshing **Order Details**, or via the existing verified checkout callback.
- **Live PostgreSQL Check:** Because the sandbox cannot connect to host PostgreSQL (`localhost:5432`), verify the live dashboard endpoint in your browser after restarting Django.
