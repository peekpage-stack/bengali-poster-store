# PeekPage – Buy Now & Selective Cart Checkout Final Audit Report

**Date:** 2026-12-30  
**Scope:** End-to-end technical, security, consistency, and UI/UX audit of **Buy Now** and **Selective Cart Checkout** across `customer-frontend/` (React + Vite), `backend/` (Django 5.2 + DRF + PostgreSQL), and Razorpay payment integration.  
**Unchanged by scope:** `admin-panel/` theme and code, MongoDB admin authentication architecture, existing Razorpay integration design, and database schema (0 new migrations).

---

## 1. Initial Implementation Audit

The initial implementation reused PeekPage's existing server-side pricing, order creation, and Razorpay endpoints with isolated `sessionStorage`-backed `checkoutSession` (Buy Now) and `selectedCartItemIds` (Selective Cart Checkout) state inside `CartContext.jsx`.

A line-by-line audit across frontend state transitions, checkout recovery, Razorpay retry/dismiss flows, variant/size updates, stock limits, and backend idempotency uncovered **9 real bugs/edge cases** (5 high/critical, 4 medium/minor), all fixed in this round.

---

## 2. Bugs Discovered & 3. Bugs Fixed

| # | Severity | Area | Bug Discovered | Fix Applied |
|---|---|---|---|---|
| 1 | **Critical** | `Checkout.jsx` (Order Completion) | Clearing `buyNowSession` / calling `removeOrderedItems` synchronously before the 950 ms truck confirmation `setTimeout` flashed *"Your Bag is Empty"* / *"No Items Selected"* behind the overlay. | Added `if (truckStage === 'confirmed' && items.length === 0)` guard rendering `<OrderTruckOverlay>` smoothly through navigation. |
| 2 | **Critical** | `Checkout.jsx` (Razorpay Cancel/Retry & Recovery) | After a failed/cancelled Razorpay payment, refreshing `/checkout` triggered `recoverOrder(attemptKey)` which cleared the cart/Buy Now session and redirected to `/order-confirmation/<id>` even though payment was unpaid. Retrying after editing details could also collide with the previous attempt key. | Updated `recoverOrder` to only clear cart/Buy Now and redirect for `COD`, `PAID`, `CAPTURED`, or `AUTHORIZED` orders. Added `pendingRazorpayOrder` state + `retrySignature` so same-details retries reopen Razorpay on the **same DB order** (zero duplicates), while edited details safely mint a new idempotency key. |
| 3 | **High** | `CartContext.jsx` (Buy Now Live Sync) | `refreshPricing()` updated `items` (main cart) from `productsApi.getByIds`, but never synced `checkoutSession.items` in Buy Now mode (leaving displayed stock/title/image/pricing flags stale if admin updated a product while user was on `/checkout`). | Extended `refreshPricing()` to collect Buy Now product IDs and run a shared `syncItemList()` updater over both `items` and `checkoutSession.items` via `checkoutSessionRef`. |
| 4 | **High** | `CartContext.jsx` (Variant Size Change) | `applyItemSizeUpdate()` recalculated unframed pricing when switching poster size (e.g., A4 → A3) while preserving a stale `lockedUnitPrice` from the previous size on framed/custom/collection items. | Reset `lockedUnitPrice: null` inside `applyItemSizeUpdate()` so stale unit prices never carry across size changes (Checkout immediately refreshes exact backend price via `previewCheckout`). |
| 5 | **High** | `CartContext.jsx` (Client Stock Cap) | `addToCart()` when merging into an existing cart line, `updateQuantity()`, and `updateBuyNowQuantity()` did not clamp quantities to known product `stock` on the client. | Clamped merged and updated quantities against finite positive `item.stock` (matching server-side enforcement). |
| 6 | **Medium** | `Checkout.jsx` (Snapshot Matching) | `getOrderedCartSnapshot()` matched poster ID, size, and frame ID, but did not compare `isFramed` or `collectionId` when duplicate variants existed (e.g. framed selected + unframed unselected). | Added `Boolean(candidate.isFramed) === Boolean(line.is_framed)` and `Number(candidate.collectionId || 0) === Number(line.collection_id || 0)` checks. |
| 7 | **Medium** | `Checkout.jsx` (Misleading Payment Copy) | Step 3 left-column info box still displayed outdated pre-Razorpay copy (*"No payment method is connected in this stage. This creates an unpaid order request only."*). | Updated wording to accurately describe live Prepaid (Razorpay) and COD payment options. |
| 8 | **Medium** | `backend/apps/orders/views.py` (Idempotency Fingerprint) | `fingerprint_data` did not explicitly include the normalized `payment_method` field. | Added `'payment_method': selected_payment_method` to `fingerprint_data` so switching `COD` ↔ `RAZORPAY` with the same `Idempotency-Key` deterministically returns `409 Conflict` (`idempotency_key_reused`). |
| 9 | **Low** | `CartContext.jsx` (Re-render / Effect Hygiene) | Identity-hydration `useEffect` depended on `[authLoading, identity, items, coupon]`, causing unnecessary effect runs on every cart/coupon change. | Switched effect to read `itemsRef.current` and `couponRef.current` and depend solely on `[authLoading, identity]`. |

---

## 4. Files Modified

- [customerStorage.js](file:///d:/Coding/projects/Bagui/Design%204/bengali-poster-store/customer-frontend/src/utils/customerStorage.js) — Scoped selection and checkout session storage keys.
- [CartContext.jsx](file:///d:/Coding/projects/Bagui/Design%204/bengali-poster-store/customer-frontend/src/context/CartContext.jsx) — Fixed Bugs #3, #4, #5, #9; Buy Now isolation and selective cart helpers.
- [ProductCard.jsx](file:///d:/Coding/projects/Bagui/Design%204/bengali-poster-store/customer-frontend/src/components/ProductCard.jsx) — Buy Now button with stock and double-click guards (from initial implementation).
- [QuickViewModal.jsx](file:///d:/Coding/projects/Bagui/Design%204/bengali-poster-store/customer-frontend/src/components/QuickViewModal.jsx) — Quantity picker and Buy Now button (from initial implementation).
- [ProductDetail.jsx](file:///d:/Coding/projects/Bagui/Design%204/bengali-poster-store/customer-frontend/src/pages/ProductDetail.jsx) — Shared `buildPurchaseOptions()` and Buy Now button (from initial implementation).
- [Cart.jsx](file:///d:/Coding/projects/Bagui/Design%204/bengali-poster-store/customer-frontend/src/pages/Cart.jsx) — Select All / Deselect All, item checkboxes, separated totals, and `Proceed to Checkout (X Items)` (from initial implementation).
- [Checkout.jsx](file:///d:/Coding/projects/Bagui/Design%204/bengali-poster-store/customer-frontend/src/pages/Checkout.jsx) — Fixed Bugs #1, #2, #6, #7; wired `isBuyNowMode`, `selectedItems`, and separate idempotency keys.
- [views.py](file:///d:/Coding/projects/Bagui/Design%204/bengali-poster-store/backend/apps/orders/views.py) — Fixed Bug #8 (`payment_method` added to checkout fingerprint).
- [test_selective_checkout.py](file:///d:/Coding/projects/Bagui/Design%204/bengali-poster-store/backend/apps/orders/test_selective_checkout.py) — Expanded to 8 comprehensive backend security & checkout audit tests (including Collection Bundle Buy Now).
- [CollectionBundleCard.jsx](file:///d:/Coding/projects/Bagui/Design%204/bengali-poster-store/customer-frontend/src/components/CollectionBundleCard.jsx) — Added `Buy Now` button reusing shared `startBundleBuyNow` (covers Home Page Featured Collections & Shop Page bundles).
- [CollectionDetail.jsx](file:///d:/Coding/projects/Bagui/Design%204/bengali-poster-store/customer-frontend/src/pages/CollectionDetail.jsx) — Added quantity pickers and `Buy Now` buttons to both `CollectionPurchaseCard` (individual collection posters) and `BundlePurchaseBox` (complete bundle), and passed `collectionId`/`collectionName` into `QuickViewModal`.
- [QuickViewModal.jsx](file:///d:/Coding/projects/Bagui/Design%204/bengali-poster-store/customer-frontend/src/components/QuickViewModal.jsx) — Added `collectionId`/`collectionName` support so Quick View opened inside Collections fetches and submits collection-specific pricing for both `Add to Bag` and `Buy Now`.

---

## 5. APIs Inspected or Modified

| Endpoint | Status | Audit Finding |
|---|---|---|
| `POST /api/orders/checkout/preview/` | Inspected (unchanged) | Requires authentication (`IsAuthenticated`), throttled (`CheckoutUserThrottle`), computes prices/bulk discounts/coupons/shipping strictly from PostgreSQL, rejects invalid quantities/variants/coupons/missing products/OOS stock. |
| `POST /api/orders/checkout/` | Modified (`views.py` fingerprint) | Atomic transaction with `select_for_update(of=('self',))` sorted by `pk` (deadlock-safe), owner-scoped `saved_address_id`, strict `expected_total == quote['total_amount']` (`409` on mismatch), `Idempotency-Key` replay/conflict handling (now explicitly fingerprinting `payment_method`). |
| `GET /api/orders/checkout/recover/` | Inspected (unchanged) | Strictly scoped to `user=request.user` and valid `Idempotency-Key` header. |
| `POST /api/payments/razorpay/create-order/` | Inspected (unchanged) | Owner-scoped (`user=request.user`), ignores client-supplied `amount`, converts DB `total_amount` to paise, reuses eligible pending Razorpay order to avoid duplicates. |
| `POST /api/payments/razorpay/verify/` | Inspected (unchanged) | Uses `order.razorpay_order_id` from PostgreSQL (ignores spoofed IDs), verifies HMAC signature, checks fetched gateway capture status and amount match before marking `PAID`. |
| `POST /api/payments/razorpay/webhook/` | Inspected (unchanged) | CSRF-exempt only on webhook endpoint, rejects missing/invalid `RAZORPAY_WEBHOOK_SECRET` signatures, idempotent event processing. |

---

## 6. Database Changes

- **Schema changes / migrations:** **None required.** All existing PostgreSQL tables and relationships remain unchanged and clean. Existing customer orders and records were preserved.

---

## 7. Razorpay Verification & 8. Security Testing Results

All backend security and payment tests were executed against Django's PostgreSQL test database with `razorpay.Client` mocked:

| Verification Check | Status | Notes |
|---|---|---|
| Unauthenticated checkout preview & create rejected (`401`/`403`) | **PASS** | `test_unauthenticated_checkout_requires_login` |
| Selective subset checkout orders only selected poster & leaves unselected stock untouched | **PASS** | `test_selective_subset_checkout_only_orders_and_deducts_selected_item` |
| Spoofed `expected_total` rejected (`409 Conflict`) | **PASS** | `test_selective_subset_checkout_only_orders_and_deducts_selected_item` |
| Server-side coupon (`BENGAL10`) & shipping calculation; invalid coupon rejected (`400`) | **PASS** | `test_coupon_and_shipping_calculated_server_side_for_subset` |
| Zero / negative quantities rejected (`400`) | **PASS** | `test_invalid_variants_quantities_stock_and_product_ids_rejected` |
| Out-of-stock poster rejected (`409`) | **PASS** | `test_invalid_variants_quantities_stock_and_product_ids_rejected` |
| Non-existent `poster_id` rejected (`404`) | **PASS** | `test_invalid_variants_quantities_stock_and_product_ids_rejected` |
| Unsupported `mat_type` variant rejected (`400`) | **PASS** | `test_invalid_variants_quantities_stock_and_product_ids_rejected` |
| Cross-user `saved_address_id`, `recoverOrder`, and Razorpay order creation blocked (`404`) | **PASS** | `test_customer_authorization_and_saved_address_isolation` |
| Duplicate checkout request returns `200 idempotent_replay=True` (no duplicate order / double stock deduction) | **PASS** | `test_idempotency_prevents_duplicate_orders_and_blocks_payment_method_swap` |
| Reusing `Idempotency-Key` with switched `COD` ↔ `RAZORPAY` returns `409` | **PASS** | `test_idempotency_prevents_duplicate_orders_and_blocks_payment_method_swap` |
| Buy Now Razorpay locks DB amount in paise (ignores spoofed `amount`) & reuses pending order | **PASS** | `test_buy_now_razorpay_locks_amount_verifies_signature_and_rejects_bad_signature` |
| Invalid Razorpay signature rejected (`400`) & order remains `PENDING` | **PASS** | `test_buy_now_razorpay_locks_amount_verifies_signature_and_rejects_bad_signature` |
| Valid Razorpay signature + captured status marks order `PAID` | **PASS** | `test_buy_now_razorpay_locks_amount_verifies_signature_and_rejects_bad_signature` |
| Existing Razorpay & payment suite (`apps.orders.test_razorpay`, `apps.payments.tests`) | **PASS** | 16/16 passed (includes refund auth, webhook signature & missing-secret handling, payment settings audit log). |
| Collection bundle Buy Now locks server price, deducts only bundle posters, leaves unrelated stock untouched, & locks Razorpay paise | **PASS** | `test_collection_bundle_buy_now_locks_price_and_isolates_unrelated_stock` |

---

## 9. Frontend Responsiveness & UI/UX Audit

Code inspection confirmed responsive Tailwind layout classes across mobile (`<640px`), tablet (`sm`/`md`), and desktop (`lg`):
- `ProductCard.jsx`: full-width compact `Buy Now` button cleanly positioned beneath the price + `Add` row with disabled/loading states.
- `QuickViewModal.jsx`: stacked mobile / 2-column desktop layout with quantity stepper, `Add to Bag`, wishlist button, and full-width `Buy Now` button.
- `ProductDetail.jsx`: `Buy Now` spans full width cleanly below the quantity + `Add to Bag` + wishlist/share row.
- `Cart.jsx`: Select All bar wraps cleanly on narrow viewports; mobile cards display an inline label beside each checkbox (`Selected for checkout` / `Excluded (stays in cart)`).
- `Checkout.jsx`: Express Buy Now and partial-selection notices wrap cleanly with `flex-wrap`.
- `CollectionBundleCard.jsx`: Full-width `Buy Now` button sits cleanly below the `View Details` / `Add Bundle` 2-column row.
- `CollectionDetail.jsx`: `CollectionPurchaseCard` includes inline size, Unframed/Framed toggle, quantity stepper, and a 2-column `Add to Cart` / `Buy Now` button pair. `BundlePurchaseBox` includes size, framing, quantity stepper, `Add Bundle to Bag`, and `Buy Now · ₹X`.

| UI / Interactive Browser Check | Status | Notes |
|---|---|---|
| Live mobile/tablet/desktop visual rendering in Chrome | **NOT TESTED** | No live browser automation run in this pass. |
| Interactive click-through of Buy Now (Homepage/Shop/QuickView/Detail) & login redirect | **NOT TESTED** | Code paths verified via static audit; manual browser smoke test recommended. |
| Interactive click-through of Collections cards, Bundle box & Collection Quick View Buy Now | **NOT TESTED** | Code paths verified via static audit; manual browser smoke test recommended. |
| Interactive Cart checkbox toggle, Select All, refresh persistence, and Razorpay Test Mode modal | **NOT TESTED** | Code paths verified via static audit; manual browser smoke test recommended. |
| Customer frontend production Vite build (`npx.cmd vite build`) | **PASS** | Built 2,190 modules cleanly in 853 ms (after Collections Buy Now update). |
| ESLint on Collections Buy Now files (`CollectionBundleCard.jsx`, `CollectionDetail.jsx`, `QuickViewModal.jsx`, `CartContext.jsx`) | **PASS (1 pre-existing error)** | `CollectionBundleCard.jsx`, `CollectionDetail.jsx`, and `QuickViewModal.jsx` returned **0 errors / 0 warnings**; only the pre-existing `useCart` export lint error remains in `CartContext.jsx`. |

---

## 10. Automated Test Results Summary

- **`manage.py check`:** **PASS** (`System check identified no issues (0 silenced)`).
- **`manage.py test apps.orders.test_selective_checkout` (post-Collections update):** **PASS** (**8/8 tests passed** in 3.137s).
- **`manage.py test apps.orders.test_selective_checkout apps.orders.test_razorpay apps.payments.tests`:** **PASS** (**23/23 tests passed** in 13.997s before the 1 additional Collections test; combined total **24/24** unique passing backend tests).
- **`customer-frontend` Vite build** (`$env:VITE_RECAPTCHA_SITE_KEY="test-key-for-local-build-check"; npx.cmd vite build`): **PASS** (built in 853 ms).
- **`customer-frontend` ESLint** (all modified files including Collections components): **0 new errors**, **2 pre-existing errors** (noted below).

---

## 12. Collections Section Buy Now Update (Follow-Up)

Inspected every Collections component in `customer-frontend/`:
- **`Collections.jsx`** (`/collections` archive index): Navigation cards linking into `/collections/:id` (no direct purchase buttons).
- **`CollectionBundleCard.jsx`** (Home Page Featured Collections & Shop Page bundled Collections): Added **Buy Now** reusing shared `startBundleBuyNow` helper (extracted from `addBundleToCart` via shared `buildNormalizedBundleItem` + `commitBuyNowSession`).
- **`CollectionDetail.jsx` → `CollectionPurchaseCard`**: Added quantity stepper and **Buy Now** button reusing shared `startBuyNow` with inline size, framing, quantity, and collection-specific pricing overrides.
- **`CollectionDetail.jsx` → `BundlePurchaseBox`**: Added quantity stepper and **Buy Now · ₹X** button reusing shared `startBundleBuyNow` with inline size, framing, and quantity selection.
- **`QuickViewModal.jsx`**: Fixed a subtle collection pricing gap by passing `collectionId` and `collectionName` from `CollectionDetail.jsx` into `QuickViewModal` so `productsApi.getPurchaseOptions(product.id, effectiveCollectionId)` and `startBuyNow` / `addToCart` use authoritative collection pricing.

---

## 11. Remaining Known Issues & Deployment Notes

1. **Intentional production safety gate (`backend/apps/orders/views.py` line 153):** `CustomerOrderCreateView` returns `503` when `settings.APP_ENV == 'production'`. Kept intact as previously configured — remove only when ready to go live after final Razorpay Live Mode verification.
2. **Pre-existing ESLint errors (unrelated to Buy Now / Selective Checkout):**
   - `customer-frontend/src/context/CartContext.jsx:1289` (`react-refresh/only-export-components` on `useCart`).
   - `customer-frontend/src/pages/ProductDetail.jsx:80` (`react-hooks/set-state-in-effect` on `setLoading(true)`).
3. **Product/category-restricted coupons with bundles (`pricing.py`):** Bundle lines reference `first_poster.id` during restricted-coupon eligibility checks; review if you ever create coupons targeting specific single posters alongside bundles.
4. **Live browser & Razorpay Test Mode smoke test:** Perform a manual end-to-end walkthrough in Chrome (guest Buy Now → login redirect → Checkout → Razorpay Test Mode cancel/retry/success, and Cart partial selection → COD/Razorpay → verify unselected items stay intact) before production launch.
5. **`payment.fetch` fallback (`razorpay_views.py`):** If Razorpay's `payment.fetch()` API experiences a transient outage during `verify_razorpay_payment`, verification relies on the HMAC signature (still bound to the server-created `order.razorpay_order_id` and DB amount) and subsequent webhook reconciliation.
6. **Sitemap build script:** `npm run build` in `customer-frontend` runs `generate-sitemap.mjs` (which requires a live backend API + `VITE_SITE_URL`); offline bundling was verified with `npx.cmd vite build`.
