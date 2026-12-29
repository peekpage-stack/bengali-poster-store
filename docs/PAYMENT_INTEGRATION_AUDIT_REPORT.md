# PeekPage – Payment Integration Audit Report

**Audit Date:** 2026-12-30  
**Scope:** Backend (`backend/`), Customer Storefront (`customer-frontend/`), Admin Panel (`admin-panel/`), PostgreSQL schema, Razorpay configuration.  
**Note:** No secret keys or credential values are included in this report.

---

## 1. Overall Integration Status

**Partially implemented & broken in key UI/serialization paths.**

The core backend Razorpay endpoints, `PaymentSettings` table, `RazorpayWebhookEvent` idempotency log, Checkout COD/Prepaid selector, and mocked unit tests exist and pass. However, **two critical runtime/data bugs** were discovered during audit:

1. **Admin Panel `/payments` crashes at runtime** (`ReferenceError: RefreshCcw is not defined` in `admin-panel/src/pages/PaymentManager.jsx` line 453 — `RefreshCcw` is rendered in JSX without being imported).
2. **`CustomerOrderSerializer` omits all payment fields** (`payment_status`, `payment_status_display`, `payment_method`, `razorpay_order_id`, `razorpay_payment_id`), preventing `OrderConfirmation.jsx`, `MyOrders.jsx`, and `OrderDetails.jsx` from displaying accurate payment status, method, or Razorpay IDs.

Additionally, `PaymentManager.jsx` lacks `RAZORPAY` and extended status options (`CREATED`, `AUTHORIZED`, `CAPTURED`, `COLLECTED`, `CANCELLED`), amount range filters, sort controls, and full-filter CSV export; `MyOrders.jsx` and `OrderDetails.jsx` lack payment status display and retry payment actions; and `CustomerPaymentHistory.jsx` triggers an ESLint `react-hooks/set-state-in-effect` error.

---

## 2. Component-wise Status

| Component | Status | Problem | Required Action |
|---|---|---|---|
| Razorpay SDK | WORKING | `razorpay==2.0.2` installed in `backend/.venv` and pinned in `backend/requirements.txt` | Keep pinned on VPS install |
| API credentials | CONFIGURATION REQUIRED | Env vars present in `backend/.env` (values redacted); must confirm `rzp_test_` prefix and configure matching VPS env vars | Verify Test Mode keys locally & on Home VPS |
| Payment creation | WORKING | `POST /api/payments/razorpay/create-order/` locks DB `total_amount` in paise, checks `prepaid_enabled`, upserts `PaymentTransaction` | Re-verify in live Test Mode after restart |
| Payment verification | WORKING | `POST /api/payments/razorpay/verify/` checks HMAC using DB `razorpay_order_id`, checks capture status (`authorized` vs `captured`), guards amount mismatch | Re-verify with real Razorpay Test Mode payment |
| Webhook | PARTIALLY WORKING | Raw-body HMAC verification, `X-Razorpay-Event-Id` idempotency, and all 7 events implemented; not yet tested against live Razorpay Dashboard delivery | Register webhook URL on Razorpay Dashboard for `peekpage.in` |
| Signature verification | WORKING | Server-side HMAC SHA256 using DB `razorpay_order_id` and webhook secret; returns clean HTTP 503 if secret missing | None |
| PostgreSQL payment storage | WORKING | `orders.0017`, `orders.0018`, `payments.0004` applied locally; `PaymentSettings`, `RazorpayWebhookEvent`, `PaymentTransaction`, `RefundRequest` exist | Apply migrations on Home VPS |
| COD integration | WORKING | Admin toggle persisted in PostgreSQL, server validates checkout, creates pending COD `PaymentTransaction`, marks collected without changing fulfillment status | Surface in `MyOrders`/`OrderDetails` via serializer fix |
| Prepaid integration | PARTIALLY WORKING | Checkout launches Razorpay cleanly, but `CustomerOrderSerializer` hides `payment_status`/`payment_method` and `MyOrders`/`OrderDetails` lack Retry Payment | Expose payment fields on `CustomerOrderSerializer` & add Retry Payment UI |
| Customer payment history | PARTIALLY WORKING | Owner-scoped API works and `CustomerPaymentHistory.jsx` exists, but ESLint reports `react-hooks/set-state-in-effect` | Refactor `useEffect` async fetch cleanly |
| Admin payment dashboard | NOT WORKING | `PaymentManager.jsx` crashes on mount due to missing `RefreshCcw` import | Import `RefreshCcw` and verify all 10 real KPI cards |
| Admin payment records | NOT WORKING | Same crash + missing `RAZORPAY` / extended statuses in filters, missing `order_number`, `order_status`, `razorpay_order_id`, payment time, amount range, sort, and filtered CSV export | Repair `PaymentManager.jsx`, `TransactionDetailsModal.jsx`, and `PaymentExportCsvView` |
| Refund management | PARTIALLY WORKING | Backend calls `client.payment.refund(...)` for Razorpay orders and supports `/api/admin-portal/payments/refund/` & `/api/admin-portal/payments/<id>/refund/`; `TransactionDetailsModal` needs updated statuses & real Razorpay fields | Update `TransactionDetailsModal.jsx` and re-test |

---

## 3. API Status

| Method | Endpoint | Purpose | Auth | Status | Connected to React | Tested |
|---|---|---|---|---|---|---|
| GET | `/api/payments/configuration/` | Active COD/Prepaid flags & Razorpay readiness | Public | WORKING | Yes (`Checkout.jsx`) | Yes (unit) |
| POST | `/api/payments/razorpay/create-order/` | Create Razorpay order from DB `total_amount` | Customer JWT | WORKING | Yes (`startRazorpayCheckout.js`) | Yes (mocked) |
| POST | `/api/payments/razorpay/verify/` | Verify HMAC signature, capture status & amount | Customer JWT | WORKING | Yes (`startRazorpayCheckout.js`) | Yes (mocked) |
| POST | `/api/payments/razorpay/webhook/` | Idempotent 7-event Razorpay webhook | HMAC Signature | WORKING | N/A (Razorpay server) | Yes (mocked) |
| GET | `/api/orders/my-orders/` | Customer order list (newest first) | Customer JWT | PARTIALLY WORKING | Yes (`MyOrders.jsx`) | Missing payment fields in serializer |
| GET | `/api/orders/my-orders/<id>/` | Customer order detail (IDOR protected) | Customer JWT | PARTIALLY WORKING | Yes (`OrderDetails.jsx`) | Missing payment fields in serializer |
| GET | `/api/orders/payments/` | Customer payment history (owner-scoped) | Customer JWT | WORKING | Yes (`CustomerPaymentHistory.jsx`) | Yes (unit) |
| GET | `/api/orders/payments/<id>/` | Customer single payment detail (owner-scoped) | Customer JWT | WORKING | Ready | Yes (unit) |
| GET/PATCH | `/api/admin-portal/payment-settings/` | Persistent COD/Prepaid toggles + MongoDB audit | MongoDB Admin | WORKING | Yes (`PaymentManager.jsx`) | Yes (unit + live Mongo log) |
| GET | `/api/admin-portal/payments/dashboard/` | Real PostgreSQL KPI aggregates | MongoDB Admin | WORKING | Yes (`PaymentManager.jsx`) | Yes (unit) |
| GET | `/api/admin-portal/payments/` | Paginated/filtered payment transactions | MongoDB Admin | PARTIALLY WORKING | Broken by `RefreshCcw` crash | Needs UI fix |
| GET | `/api/admin-portal/payments/<id>/` | Single payment transaction details | MongoDB Admin | WORKING | Yes (`TransactionDetailsModal.jsx`) | Needs badge/field update |
| POST | `/api/admin-portal/payments/refresh-status/` | Sync payment status from Razorpay API | MongoDB Admin | WORKING | Yes (`PaymentManager.jsx`) | Needs live Test Mode check |
| POST | `/api/admin-portal/payments/cod/mark-collected/` | Mark COD collected (fulfillment untouched) | MongoDB Admin | WORKING | Yes (`PaymentManager.jsx`) | Yes (unit) |
| POST | `/api/admin-portal/payments/refund/` | Admin Razorpay refund endpoint | MongoDB Admin | WORKING | Backend API ready | Yes (mocked) |
| POST | `/api/admin-portal/payments/<id>/refund/` | Refund modal endpoint (calls Razorpay API) | MongoDB Admin | WORKING | Yes (`InitiateRefundModal.jsx`) | Yes (mocked) |
| GET | `/api/admin-portal/payments/export/` | CSV export of payment records | MongoDB Admin | PARTIALLY WORKING | Yes (`PaymentManager.jsx`) | Needs full filter parity |

---

## 4. Database Status

- **Existing tables:** `orders_order`, `payments_paymenttransaction`, `payments_refundrequest`, `payments_paymentsettings`, `payments_razorpaywebhookevent`.
- **Recent migrations applied locally:** `orders.0017` (Razorpay fields), `orders.0018` (extended `payment_status` choices), `payments.0004` (`PaymentSettings`, `RazorpayWebhookEvent`, extended `PaymentTransaction` fields & index `payments_pa_verific_149bba_idx`).
- **Pending on Home VPS:** `orders.0017`, `orders.0018`, `payments.0004` must be applied via `python manage.py migrate`.
- **Relationships:** `PaymentTransaction.order → Order` (FK), `RefundRequest.payment → PaymentTransaction` (FK), `Order.user → User` (FK).
- **Consistency:** Duplicate `payment_status` field on `Order` was already removed so `PARTIALLY_REFUNDED`, `COLLECTED`, `AUTHORIZED`, `CAPTURED`, and `CANCELLED` persist accurately. No sensitive card/CVV/UPI PIN fields exist.

---

## 5. Security Status

- **Server-side payment verification:** IMPLEMENTED (HMAC SHA256 using DB `razorpay_order_id`).
- **Webhook signature verification:** IMPLEMENTED (raw request body + `RAZORPAY_WEBHOOK_SECRET`; fails closed with HTTP `503` if missing, `400` on bad signature).
- **Amount validation:** IMPLEMENTED (`create-order` locks DB `total_amount` in paise; `verify` rejects mismatched gateway amounts).
- **Duplicate payment protection:** IMPLEMENTED (`unique` `razorpay_order_id`, `unique` `event_id` on `RazorpayWebhookEvent`, idempotent `_mark_order_paid`).
- **Customer ownership validation:** IMPLEMENTED (`user=request.user` on orders, `order__user=request.user` on payments; returns `404` for other customers).
- **Admin authorization:** IMPLEMENTED (`IsMongoDBAdminAuthenticated` on all `/api/admin-portal/` payment endpoints).
- **Secret-key protection:** IMPLEMENTED (`RAZORPAY_KEY_SECRET` and `RAZORPAY_WEBHOOK_SECRET` never leave Django; `.env` is gitignored).

---

## 6. Final Audit Summary

- **Total components inspected:** 13
- **WORKING:** 6 (SDK, payment creation, payment verification, signature verification, PostgreSQL storage, COD integration)
- **PARTIALLY WORKING:** 4 (Webhook live delivery pending, Prepaid UI/serializer gap, Customer payment history ESLint issue, Refund details modal polish)
- **NOT WORKING:** 2 (Admin Payment Dashboard & Records crashing due to missing `RefreshCcw` import in `PaymentManager.jsx`)
- **CONFIGURATION REQUIRED:** 1 (Confirm `rzp_test_` keys & configure Home VPS `.env` + Dashboard webhook)
- **Critical errors to fix immediately:**
  1. Import `RefreshCcw` in `admin-panel/src/pages/PaymentManager.jsx`.
  2. Expose `payment_status`, `payment_status_display`, `payment_method`, `razorpay_order_id`, and `razorpay_payment_id` on `CustomerOrderSerializer`.
  3. Complete `MyOrders.jsx` and `OrderDetails.jsx` payment status display & Retry Payment flow.
  4. Complete `PaymentManager.jsx` filters/table/CSV parity and fix `CustomerPaymentHistory.jsx` ESLint warning.
