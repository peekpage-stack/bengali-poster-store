# PeekPage – Razorpay Webhook Event Configuration Guide

## Webhook Endpoint URL

Configure this URL in **Razorpay Dashboard → Account & Settings → Webhooks → Add New Webhook**:

- **Production:** `https://<your-production-domain>/api/payments/razorpay/webhook/`
- **Local Testing (Cloudflare Tunnel):** `https://<your-tunnel>.trycloudflare.com/api/payments/razorpay/webhook/`

## Secret Configuration

Set a strong random secret in Razorpay Dashboard and copy the **exact same value** to `backend/.env`:

```env
RAZORPAY_KEY_ID=rzp_test_xxxxxxxxxxxxx
RAZORPAY_KEY_SECRET=xxxxxxxxxxxxxxxxxxxxx
RAZORPAY_WEBHOOK_SECRET=your_random_webhook_secret
```

Never substitute `RAZORPAY_KEY_SECRET` for `RAZORPAY_WEBHOOK_SECRET`. Never commit `.env` to Git.

---

## Events to Enable in Razorpay Dashboard

### A. Payment Lifecycle (Required)
- `payment.authorized` — Records authorized state (does **not** mark order paid).
- `payment.captured` — Validates amount/currency and marks payment & order paid.
- `payment.failed` — Records failure reason and checks repeated-failure alert threshold.
- `order.paid` — Runs the same idempotent capture logic as `payment.captured`.

### B. Refund Lifecycle (Required)
- `refund.created` — Tracks newly initiated refunds (`PROCESSING`).
- `refund.processed` — Accumulates refunded paise idempotently (`PARTIALLY_REFUNDED` / `REFUNDED`).
- `refund.failed` — Marks refund `FAILED` and frees reserved balance for retry.
- `refund.speed_changed` — Records updated refund speed (`normal` / `instant`).

### C. Payment Disputes (Recommended)
- `payment.dispute.created`
- `payment.dispute.under_review`
- `payment.dispute.action_required`
- `payment.dispute.won`
- `payment.dispute.lost`
- `payment.dispute.closed`

### D. Gateway Downtime (Optional — Enable if available on your Razorpay account)
- `payment.downtime.started`
- `payment.downtime.updated`
- `payment.downtime.resolved`
- `payment.downtime.scheduled`
- `payment.downtime.cancelled`

### E. Payment Health Monitoring (Optional — Enable if available on your Razorpay account)
- `health.payment_success_rate_decline.created`
- `health.payment_success_rate_decline.updated`
- `health.payment_success_rate_decline.resolved`
- `health.payment_volume_decline.created`
- `health.payment_volume_decline.updated`
- `health.payment_volume_decline.resolved`

> **Note:** Availability of `payment.downtime.*` and `health.*` events varies by Razorpay account tier/plan. PeekPage handles all of them if delivered, and safely ignores unsupported/unenabled events with HTTP `200`.

## Security Notes
- Django exempts **only** `/api/payments/razorpay/webhook/` from CSRF and verifies raw-body HMAC SHA-256 via `X-Razorpay-Signature`.
- Events are deduplicated via `X-Razorpay-Event-Id` (or SHA-256 body hash fallback) locked with `select_for_update()`.
