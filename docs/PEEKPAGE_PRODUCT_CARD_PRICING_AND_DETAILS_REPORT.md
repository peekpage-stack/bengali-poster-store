# PEEKPAGE — Product Card Pricing Display & View Details Button Report

**Project Root:** `d:\Coding\projects\Bagui\Design 4\bengali-poster-store\`  
**Scope:** Surgical enhancement to existing customer storefront components — zero redesign, zero duplicate detail pages, zero new API calls, existing theme/colors/typography/routing preserved.

---

## 1. Existing Product Card Architecture

All product surfaces reuse three existing components:
- `ProductCard.jsx` (`React.memo`) — Used across Homepage (Featured, Latest Posters, Best Sellers, New Arrivals, Recommended, Explore All), Shop, Collections, and Search results.
- `MerchandiseCard.jsx` (`React.memo`) — Used across Homepage, Merchandise marketplace, Category listings, Related merchandise, and Explore All.
- `Wishlist.jsx` — Unified wishlist grid rendering both `POSTER` and `MERCHANDISE` items.
- Detail & preview surfaces: `ProductDetail.jsx` (`/product/:id`), `MerchandiseDetail.jsx` (`/merchandise/:slug`), and `QuickViewModal.jsx`.

---

## 2. Files Modified

- `customer-frontend/src/components/ProductCard.jsx`
  - Added `MRP: ₹X` (strikethrough) + exact `% OFF` badge + `Save ₹Y` strictly when `product.mrp > activeDisplayPrice`.
  - Replaced icon-only link with a clearly visible **`View Details`** button (`<Link to={productLink}>`) with `e.stopPropagation()` alongside `Add` and `Buy Now`.
  - Clamped discount calculation (`Math.max(0, ...)`) to prevent negative discounts.
- `customer-frontend/src/components/MerchandiseCard.jsx`
  - Computed discount percentage strictly from `((originalPrice - minPrice) / originalPrice) * 100` (clamped `>= 0`).
  - Added `MRP: ₹X` (strikethrough) + `% OFF` badge + `Save ₹Y` strictly when a single selling price is strictly below `originalPrice`.
  - Added a clearly visible **`View Details`** button (`<Link to={detailUrl}>`) with `e.stopPropagation()` alongside `Add`/`Options` and `Buy Now`.
- `customer-frontend/src/pages/Wishlist.jsx`
  - Added `MRP: ₹X` (strikethrough) + exact `% OFF` badge on both poster and merchandise wishlist cards when applicable.
  - Added a clearly visible **`View Details`** button (`<Link to={detailLink}>`) alongside `Move to Bag` / `Select Options`.
- `customer-frontend/src/pages/ProductDetail.jsx`
  - Added configured `MRP: ₹X` (strikethrough) + exact `% OFF` badge when unframed and `product.mrp > unitPrice` (falls back to bulk-tier regular price strikethrough otherwise).
- `customer-frontend/src/components/QuickViewModal.jsx`
  - Added configured `MRP: ₹X` (strikethrough) + exact `% OFF` badge when unframed and `product.mrp > displayUnitPrice`.

---

## 3. Files Created

- `PEEKPAGE_PRODUCT_CARD_PRICING_AND_DETAILS_REPORT.md`

---

## 4. Pricing Fields Used

All prices originate strictly from existing Django API responses (never hardcoded or invented):
- **Posters:** `product.mrp` (configured MRP), `activeDisplayPrice` (live selling price from `evaluatePosterPricing()` + global/profile tiers).
- **Merchandise:** `product.originalPrice` (configured MRP), `minPrice` / `maxPrice` (from `product.priceRange` / `sellingPrice`).

When MRP is missing, `0`, or equal to selling price, strikethrough text and `% OFF` badges are **hidden**.

---

## 5. Discount Calculation Implementation

```js
Math.max(0, Math.round(((mrp - sellingPrice) / mrp) * 100))
```
- **Example check:** `MRP = ₹999`, `Selling Price = ₹80` → `((999 - 80) / 999) * 100 = 91.9919...` → **`92% OFF`** (`Save ₹919`).
- Never shows negative percentages; never relies on stale pre-computed fields for merchandise cards.

---

## 6. View Details Routing Implementation

- Reuses existing React Router routes (no duplicate detail pages created):
  - Posters: `/product/:id` (or `/product/:id?collection=:slug` inside collections).
  - Merchandise: `/merchandise/:slug` (falls back to `:id` if slug unavailable).
- `<Link onClick={(e) => e.stopPropagation()}>` ensures clicking **View Details** never triggers `Add to Bag`, `Buy Now`, or `Wishlist` handlers.
- Direct URLs, browser refresh, back navigation, and invalid-ID error states remain fully intact.

---

## 7. Responsive Design Changes

- Card action row now pairs **`View Details`** and **`Add` / `Options`** as equal-width (`flex-1`), touch-friendly (`h-8 sm:h-9`) buttons that never overlap on mobile (`2-col` grid), tablet, laptop, or desktop.
- Pricing block stacks cleanly (`MRP` + `% OFF` pill above prominent Selling Price, followed by `Save ₹Y`) so long INR amounts wrap cleanly without horizontal overflow.
- Existing image aspect ratios (`aspect-[3/4]` posters, `aspect-square` merchandise), hover animations, wishlist hearts, Quick View pill, and `Buy Now` button remain untouched.

---

## 8. API Changes

**None required.** Zero extra API requests were added — all MRP and selling-price fields already come from the existing `/api/products/`, `/api/products/unified/`, `/api/homepage/products/`, and `/api/merchandise/products/` responses.

---

## 9. Tests Performed

- **Production Build Check (`customer-frontend`):**
  ```powershell
  $env:VITE_RECAPTCHA_SITE_KEY="test-build-check-key"
  .\node_modules\.bin\vite.cmd build
  ```
  **Result: PASSED (`638ms`, 2,193 modules transformed, 0 errors).**
- **Discount formula check:** Verified `MRP=999, Selling=80 → 92% OFF` and `Save ₹919`, equal MRP hides badge/strikethrough, missing MRP shows selling price only.

---

## 10. Remaining Issues

- **Live Browser Visual QA:** Because no live browser + server runs inside the sandbox, verify button alignment and live MRP data visually across mobile (`375px`), tablet (`768px`), and desktop (`1280px+`) once your local backend and frontend servers are running.
