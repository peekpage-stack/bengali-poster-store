# PeekPage – Razorpay Security & Refund Verification Report

**Date:** 2026-12-30  
**Scope:** Automated security, idempotency, refund concurrency/balance, dispute, health, reconciliation, and authorization verification.

---

## 1. Security Controls Verified

| Control | Mechanism | Status |
|---|---|---|
| Webhook signature validation | Raw UTF-8 body HMAC SHA-256 via `RAZORPAY_WEBHOOK_SECRET` | **PASS** (rejects missing secret `503` & invalid sig `400` + logs `INVALID_WEBHOOK_SIGNATURE` alert) |
| Event deduplication | `RazorpayWebhookEvent.event_id` unique + `select_for_update()` | **PASS** (`duplicate_ignored`, no double-counting) |
| Amount & currency checks | Exact integer paise vs PostgreSQL `Order.total_amount`, currency `INR` | **PASS** (`400`, logs `AMOUNT_MISMATCH` / `CURRENCY_MISMATCH`, never marks paid) |
| Duplicate payment / unmatched order detection | Checks other orders sharing `razorpay_payment_id` and missing `razorpay_order_id` | **PASS** (logs `DUPLICATE_PAYMENT_ID` / `DUPLICATE_PAYMENT_ATTEMPT` / `UNMATCHED_ORDER_ID`) |
| `payment.authorized` guard | Records `AUTHORIZED` without marking `PAID` | **PASS** |
| Late `payment.failed` guard | Cannot downgrade `PAID`/`CAPTURED`/`REFUNDED` order | **PASS** (logs `UNEXPECTED_STATUS_TRANSITION`) |
| Captured payment refund fix | Accepts `SUCCESS`, `CAPTURED`, `PARTIALLY_REFUNDED`; rejects `AUTHORIZED`/`CREATED`/`FAILED`/`REFUNDED` | **PASS** (integer paise math + in-flight `PROCESSING` reservation) |
| Partial refund accumulation | `refund.processed` adds `refund_amount_paise` once per unique `refund_id` | **PASS** (`₹100 + ₹400 = ₹500 → REFUNDED`) |
| Out-of-order dispute & refund guards | Terminal dispute states (`WON`/`LOST`/`CLOSED`) preserved; `refund.processed` before `refund.created` safe | **PASS** |
| Admin authorization | All monitoring/webhook/dispute/security/health/reconcile/refund endpoints enforce `IsMongoDBAdminAuthenticated` | **PASS** (`401`/`403` when unauthenticated) |
| Secret hygiene | Sanitized allow-list `payload_snapshot`; no secrets/cards stored or logged | **PASS** |
| Manual reconciliation safety | Defaults to `apply_safe_fixes=False` read-only report; logs admin & timestamp | **PASS** |

## 2. Not Tested Live (Requires Staging / Test Mode Credentials)
- Live browser DevTools Network tab capture while sitting on Razorpay Checkout modal (**NOT TESTED**).
- Real Razorpay Test Mode refund API call & live webhook delivery over Cloudflare Tunnel / VPS (**NOT TESTED** — all automated tests used mocked `razorpay.Client`).
- Concurrent multi-thread PostgreSQL refund stress test (**NOT TESTED**; concurrency guarded by `PaymentTransaction.objects.select_for_update()` + `RefundRequest.objects.select_for_update()` inside `transaction.atomic()`).
