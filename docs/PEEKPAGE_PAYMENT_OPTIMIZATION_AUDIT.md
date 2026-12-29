# PeekPage – Payment Optimization Audit

**Audit Date:** 2026-12-30  
**Reference Reports Reviewed:** `PEEKPAGE_PAYMENT_AND_ORDERS_IMPLEMENTATION_REPORT.md`, `PAYMENT_INTEGRATION_AUDIT_REPORT.md`

---

## 1. Current Architecture & Findings Matrix

| Area | Current Status | Finding | Planned Improvement |
|---|---|---|---|
| Razorpay Order Creation | NEEDS IMPROVEMENT | Always calls `client.order.create(...)` on retry, creating duplicate Razorpay orders for the same pending PeekPage order | Reuse existing eligible `CREATED`/`PENDING` `razorpay_order_id` when amount matches |
| Payment Verification | WORKING | Server-side HMAC SHA256 using DB `razorpay_order_id`, checks capture status (`authorized` vs `captured`) & amount mismatch | Add structured `error_ref` logging & duplicate-click protection on frontend |
| Webhook Processing | NEEDS IMPROVEMENT | Handles 7 events with `X-Razorpay-Event-Id` idempotency, but `payment.failed`/`authorized` guards and `error_ref` logging can be tightened | Enforce strict forward-only state precedence and log error reference IDs |
| Admin Payment Dashboard | SLOW | Executes **~11 separate SQL queries** (9 separate `PaymentTransaction` aggregates + 2 `RefundRequest` counts) | Collapse into **2 conditional-aggregate SQL queries** (`filter=Q(...)`) |
| Admin Payment List | WORKING | Uses `select_related('order__user')`, `prefetch_related('refund_requests')`, server-side pagination/filters/sorting | Verify query count & preserve fast execution |
| Customer Payment History API | NEEDS IMPROVEMENT | Returns ALL rows unpaginated with no summary KPIs, no search, no status/method/date filters, no sort, and no rich order/item/refund snapshot | Add server-side pagination, filtering, sorting, summary KPIs, and rich detail serialization |
| Customer Payment History UI | NEEDS IMPROVEMENT | Currently embedded as a small sidebar card inside `Account.jsx` — hard to discover, lacks KPIs, timeline, filters, receipt printing, and Retry Payment | Create dedicated `/payment-history` page, sleek Activity Timeline, KPIs, filters, printable Non-GST Payment Receipt, link from `Account.jsx`, `MyOrders.jsx`, and `OrderDetails.jsx` |
| My Orders / Order Details Link | NEEDS IMPROVEMENT | Shows payment badges and Retry Payment, but lacks direct link to `/payment-history` / Payment Details view | Add direct **View Payment Details** link & polished Payment Info panel |
| Admin Sidebar Scrollbar | BROKEN | `Sidebar.jsx` renders 19 navigation items inside `<nav className="flex-1 space-y-1 px-3">` with **no `overflow-y: auto` / `min-h-0`**, clipping bottom links (`Settings`, `Activity Logs`, `My Profile`, `Sign out`) on shorter viewports | Fixed `h-[100dvh] flex flex-col overflow-hidden` shell, pinned header/footer, independent `overflow-y-auto overscroll-contain` nav list with subtle matching scrollbar |
| Live Razorpay Test Mode | CONFIGURATION REQUIRED | Automated tests use mocked `razorpay.Client`; live Test Mode smoke test + Dashboard webhook registration remain manual | Document clearly in final report |

---

## 2. Baseline Measurements (Before Optimization)
- `GET /api/admin-portal/payments/dashboard/`: **measured via `CaptureQueriesContext` (collapsed in Phase 2 to 2 SQL queries).**
- `GET /api/orders/payments/`: unpaginated full table scan per customer without summary KPIs or query filters.
- `Admin Sidebar`: 19 links with no vertical scrollbar container.
- `CustomerPaymentHistory.jsx`: tucked inside right `<aside>` of `Account.jsx` below Saved Addresses (low discoverability).
