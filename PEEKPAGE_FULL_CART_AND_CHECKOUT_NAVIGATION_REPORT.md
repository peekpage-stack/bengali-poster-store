# PeekPage – Full Cart & Checkout Navigation Report

**Date:** 2026-12-31  
**Workspace:** `d:\Coding\projects\Bagui\Design 4\bengali-poster-store\`

## 1. Required Navigation Flow

```
Bag Popup / Drawer (CartDrawer.jsx)
  → Proceed to Checkout
  → Dedicated Full Cart Page (/cart — Cart.jsx)
  → Proceed to Checkout (validates selection & starts selected checkout session)
  → Checkout Details Page (/checkout — Checkout.jsx, login-gated via /login?redirect=/checkout for guests)
  → Payment (Razorpay / COD)
  → Order Confirmation (/order-confirmation/:id — OrderConfirmation.jsx)
```

No duplicate Cart or Checkout components or routes were created; existing `CartDrawer.jsx`, `Cart.jsx`, `Checkout.jsx`, and `CartContext.jsx` were reused.

## 2. Root Cause Fixed

Previously in `customer-frontend/src/components/CartDrawer.jsx`, `handleCheckoutClick()` navigated directly to `/checkout` (or `/login?redirect=/checkout` for guests), bypassing `/cart` completely and without checking whether any cart item was selected.

## 3. Routes Verified (`customer-frontend/src/App.jsx`)

| Route | Component | Purpose |
| --- | --- | --- |
| `/cart` | `Cart.jsx` (lazy-loaded, `NoIndex`) | Dedicated full Cart/Bag page with item selection, MRP/bulk/coupon breakdown |
| `/checkout` | `Checkout.jsx` (lazy-loaded, `NoIndex`) | Dedicated Checkout details, expanded summary, shipping, payment & consent |
| `/order-confirmation/:id` | `OrderConfirmation.jsx` (`CustomerRoute`, `NoIndex`) | Post-order confirmation page |

## 4. Files Modified

1. **`customer-frontend/src/components/CartDrawer.jsx`**
   - Removed unused `useAuth` and `Lock` imports.
   - Destructured `selectedItems` and `selectedItemsCount` from `useCart()`.
   - Updated `handleCheckoutClick()` to validate `items.length > 0 && selectedItems.length > 0`, close the drawer, and **always** call `navigate('/cart')` for both guest and authenticated shoppers.
   - Never navigates directly to `/checkout`, never creates orders, never initiates Razorpay, and never removes cart items.
   - When `selectedItems.length === 0`, disables the `Proceed to Checkout` button, displays `"Please select at least one product to continue."`, and updates the secondary link to `"Review & Select Items in Full Cart"` (`<Link to="/cart">`) so users can always reach `/cart` to re-select items.
   - When items are selected, displays `Proceed to Checkout (<selectedItemsCount> Item/Items)`.

2. **`customer-frontend/src/pages/Cart.jsx`**
   - Imported `computeMrpDiscount` from `../utils/posterPricing`.
   - Added explicit per-item configured **`MRP ₹X`** (strikethrough), **`Y% OFF`** pill, and **`You Save ₹Z`** display (never inventing MRP; uses `item.originalPrice` for merchandise and `item.mrp` for unframed posters, preserving bulk-discount strikethrough `regularUnitPrice` when no higher MRP exists).
   - Added **`Bulk Discount (included)`** row in the Order Summary panel whenever `selectedBulkSavings > 0` so customers clearly see bulk savings without double-counting (matching `Checkout.jsx`).
   - Updated empty-selection alert and notice text to `"Please select at least one product to continue."`
   - Existing `Cart.jsx` features preserved: per-item checkboxes, `Select All` / `Deselect All` with indeterminate state, merchandise variant labels (no poster size dropdowns on merchandise), server-validated coupon form, double-click guard (`proceeding`), and `startSelectedCheckout()` before navigating to `/checkout` (or `/login?redirect=/checkout` for guests).

## 5. Cart Persistence & Pricing Validation

- **Persistence (`CartContext.jsx`):** Selected item IDs (`selectedCartItemIds`) persist in `sessionStorage` per scope (guest key vs authenticated `peekpage_cart_selection_user_<id>`). All cart items (selected and unselected), quantities, sizes, frame options, merchandise variants, and coupon codes survive navigation between `CartDrawer → /cart → /checkout → /cart` and page refreshes.
- **Unselected Items:** `startSelectedCheckout()` prepares the checkout session without clearing unselected items. `removeOrderedItems(submittedItems)` runs only after COD creation or verified Razorpay payment confirmation.
- **Server-Side Authority:** Visiting `/cart` refreshes live pricing via `refreshPricing({ includeCartItems: true, force: true })`. `Cart.jsx` and `Checkout.jsx` reuse `POST /api/orders/checkout/preview/` and `POST /api/orders/` so prices, MRP, bulk tiers, coupons, and shipping are always recalculated by Django.

## 6. Verification Results

- **Static Navigation Audit (`Select-String` on `CartDrawer.jsx`):**
  - Confirmed zero references to `/checkout`, `razorpay`, or `createOrder`.
  - Confirmed all checkout/cart navigation targets point to `/cart` (lines 139, 189, 567).
- **Customer Frontend Production Build:**
  - Command: `vite.cmd build` (with `VITE_RECAPTCHA_SITE_KEY="test-build-check-key"` for offline build verification).
  - Result: **PASSED** (`✓ 2193 modules transformed`, built in `625ms`, `Cart-CpCZsok7.js` = `24.47 kB`, `Checkout-CgqeZYeQ.js` = `49.51 kB`, `index-C7KOCV1h.js` = `240.28 kB`).
- **Backend Tests:** No backend files were modified for this task. (Prior session suites passed `62/62` on `--settings=config.test_sqlite_settings`.)

## 7. Remaining Manual / Host Checks

- Interactive end-to-end browser verification (clicking through `CartDrawer → /cart → /checkout → Razorpay/COD → /order-confirmation/:id`, back navigation, browser refresh, payment failure/retry, and confirming unselected items remain after checkout) was **not** executed in this sandbox because local servers and host PostgreSQL (`localhost:5432`) are not reachable here.
- Apply pending PostgreSQL migrations on the host machine before running live E2E tests.
