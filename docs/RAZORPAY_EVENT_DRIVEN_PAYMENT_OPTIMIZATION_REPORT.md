# PeekPage – Razorpay Event-Driven Payment Optimization Report

**Date:** 2026-12-30  
**Scope:** Eliminated continuous payment/order status polling across the customer storefront and hardened Django's Razorpay webhook endpoint as the authoritative event-driven payment confirmation mechanism.  
**Unchanged by scope:** Existing `PaymentSettings`, `RazorpayWebhookEvent`, `PaymentTransaction`, `Order` models (0 new migrations), MongoDB admin auth, Buy Now, Selective Cart Checkout, and normal checkout workflows.

---

## 1. Existing Polling Mechanisms Discovered

A repository-wide search across `customer-frontend/src/` and `admin-panel/src/` for `setInterval`, payment verification loops, and repeated status requests identified:

### Customer Storefront (Payment / Order Polling — REMOVED)
| File | Line | Mechanism Discovered | Action |
|---|---|---|---|
| `customer-frontend/src/pages/MyOrders.jsx` | 119 | `setInterval(refreshIfVisible, 20000)` | **Removed** (replaced with event-driven load-on-mount + tab-return `visibilitychange` + manual Retry/Refresh button) |
| `customer-frontend/src/pages/OrderDetails.jsx` | 94 | `setInterval(refreshIfVisible, 20000)` | **Removed** (replaced with event-driven load-on-mount + tab-return `visibilitychange` + manual Refresh button) |
| `customer-frontend/src/pages/OrderTracking.jsx` | 109 | `setInterval(refreshIfVisible, 20000)` | **Removed** (replaced with event-driven load-on-mount + tab-return `visibilitychange` + manual Refresh button) |

### Confirmed Non-Payment Intervals (PRESERVED — Unrelated Features)
- `customer-frontend/src/components/DynamicPromotionsAndNotices.jsx:40` — 1s local countdown clock (0 API calls).
- `customer-frontend/src/components/Navbar.jsx:90` — 6s announcement ticker rotation (0 API calls).
- `customer-frontend/src/context/CartContext.jsx:551` — 60s catalog/price sync when cart is open or non-empty (not payment-status polling).
- `admin-panel/src/components/Header.jsx:26` — 30s admin notification unread count (unrelated).
- `admin-panel/src/components/InteractiveCaptcha.jsx:69` — 1s CAPTCHA timer (0 API calls).
- `admin-panel/src/components/BackupRecoveryManager.jsx:383` — active backup job status monitor (unrelated).
- `admin-panel/src/pages/MonitoringDashboard.jsx:103` — 15s live website monitoring dashboard (unrelated).

### Confirmed Checkout Behaviour
- `startRazorpayCheckout.js` makes **0 polling requests** while the Razorpay checkout modal is open. It invokes `POST /api/payments/razorpay/create-order/` once, waits silently for Razorpay's callback, and sends a single one-shot HMAC verification request (`POST /api/payments/razorpay/verify/`) on completion.

---

## 2. Event-Driven Webhook Architecture Implemented

1. **Payment initiation:** `Checkout.jsx` creates a pending PostgreSQL order (`POST /api/orders/checkout/`), calls `POST /api/payments/razorpay/create-order/` once (reusing existing pending Razorpay order if retried), and opens Razorpay Checkout.
2. **During payment:** Zero payment-status polling requests are sent to Django or PostgreSQL.
3. **Webhook confirmation (primary authoritative path):** `POST /api/payments/razorpay/webhook/` receives `payment.captured`, `order.paid`, `payment.authorized`, `payment.failed`, `refund.created`, `refund.processed`, and `refund.failed`.
4. **Hardened processing (`backend/apps/orders/razorpay_views.py`):**
   - Verifies raw UTF-8 request body HMAC against `X-Razorpay-Signature` and `RAZORPAY_WEBHOOK_SECRET` (rejects missing secret with `503` and invalid signature with `400`).
   - Extracts `order.entity` in addition to `payment.entity` and `refund.entity` so `order.paid` works even when `payment.entity` is secondary or omitted.
   - Locks the `RazorpayWebhookEvent` row with `select_for_update()` for race-free idempotency (`X-Razorpay-Event-Id` header with SHA-256 fallback).
   - **Validates payment currency (`INR`)** before marking an order paid (records `currency_mismatch` failure and returns `400`).
   - **Validates payment amount in paise** against PostgreSQL `Order.total_amount` before marking paid (records `amount_mismatch` failure and returns `400`).
   - Uses a **nested `transaction.atomic()` savepoint** inside the event handler so unexpected exceptions roll back partial order/transaction mutations while persisting `wh_event.status = "FAILED"` and returning `500` so Razorpay retries.
   - Logs newly captured orders via `was_newly_paid = _mark_order_paid(...)` so duplicate deliveries never repeat post-payment side effects.
5. **Frontend non-polling confirmation (`Checkout.jsx` & `OrderConfirmation.jsx`):**
   - `Checkout.jsx` checks `verifyData?.status` — only marks confirmation/clears cart when server verification confirms `paid` / `already_paid`.
   - If payment is `authorized` (awaiting webhook capture) or webhook is delayed, `OrderConfirmation.jsx` displays an honest *"Processing Payment Confirmation"* state (never falsely claiming *"Payment Successful"* or playing confetti) with a manual **Refresh Payment Status** button (zero polling).
   - Failed payments display *"Payment Failed — Order Not Paid"*.

---

## 3. API Endpoints & Files Modified

- [razorpay_views.py](file:///d:/Coding/projects/Bagui/Design%204/bengali-poster-store/backend/apps/orders/razorpay_views.py) — Hardened `POST /api/payments/razorpay/webhook/` (`order.entity`, amount & currency checks, row-locked idempotency, nested savepoint rollback, audit logging).
- [MyOrders.jsx](file:///d:/Coding/projects/Bagui/Design%204/bengali-poster-store/customer-frontend/src/pages/MyOrders.jsx) — Removed 20s `setInterval` polling.
- [OrderDetails.jsx](file:///d:/Coding/projects/Bagui/Design%204/bengali-poster-store/customer-frontend/src/pages/OrderDetails.jsx) — Removed 20s `setInterval` polling.
- [OrderTracking.jsx](file:///d:/Coding/projects/Bagui/Design%204/bengali-poster-store/customer-frontend/src/pages/OrderTracking.jsx) — Removed 20s `setInterval` polling.
- [OrderConfirmation.jsx](file:///d:/Coding/projects/Bagui/Design%204/bengali-poster-store/customer-frontend/src/pages/OrderConfirmation.jsx) — Added accurate `authorized` / pending-webhook / failed states and manual **Refresh Payment Status** button (zero polling).
- [Checkout.jsx](file:///d:/Coding/projects/Bagui/Design%204/bengali-poster-store/customer-frontend/src/pages/Checkout.jsx) — Distinguished `paid`/`already_paid` from `authorized` awaiting webhook capture before clearing cart/Buy Now session.
- [test_razorpay.py](file:///d:/Coding/projects/Bagui/Design%204/bengali-poster-store/backend/apps/orders/test_razorpay.py) — Added 3 new webhook hardening tests (`amount/currency mismatch`, `duplicate ignored + late failure guard`, `webhook before verify`).

---

## 4. Database Changes

- **Migrations:** **None required.** Reused existing `RazorpayWebhookEvent`, `PaymentTransaction`, `PaymentSettings`, and `Order` tables cleanly.

---

## 5. Before-and-After Request Counts (Measured Code Behaviour)

| Scenario | Before | After |
|---|---|---|
| Active customer tab on `/my-orders`, `/my-orders/<id>`, or `/order-tracking/<id>` (per hour) | **180 requests/hour** (every 20s) | **0 background polling requests/hour** (fetches only on mount, tab return, or manual click) |
| Customer completing payment on Razorpay modal | 0 status polling requests (1 create + 1 verify) | **0 status polling requests** (1 create + webhook push + 1 verify) |
| Duplicate Razorpay webhook deliveries | Ignored after `PROCESSED` (no amount/currency check) | **Locked with `select_for_update()`, rejected on amount/currency mismatch, ignored after `PROCESSED`** |

---

## 6. Payment Scenario Test Results

Executed `manage.py check` + `manage.py test apps.orders.test_razorpay apps.orders.test_selective_checkout apps.payments.tests`:

- **Django system check:** **PASS** (`0` issues)
- **Automated backend suite:** **27/27 PASS** (14.561s)

| # | Scenario | Status | Notes |
|---|---|---|---|
| 1 | Successful payment (`verify` + webhook `payment.captured`) | **PASS** | Verified in `test_razorpay.py` |
| 2 | Failed payment (`payment.failed` / invalid signature) | **PASS** | Order marked `FAILED` / remains `PENDING`, never `PAID` |
| 3 | Customer closes / cancels Razorpay modal | **PASS (static + previous audit)** | Keeps cart & Buy Now session safe; retries same DB order (`NOT TESTED` in live browser) |
| 4 | Webhook arrives after customer returns / verify | **PASS** | `_mark_order_paid` is idempotent |
| 5 | Webhook arrives before customer verify callback | **PASS** | `test_webhook_before_verify_returns_already_paid_idempotently` returns `already_paid` |
| 6 | Duplicate webhook delivery (`X-Razorpay-Event-Id`) | **PASS** | `test_webhook_duplicate_ignored_and_late_failure_cannot_downgrade_paid_order` returns `duplicate_ignored` |
| 7 | Late `payment.failed` after `payment.captured` | **PASS** | Cannot downgrade an already-`PAID` order |
| 8 | Invalid webhook signature / missing secret | **PASS** | Rejected (`400` / `503`) |
| 9 | Incorrect payment amount or currency (`USD`) | **PASS** | `test_webhook_rejects_amount_and_currency_mismatch` rejects with `400`, order remains `PENDING` |
| 10 | Delayed webhook delivery on `/order-confirmation/<id>` | **PASS (unit/UI code)** | Shows pending state + manual Refresh button (`NOT TESTED` in live browser) |
| 11 | Buy Now & Selective Cart Checkout + Razorpay paise locking | **PASS** | All 8 tests in `test_selective_checkout.py` passed |
| 12 | Live Razorpay Test Mode / Cloudflare Tunnel webhook E2E | **NOT TESTED** | Requires live Razorpay dashboard webhook delivery against tunnel/VPS |

---

## 7. Frontend Verification

- **Polling audit (`Select-String` for `setInterval` in `customer-frontend/src/`):** **PASS** — 0 payment/order polling intervals remain.
- **ESLint** (`MyOrders.jsx`, `OrderDetails.jsx`, `OrderTracking.jsx`, `OrderConfirmation.jsx`, `Checkout.jsx`): **PASS** (0 errors, 0 warnings).
- **Production Vite build (`npx.cmd vite build`):** **PASS** (2,190 modules in 965 ms).

---

## 8. Remaining Issues / Deployment Checklist

1. **Webhook endpoint reachability:** Ensure your Razorpay Dashboard webhook URL points to `https://<your-domain>/api/payments/razorpay/webhook/` with events enabled: `payment.captured`, `payment.authorized`, `payment.failed`, `order.paid`, `refund.created`, `refund.processed`, `refund.failed`.
2. **Secrets:** Confirm `RAZORPAY_WEBHOOK_SECRET` matches the exact secret configured in Razorpay Dashboard (never committed to Git).
3. **Production checkout gate:** Remember `CustomerOrderCreateView` still checks `APP_ENV == 'production'` and returns `503` until you explicitly enable live checkout.
4. **Live smoke test:** Run one end-to-end Razorpay Test Mode transaction over your tunnel/staging server to verify live webhook delivery, pending-to-paid transition on `/order-confirmation`, and duplicate event handling.
