# PEEKPAGE — Cart Product Selection, Expanded Order Summary & Checkout Flow Report

**Project Root:** `d:\Coding\projects\Bagui\Design 4\bengali-poster-store\`  
**Architecture Preserved:** React (`customer-frontend/` & `admin-panel/`), Django + DRF (`backend/`), **PostgreSQL**, **Razorpay** + COD. Existing cart, pricing, coupon, shipping, consent, and checkout systems reused cleanly.

---

## 1. Existing Implementation Audit

PeekPage already implemented core selective-checkout infrastructure:
- **`Cart.jsx`:** Individual item checkboxes, `Select All` / `Deselect All` checkbox with indeterminate state (`selectAllRef.current.indeterminate`), unselected-item preservation notice, disabled checkout button when 0 selected, and `Proceed to Checkout (N Items)` label.
- **`CartContext.jsx`:** Account-isolated `selectedCartItemIds` persistence (`GUEST_CART_SELECTION_KEY` for guests, `peekpage_cart_selection_user_<id>` for authenticated users), `startSelectedCheckout()`, and `removeOrderedItems(submittedItems)` (only removes ordered items after COD creation or verified Razorpay payment — never clears unselected items or failed payments!).
- **`Checkout.jsx`:** Editable expanded Order Summary (quantity stepper, size/frame selectors, remove confirmation), live server-side preview (`POST /api/orders/checkout/preview/`), coupon apply/remove/replace, Razorpay + COD selection, exact Terms & Conditions consent wording (`EXACT_PURCHASE_CONSENT_TEXT`), and idempotency keys.

### Real Bugs & Gaps Found During Audit
1. **Poster options leaked onto Merchandise in Checkout:** `Checkout.jsx` rendered poster `Size` and `Unframed / With Frame` dropdowns for every non-bundle item (`!isBundle`), including **`MERCHANDISE`** items!
2. **Missing per-item MRP & product-type badges in Expanded Order Summary:** Line items didn't display `POSTER` / `MERCHANDISE` / `COLLECTION` badges, `MRP: ₹X` strikethrough, exact `% OFF`, or `Product savings`.
3. **Missing quick return links & double-click guard:** `Cart.jsx` lacked a `proceeding` double-click lock on `Proceed to Checkout`, and `Checkout.jsx` Order Summary header lacked `Back to Bag` / `Shop` links and an explicit note that unselected bag items remain saved.
4. **Bulk discount transparency:** `Checkout.jsx` billing summary did not explicitly show `Bulk Discount (included)` separately alongside `Total MRP` / `Product Discount` / `Subtotal` / `Coupon Discount` / `Shipping` / `Total Discount` / `Final Payable`.

---

## 2. Files Modified

- `customer-frontend/src/pages/Cart.jsx`
  - Added `proceeding` double-click guard on `Proceed to Checkout`.
  - Passes `{ state: { expandSummary: true } }` to `/checkout` for smooth handoff to the expanded summary.
- `customer-frontend/src/pages/Checkout.jsx`
  - Strictly hid poster `Size` and `Unframed / With Frame` selectors on `MERCHANDISE` items (`!isBundle && !isMerch`).
  - Displayed `POSTER` / `MERCHANDISE` / `COLLECTION` type badges, merchandise variant labels, per-item `MRP` strikethrough + exact `% OFF` pill + `Product savings`, and bulk savings without double-counting.
  - Added `Expanded Order Summary` header showing selected item count, unselected-item reassurance, `Back to Bag`, and `Shop` links.
  - Expanded summary max height (`max-h-[520px]`) and showed `Bulk Discount (included)` alongside `Total MRP`, `Product Discount`, `Subtotal`, `Coupon Discount`, `Shipping`, `Total Discount`, `Final Payable`, and `You Saved ₹X on this order!`.

---

## 3. Backend & API Changes

**None required for this phase.** Verified existing backend endpoints already enforce:
- `POST /api/orders/checkout/preview/` — Recomputes `total_mrp`, `product_discount`, `bulk_savings`, `subtotal`, `discount` (coupon on eligible selling-price subtotal only), `shipping_charge`, `total_savings`, and `total_amount` strictly in Django using `Decimal`.
- `POST /api/orders/` — Authenticated (`IsAuthenticated`), accepts only product IDs / variants / quantities (never trusts frontend prices or totals), locks inventory & coupons with `select_for_update()`, enforces per-user `unique_order_idempotency_key_per_user`, and records immutable `OrderTermsAcceptance` consent snapshot.

---

## 4. Database Changes

**None required.** No schema changes or manual SQL queries needed.

---

## 5. Order Creation & Cart Cleanup Behavior

- Only **selected** items are sent in `items` to `POST /api/orders/checkout/preview/` and `POST /api/orders/`.
- **Unselected** items remain untouched in the customer's Bag before, during, and after checkout.
- **COD orders:** `removeOrderedItems(submittedItems)` runs only after `201 Created` succeeds.
- **Razorpay orders:** `removeOrderedItems(submittedItems)` runs only after server signature verification returns `paid` or `already_paid` (never prematurely on payment failure, cancellation, or retry).
- **Bulk discounts:** Calculated by Django strictly across the qualifying items in the selected checkout payload (unselected items never inflate checkout bulk tiers).
- **Coupons:** Validated strictly against eligible selected items via `calculate_checkout()`.

---

## 6. Security Checks Verified

- Customers cannot submit another customer's cart/order (strict `IsAuthenticated` + `user=request.user` scoping).
- Frontend totals, discounts, and coupons are never trusted; `expected_total != quote['total_amount']` returns conflict with fresh server quote.
- Double-clicks are prevented on both `Proceed to Checkout` (`proceeding` state) and `Place Order` (frontend `isSubmitting` + backend `idempotency_key`).
- Consent wording (`EXACT_PURCHASE_CONSENT_TEXT`) and server timestamp are stored immutably on every order.

---

## 7. Test & Build Results

- **`customer-frontend` production build (`vite build`):** **PASSED** (`0` errors).
- **Backend regression suite** (verified in preceding run covering pricing, MRP, coupons, mixed carts, Razorpay webhooks, idempotency, unified API, and wishlist): **`62/62` passed (`1.189s`)**.

---

## 8. Known Issues / Host Verification

- Live browser walkthrough testing of checkbox selection persistence across page refresh, mobile/desktop sticky summary layout, and Razorpay modal retry flows could not run inside the offline sandbox; verify these directly once your local Django + React servers are running.
