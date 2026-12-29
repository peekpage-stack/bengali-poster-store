# PeekPage – Advanced Razorpay Webhook Events & Payment Security Monitoring Report

**Date:** 2026-12-30  
**Scope:** Expanded PeekPage's existing Razorpay integration to support 24 webhook lifecycle events (payment, refund, dispute, downtime, health), centralized security alerts, gateway health tracking, dispute management, webhook event inspection/retry, and real-time PostgreSQL monitoring tabs inside the existing Admin Panel Payments section.  
**Unchanged by scope:** MongoDB admin authentication, existing Admin Panel theme, Buy Now, Selective Cart Checkout, normal checkout, and existing payment/order records. No payment polling was reintroduced.

---

## 1. Events Implemented (25 Total Event Names)

Centralized in [webhook_processor.py](file:///d:/Coding/projects/Bagui/Design%204/bengali-poster-store/backend/apps/payments/services/webhook_processor.py) (`SUPPORTED_EVENTS`):

- **A. Payment Lifecycle (4):**
  - `payment.authorized` (records `AUTHORIZED` only — never marks order paid)
  - `payment.captured` (validates amount/currency, marks `PAID`/`CAPTURED`, deduplicated notification)
  - `payment.failed` (records failure reason, triggers `MULTIPLE_FAILED_ATTEMPTS` alert at configurable threshold, protects already-`PAID` orders from downgrade and logs `UNEXPECTED_STATUS_TRANSITION`)
  - `order.paid` (extracts `order.entity` and/or `payment.entity`, runs identical idempotent capture flow)
- **B. Refund Lifecycle (4):**
  - `refund.created` (records `PROCESSING` request by `refund_id`)
  - `refund.processed` (accumulates integer paise balance once per unique `refund_id`, distinguishes `PARTIALLY_REFUNDED` vs `REFUNDED`)
  - `refund.failed` (records failure without reducing refunded balance)
  - `refund.speed_changed` (records `refund_speed` on `RefundRequest`)
- **C. Payment Disputes (6):**
  - `payment.dispute.created`, `payment.dispute.under_review`, `payment.dispute.action_required`, `payment.dispute.won`, `payment.dispute.lost`, `payment.dispute.closed`
  - Terminal states (`WON`, `LOST`, `CLOSED`) are protected against stale out-of-order events. Urgent admin notifications emitted for created, action-required, under-review, and lost disputes.
- **D. Gateway Downtime (5):**
  - `payment.downtime.started`, `payment.downtime.updated`, `payment.downtime.resolved`, `payment.downtime.scheduled`, `payment.downtime.cancelled`
- **E. Payment Health Monitoring (6):**
  - `health.payment_success_rate_decline.created`, `health.payment_success_rate_decline.updated`, `health.payment_success_rate_decline.resolved`
  - `health.payment_volume_decline.created`, `health.payment_volume_decline.updated`, `health.payment_volume_decline.resolved`

**Events Not Implemented:** None from the requested list. Unknown/unsupported events are safely recorded with `status='IGNORED'` and acknowledged with HTTP `200` without breaking webhook intake.

---

## 2. Database Changes (Applied Locally)

- **`payments.0005_paymentdispute_paymentgatewayevent_and_more`** (applied cleanly to PostgreSQL):
  - Extended `PaymentSettings`: `max_failed_attempts_alert` (default `3`).
  - Extended `RazorpayWebhookEvent` (reused existing model): `gateway_entity_id`, `retry_count`, `payload_snapshot` (allow-listed sanitized metadata only — never secrets/cards), indexed `status` & `received_at`, plus composite indexes `(event_type, received_at)`, `(status, received_at)`, `(razorpay_payment_id, received_at)`, `(razorpay_order_id, received_at)`.
  - Extended `RefundRequest`: `refund_speed`.
  - Created `PaymentDispute` (`payments_dispute`) with index `(status, action_required)`.
  - Created `PaymentGatewayEvent` (`payments_gatewayevent`) with index `(category, status)`.
  - Created `PaymentSecurityAlert` (`payments_securityalert`) with indexes `(status, severity)` and `(alert_type, created_at)`.
- **`notifications.0004_alter_notification_notification_type`** (applied cleanly to PostgreSQL):
  - Added `PAYMENT_DISPUTE`, `GATEWAY_DOWNTIME`, `PAYMENT_SECURITY` notification types.

---

## 3. Admin API Endpoints Added

Mounted under `/api/admin-portal/payments/` in [urls.py](file:///d:/Coding/projects/Bagui/Design%204/bengali-poster-store/backend/apps/payments/urls.py) and implemented in [monitoring_views.py](file:///d:/Coding/projects/Bagui/Design%204/bengali-poster-store/backend/apps/payments/monitoring_views.py) — all guarded by `IsMongoDBAdminAuthenticated`:

- `GET /api/admin-portal/payments/monitoring/` — Real PostgreSQL KPIs distinguishing `CAPTURED` vs `AUTHORIZED` vs `PENDING` vs `FAILED`, total refunded, success/failed rates, volume, downtime alerts, and recent webhook activity.
- `GET /api/admin-portal/payments/webhooks/` — Filterable (`event_type`, `status`, `payment_id`, `order_id`, `date_from`, `date_to`) paginated webhook log.
- `POST /api/admin-portal/payments/webhooks/<id>/retry/` — Safe idempotent retry for `FAILED` events using sanitized `payload_snapshot` (increments `retry_count`; blocks retrying `PROCESSED` events).
- `GET /api/admin-portal/payments/disputes/` & `PATCH /api/admin-portal/payments/disputes/<id>/` — Dispute list with filters + internal `admin_notes` only (never auto-submits evidence or alters Razorpay status).
- `GET /api/admin-portal/payments/security-alerts/` & `PATCH /api/admin-portal/payments/security-alerts/<id>/` — Filterable fraud/security alerts + `OPEN`/`INVESTIGATING`/`RESOLVED` status & notes (never auto-bans customers or cancels orders).
- `GET /api/admin-portal/payments/gateway-health/` — Active/scheduled/resolved downtime + active/historical health decline alerts from real webhooks only.

---

## 4. Admin Interface Changes

Created modular component [PaymentMonitoringTabs.jsx](file:///d:/Coding/projects/Bagui/Design%204/bengali-poster-store/admin-panel/src/components/PaymentMonitoringTabs.jsx) and wired 5 tabs into [PaymentManager.jsx](file:///d:/Coding/projects/Bagui/Design%204/bengali-poster-store/admin-panel/src/pages/PaymentManager.jsx) preserving the exact PeekPage admin theme:
1. **Monitoring** — Captured/Authorized/Pending/Failed/Volume/Refunded/Success%/Failed% KPIs, downtime alert banner, recent webhook table.
2. **Security Alerts** — Filters (status, severity, search), investigate modal with status & internal notes.
3. **Disputes** — Razorpay dispute ID, order/payment, amount, status, action-required badge, respond-by deadline, internal notes modal.
4. **Gateway Health** — Active/scheduled/resolved downtime & health decline panels with honest *"No Gateway Health Events Received"* empty state.
5. **Webhook Logs** — Filters (event type, status, payment ID, order ID, date range), retry counts, errors, and safe **Retry** button on `FAILED` events.

Also updated [paymentApi.js](file:///d:/Coding/projects/Bagui/Design%204/bengali-poster-store/admin-panel/src/services/paymentApi.js) and [serializers.py](file:///d:/Coding/projects/Bagui/Design%204/bengali-poster-store/backend/apps/payments/serializers.py) (`refund_speed`).

---

## 5. Security Improvements

- HMAC SHA256 raw-body signature verification via `RAZORPAY_WEBHOOK_SECRET`; invalid signatures create a `CRITICAL` `INVALID_WEBHOOK_SIGNATURE` security alert and deduplicated admin notification.
- `select_for_update()` locking on `RazorpayWebhookEvent` and `Order`/`PaymentTransaction`/`PaymentDispute`/`PaymentGatewayEvent` rows prevents race conditions and duplicate processing.
- Nested `transaction.atomic()` savepoints roll back partial writes on error while recording `FAILED` event status for retry.
- Amount (paise) and currency (`INR`) mismatch checks log `AMOUNT_MISMATCH` / `CURRENCY_MISMATCH` alerts and reject marking paid (`400`).
- Duplicate `razorpay_payment_id` across orders logs `DUPLICATE_PAYMENT_ID`; second captured payment on an already-paid order logs `DUPLICATE_PAYMENT_ATTEMPT`; unmatched orders log `UNMATCHED_ORDER_ID`.
- Sanitized `payload_snapshot` allow-list guarantees zero secrets, cards, or full PII blobs are persisted.
- Deduplicated admin notifications (`emit_unique_notification`) keyed by `(notification_type, webhook_event_id)`.

---

## 6. Automated Test Results

- **`manage.py check`:** **PASS** (`0` issues)
- **Full payment/webhook/monitoring/checkout suite** (`apps.payments.test_monitoring_webhooks`, `apps.orders.test_razorpay`, `apps.orders.test_selective_checkout`, `apps.payments.tests`): **36/36 PASS** (17.148s)
- **`admin-panel` Vite build:** **PASS** (1,697 modules in 1.20s)
- **`customer-frontend` Vite build:** **PASS** (2,190 modules in 760 ms)
- **New test coverage (`test_monitoring_webhooks.py`):**
  - Invalid signature → `400` + `INVALID_WEBHOOK_SIGNATURE` alert: **PASS**
  - Dispute lifecycle + notifications + terminal `WON` guard vs out-of-order `under_review`: **PASS**
  - Downtime & health events sync (`started`/`scheduled`/`resolved` + `success_rate`/`volume` decline): **PASS**
  - `refund.speed_changed` + unknown event safely `IGNORED`: **PASS**
  - `MULTIPLE_FAILED_ATTEMPTS` threshold alert + `UNMATCHED_ORDER_ID` alert: **PASS**
  - Admin permissions (`401`/`403`), monitoring KPIs, webhook filters, idempotent retry (and blocking retry of `PROCESSED`), alert & dispute `PATCH` workflows: **PASS**

---

## 7. Remaining Limitations & Deployment Notes

1. **Apply new migrations on VPS/staging:** Run `python manage.py migrate payments` (`0005`) and `python manage.py migrate notifications` (`0004`) during deployment.
2. **Razorpay Dashboard webhook subscriptions:** Enable the desired event list in Razorpay Dashboard pointing to `/api/payments/razorpay/webhook/` (dispute/downtime/health events only populate once Razorpay delivers them).
3. **Live Test Mode E2E:** All automated tests ran with mocked `razorpay.Client`; live Razorpay Test Mode webhook/refund delivery and browser click-through are **NOT TESTED** in this run.
4. **Admin Panel `eslint`:** Not installed locally in `admin-panel/package.json` (verified via production Vite build instead).
5. **Production checkout gate:** `CustomerOrderCreateView` still returns `503` when `APP_ENV == 'production'` until live checkout is enabled.
