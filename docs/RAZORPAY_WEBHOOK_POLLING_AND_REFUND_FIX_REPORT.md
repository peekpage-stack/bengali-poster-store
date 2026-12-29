# PeekPage – Razorpay Webhook, Polling Elimination & Refund Fix Report

**Date:** 2026-12-30  
**Scope:** End-to-end root-cause fix for the `CAPTURED` payment refund rejection bug, refund webhook accounting bug, residual storefront polling/refresh activity during active Razorpay checkout, and complete verification of all 7 Razorpay webhook events.  
**Unchanged by scope:** Database schema (0 new migrations), MongoDB admin auth, existing `PaymentSettings` and `RazorpayWebhookEvent` models, Buy Now, Selective Cart Checkout, and normal checkout logic.

---

## 1. Exact Cause of Polling & 2. Files Responsible

A repository-wide audit across `customer-frontend/`, `admin-panel/`, and `backend/` found:

1. **Previously removed payment/order 20-second `setInterval` polling (confirmed gone):**
   - `customer-frontend/src/pages/MyOrders.jsx` — 20s `setInterval` removed (replaced with load-on-mount + tab-return + manual retry).
   - `customer-frontend/src/pages/OrderDetails.jsx` — 20s `setInterval` removed (replaced with load-on-mount + tab-return + manual refresh).
   - `customer-frontend/src/pages/OrderTracking.jsx` — 20s `setInterval` removed (replaced with load-on-mount + tab-return + manual refresh).
2. **Remaining background activity discovered & paused during active Razorpay checkout:**
   - `customer-frontend/src/context/CartContext.jsx` (lines 535–557): Runs a 60-second `setInterval` plus `focus`/`visibilitychange` listeners calling `refreshPricing()`. Although this targets catalog pricing (`/api/products/...`) rather than payment status, it **still fired requests to Django while a customer sat on Razorpay Checkout or switched back from a UPI/bank app**.
   - **Fix applied:** `startRazorpayCheckout.js` now toggles `document.body.dataset.razorpayOpen = '1'` while the Razorpay modal is open (cleared in `handler`, `payment.failed`, `ondismiss`, and `catch`), and `CartContext.jsx` skips interval/focus/visibility refreshes whenever `razorpayOpen === '1'`.
3. **Confirmed zero payment-status polling in `backend/` and `admin-panel/`:**
   - No Celery tasks, APScheduler jobs, cron hooks, or pending-payment monitoring loops exist anywhere in `backend/`.
   - Admin Panel intervals (`Header.jsx` unread notifications, `InteractiveCaptcha.jsx` math timer, `BackupRecoveryManager.jsx` job progress, `MonitoringDashboard.jsx` live telemetry) are unrelated to Razorpay payment-status polling.

---

## 3. Polling Mechanisms Removed / Suppressed

- All 3 `20s` order/payment `setInterval` loops removed (`MyOrders.jsx`, `OrderDetails.jsx`, `OrderTracking.jsx`).
- `CartContext.jsx` 60s/focus/visibility catalog refresh suppressed while Razorpay Checkout modal is open (`document.body.dataset.razorpayOpen === '1'`).
- `OrderConfirmation.jsx` has **0 auto-polling**; pending/authorized prepaid orders show a manual **Refresh Payment Status** button only.
- `startRazorpayCheckout.js` performs **0 status-polling calls** during checkout (1 create-order call + 1 one-shot HMAC verify call on callback).

---

## 4. Webhook Events Implemented & 5. Security Implementation

Endpoint: `POST /api/payments/razorpay/webhook/` ([razorpay_views.py](file:///d:/Coding/projects/Bagui/Design%204/bengali-poster-store/backend/apps/orders/razorpay_views.py))

All **7** events are implemented inside a single atomic, idempotent handler:
1. **`payment.captured`** — Validates signature, raw UTF-8 body, `INR` currency, exact paise amount vs DB `Order.total_amount`, locks order row, marks `PAID` / `CAPTURED` exactly once.
2. **`order.paid`** — Extracts `order.entity` and/or `payment.entity`, runs identical amount/currency/idempotency logic as `payment.captured`.
3. **`payment.failed`** — Records failed attempt and reason; never downgrades an already-`PAID`/`CAPTURED`/`REFUNDED` order (protects against late out-of-order failures).
4. **`payment.authorized`** — Records `AUTHORIZED` state only; never treats authorization alone as captured/paid.
5. **`refund.created`** — Records/updates `RefundRequest` (`PROCESSING`) keyed by Razorpay `refund_id` (creates row if out-of-order, never overwrites `COMPLETED`).
6. **`refund.processed`** — Idempotently marks `RefundRequest` as `COMPLETED`, **adds** `refund_amount_paise` (integer paise math) to `PaymentTransaction.refunded_amount` **once per unique `refund_id`** (never overwrites prior partial refunds!), and transitions payment & order status to `PARTIALLY_REFUNDED` vs `REFUNDED`.
7. **`refund.failed`** — Records/marks `RefundRequest` as `FAILED` without reducing refunded balance (frees reserved balance for retry).

Security guarantees:
- Raw-body HMAC SHA256 signature verification via `RAZORPAY_WEBHOOK_SECRET` (`503` if missing, `400` if invalid).
- `RazorpayWebhookEvent` locked with `select_for_update()` keyed by `X-Razorpay-Event-Id` (or SHA-256 fallback).
- Nested `transaction.atomic()` savepoint rolls back partial mutations on exception while persisting `FAILED` event status and returning `500` for Razorpay retry.
- Unknown Razorpay order IDs return `200` safely without crashing.

---

## 6. Refund Bug Root Causes & 7. Refund API Changes

Exact root causes of `"Cannot refund transaction in status 'CAPTURED'. Only successful payments can be refunded."`:

1. **`backend/apps/payments/services/gateway.py:111`** — `execute_gateway_refund()` checked `if payment.status not in ['SUCCESS', 'PARTIALLY_REFUNDED']:`, explicitly rejecting **`'CAPTURED'`**!
2. **`admin-panel/src/pages/PaymentManager.jsx:666`** — Table action visibility checked `['SUCCESS', 'PARTIALLY_REFUNDED']` (omitting `'CAPTURED'`), whereas `TransactionDetailsModal.jsx:25` allowed `'CAPTURED'`.
3. **`backend/apps/payments/views.py` (`PaymentInitiateRefundView`)** — Created `RefundRequest(status='PENDING')` before validating eligibility/balance, leaving orphaned `PENDING` rows on rejected refunds.
4. **`backend/apps/orders/razorpay_views.py` (`admin_razorpay_refund`)** — Checked `amount_paise > max_paise` instead of subtracting already-refunded and in-flight `PROCESSING` refunds, and set `REFUNDED` based on single refund size instead of cumulative refunded total.
5. **`backend/apps/orders/razorpay_views.py` (`refund.processed` webhook)** — Used `if txn.refunded_amount < refund_amount: txn.refunded_amount = refund_amount`, which **overwrote** earlier partial refunds instead of accumulating them.
6. **Premature refund completion:** `execute_gateway_refund()` marked `RefundRequest.status = 'COMPLETED'` even when Razorpay returned `status: "pending"` / `"created"`.

**Fixes applied:**
- Allowed `('SUCCESS', 'CAPTURED', 'PARTIALLY_REFUNDED')` consistently across `gateway.py`, `views.py`, `razorpay_views.py`, and `PaymentManager.jsx` (still rejects `AUTHORIZED`, `CREATED`, `PENDING`, `FAILED`, `CANCELLED`, and already-`REFUNDED`).
- All refund math now uses **integer paise** and subtracts both completed `refunded_amount` and in-flight `PROCESSING` `RefundRequest` rows (prevents duplicate over-refunds while awaiting webhook).
- When Razorpay returns `status: "processed"` → marks `COMPLETED` immediately and updates balances. When Razorpay returns `pending`/`created` → saves as `PROCESSING` and waits for `refund.processed`/`refund.failed` webhook.
- `InitiateRefundModal.jsx` clearly distinguishes **Refund Processed & Confirmed** vs **Refund Initiated (Awaiting Razorpay Webhook Confirmation)** and displays the Gateway Refund ID & status.
- Original captured `PaymentTransaction.amount` is never overwritten during partial refunds.

---

## 8. Database Changes

- **Migrations:** **None required.** Reused existing `PaymentTransaction`, `RefundRequest`, `RazorpayWebhookEvent`, `PaymentSettings`, and `Order` tables.

---

## 9. Files Modified

- [gateway.py](file:///d:/Coding/projects/Bagui/Design%204/bengali-poster-store/backend/apps/payments/services/gateway.py)
- [views.py](file:///d:/Coding/projects/Bagui/Design%204/bengali-poster-store/backend/apps/payments/views.py)
- [razorpay_views.py](file:///d:/Coding/projects/Bagui/Design%204/bengali-poster-store/backend/apps/orders/razorpay_views.py)
- [test_razorpay.py](file:///d:/Coding/projects/Bagui/Design%204/bengali-poster-store/backend/apps/orders/test_razorpay.py)
- [PaymentManager.jsx](file:///d:/Coding/projects/Bagui/Design%204/bengali-poster-store/admin-panel/src/pages/PaymentManager.jsx)
- [InitiateRefundModal.jsx](file:///d:/Coding/projects/Bagui/Design%204/bengali-poster-store/admin-panel/src/components/InitiateRefundModal.jsx)
- [startRazorpayCheckout.js](file:///d:/Coding/projects/Bagui/Design%204/bengali-poster-store/customer-frontend/src/utils/startRazorpayCheckout.js)
- [CartContext.jsx](file:///d:/Coding/projects/Bagui/Design%204/bengali-poster-store/customer-frontend/src/context/CartContext.jsx)

*(Plus prior turn updates already in place: `MyOrders.jsx`, `OrderDetails.jsx`, `OrderTracking.jsx`, `OrderConfirmation.jsx`, `Checkout.jsx`.)*

---

## 10. Automated Testing Results

Executed `manage.py check` + `manage.py test apps.orders.test_razorpay apps.orders.test_selective_checkout apps.payments.tests`:
- **Django system check:** **PASS** (`0` issues)
- **Django test suite:** **30/30 PASS** (15.342s)
- **`admin-panel` Vite build:** **PASS** (1,696 modules in 1.92s)
- **`customer-frontend` Vite build:** **PASS** (2,190 modules in 691 ms)

| Test Scenario | Status | Notes |
|---|---|---|
| Valid `payment.captured` & `order.paid` webhooks | **PASS** | Mocked Razorpay client |
| Valid `payment.failed` & late-failure downgrade protection | **PASS** | Paid orders never downgraded |
| Valid `refund.created`, `refund.processed`, `refund.failed` | **PASS** | Integer paise accumulation verified |
| Out-of-order `refund.processed` before `refund.created` | **PASS** | `test_out_of_order_refund_webhooks_and_unknown_order_id` |
| Unknown Razorpay order ID in webhook | **PASS** | Returns `200` safely |
| Invalid webhook signature / missing secret | **PASS** | Returns `400` / `503` |
| Duplicate webhook delivery | **PASS** | Returns `duplicate_ignored`, no double-counting |
| Incorrect webhook amount or currency (`USD`) | **PASS** | Returns `400`, order stays `PENDING` |
| `CAPTURED` payment partial refund (₹100 of ₹500) | **PASS** | `test_captured_payment_partial_and_full_refunds_via_admin_transaction_endpoint` |
| Refund exceeding remaining balance (₹450 > ₹400) | **PASS** | Rejected with `400` |
| Pending second partial refund (₹400) + duplicate over-refund block | **PASS** | Stays `PROCESSING`; completed to `REFUNDED` by webhook |
| Refund of `FAILED`, `AUTHORIZED`, `CREATED`, already `REFUNDED` | **PASS** | Rejected with `400`, 0 orphan `RefundRequest` rows |
| Actual browser Network tab check while on Razorpay modal | **NOT TESTED** | No live browser run in this turn; inspect manually in DevTools |
| Live Razorpay Test Mode refund API call | **NOT TESTED** | All automated refund tests used mocked `razorpay.Client` |

---

## 11. Before-and-After Payment-Status API Request Counts

| Scenario | Before | After |
|---|---|---|
| Open customer tab on `/my-orders`, `/my-orders/<id>`, `/order-tracking/<id>` | **180 requests/hour** (every 20s) | **0 background polling requests/hour** |
| Customer sitting on open Razorpay Checkout modal | Catalog refresh could fire every 60s / on focus | **0 background requests** (`razorpayOpen` guard pauses `CartContext` refresh too) |
| One-time verify on Razorpay callback | 1 request | 1 request (unchanged, authoritative verification via webhook + HMAC) |

---

## 12. Remaining Issues & Manual Verification Checklist

1. **Live Browser Network Check:** Open Chrome DevTools → Network tab, launch Razorpay Checkout, wait 90+ seconds without completing payment, and confirm **0** requests fire to `/api/payments/` or `/api/orders/` or `/api/products/`.
2. **Live Razorpay Test Mode Refund Check:** Issue one real partial refund and one remaining full refund on a **Test Mode `CAPTURED`** transaction in the Admin Panel and verify webhook delivery updates both Admin Panel and Razorpay Dashboard.
3. **Production checkout gate:** Remember `CustomerOrderCreateView` still returns `503` when `APP_ENV == 'production'` until you explicitly enable live orders.
