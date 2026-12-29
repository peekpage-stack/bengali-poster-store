# PeekPage – Payment Polling Audit Report

**Date:** 2026-12-30  
**Scope:** Complete repository-wide audit of `customer-frontend/`, `admin-panel/`, and `backend/` for recurring payment/order status checks.

---

## 1. Payment/Order Polling Locations Found & Removed

| File Path | Function / Hook | Endpoint Hit | Why Repeated | Action |
|---|---|---|---|---|
| `customer-frontend/src/pages/MyOrders.jsx:119` | `useEffect` (`setInterval`, 20s) | `GET /api/orders/my-orders/` | Near-real-time status sync | **REMOVED** (now fetch-on-mount + single tab-return `visibilitychange` + manual Retry button) |
| `customer-frontend/src/pages/OrderDetails.jsx:94` | `useEffect` (`setInterval`, 20s) | `GET /api/orders/my-orders/<id>/` | Near-real-time status sync | **REMOVED** (now fetch-on-mount + single tab-return `visibilitychange` + manual Refresh button) |
| `customer-frontend/src/pages/OrderTracking.jsx:109` | `useEffect` (`setInterval`, 20s) | `GET /api/orders/my-orders/<id>/` | Tracking status sync | **REMOVED** (now fetch-on-mount + single tab-return `visibilitychange` + manual Refresh button) |
| `customer-frontend/src/context/CartContext.jsx:535-557` | `useEffect` (`setInterval` 60s + `focus` + `visibilitychange`) | `GET /api/products/global-pricing/` & `/api/products/?ids=...` | Live catalog price sync | **SUPPRESSED during Razorpay modal** via `document.body.dataset.razorpayOpen === '1'` toggled in `startRazorpayCheckout.js` |

## 2. Verified Non-Payment Intervals (Intentionally Kept)

| File Path | Interval | Purpose |
|---|---|---|
| `customer-frontend/src/components/DynamicPromotionsAndNotices.jsx:40` | 1s | Local countdown clock (0 API calls) |
| `customer-frontend/src/components/Navbar.jsx:90` | 6s | Announcement ticker rotation (0 API calls) |
| `admin-panel/src/components/Header.jsx:26` | 30s | Admin unread notifications count |
| `admin-panel/src/components/InteractiveCaptcha.jsx:69` | 1s | Login CAPTCHA expiry timer (0 API calls) |
| `admin-panel/src/components/BackupRecoveryManager.jsx:383` | Active job | Backup job progress monitor |
| `admin-panel/src/pages/MonitoringDashboard.jsx:103` | 15s | Admin live website telemetry dashboard |

## 3. Backend Scheduled Tasks Audit
- Searched `backend/` for `celery`, `beat_schedule`, `apscheduler`, `cron`: **0 hits.**
- Confirmed **zero** backend periodic jobs polling Razorpay for pending orders.

## 4. Before-and-After Payment-Status Request Counts

| Scenario | Before | After |
|---|---|---|
| Open customer tab on `/my-orders`, `/my-orders/<id>`, or `/order-tracking/<id>` | **180 requests/hour** | **0 background requests/hour** |
| Customer on open Razorpay Checkout modal | Up to 1 catalog sync/min + focus bursts | **0 background requests** |
| Razorpay success callback | 1 verify POST | 1 verify POST (never treated as standalone proof; webhooks remain authoritative) |
| Delayed webhook on `/order-confirmation/<id>` | Static pending text | Pending state + manual **Refresh Payment Status** button (0 polling) |
