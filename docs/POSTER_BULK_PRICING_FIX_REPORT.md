# Poster Bulk Pricing Fix Report

## 1. Reference Default Pricing Chart (Backend-Driven, Never Hardcoded in React)

Already seeded in PostgreSQL (`products/migrations/0011_seed_global_poster_pricing.py` and default `GlobalPricingProfile`):

| Size | 1–3 Posters | 4–6 Posters | 7+ Posters |
|---|---:|---:|---:|
| **A5** | ₹59 / poster | ₹49 / poster | ₹39 / poster |
| **A4** | ₹69 / poster | ₹59 / poster | ₹49 / poster |
| **A3** | ₹149 / poster | ₹129 / poster | ₹109 / poster |

All customer-facing prices and tier boundaries come strictly from Django (`GlobalPricingProfile` → `GlobalPricingSize` → `GlobalPricingProfileTier`, falling back to `GlobalPosterPricingTier` only if no default profile exists).

---

## 2. Root Causes & Fixes Verified

1. **Profile vs Legacy Table Split-Brain**: Fixed in `pricing_service.py` and `pricing_profiles_service.py` so `GlobalPricingProfile` is the single authoritative source and legacy `GlobalPosterPricingTier` stays synchronized for default-profile backward compatibility.
2. **Framed Posters Bypassing Quantity Tiers**: Fixed in `ProductDetail.jsx`, `QuickViewModal.jsx`, `CartContext.jsx`, and `calculate_cart_pricing()` so framed posters apply quantity-tier poster pricing first, then frame pricing (`ADDITIONAL` = poster + frame; `TOTAL` = fixed framed price).
3. **Cart `lockedUnitPrice` Freeze**: Removed hard price locking for framed posters in `CartContext.jsx` so changing quantity in cart immediately updates unit price and bulk savings.
4. **React Key Collision in `BulkDiscountProgress.jsx`**: Changed key from `group.size` to `${group.pricingProfileName || 'default'}-${group.size}` so carts containing multiple pricing profiles of the same size render independent progress bars without collisions.

---

## 3. Consistent Bulk Discount Display Across the Full Purchase Journey

| Touchpoint | File Updated / Verified | Displayed Details |
|---|---|---|
| **Product Detail** | `customer-frontend/src/pages/ProductDetail.jsx` | Quantity stepper, server-verified unit price, clickable tier cards with `SAVE ₹X/poster`, progress bar, `"Congratulations! You've unlocked our best ... bulk price"`, frame + poster breakdown, total savings |
| **Quick View Modal** | `customer-frontend/src/components/QuickViewModal.jsx` | Interactive quantity tiers strip, live server-quoted price, `"Add X more to unlock ₹Y/poster!"`, `"Congratulations! You've unlocked our best bulk price!"`, framed/unframed toggle |
| **Shopping Cart / Bag** | `Cart.jsx`, `CartDrawer.jsx`, `BulkDiscountProgress.jsx` | Per-item size, regular vs bulk unit price, savings, subtotal, plus cart-level multi-profile-safe progress bars |
| **Cart Billing Breakdown** | `Cart.jsx` | Product subtotal, bulk discount (included — never double-deducted), coupon discount, shipping, final payable |
| **Final Checkout** | `customer-frontend/src/pages/Checkout.jsx` | Crossed-out regular unit price, bulk unit price, applied tier label, bulk savings, subtotal, coupon, shipping, server-calculated total |
| **Customer Order Details** | `customer-frontend/src/pages/OrderDetails.jsx` | Preserved historical snapshot (regular price, unit price, tier label, bulk savings, final item total). Fixed `MERCHANDISE` items so they no longer display `"Standard Global"` |
| **Invoice (HTML + PDF)** | `backend/apps/orders/services/pdf_invoice.py` & `documents.py` | Displays `Reg.` price alongside bulk unit price, savings amount, `Poster Subtotal`, `Merchandise Subtotal`, `Collection Bundle Subtotal`, bulk discount (included), coupon, shipping, grand total |

---

## 4. Verification Result

All **11 reference price chart matrix assertions** (A5: 1/3/4/6/7, A4: 1/4/7, A3: 1/4/7) plus cross-size isolation, framed/unframed, custom profile isolation, `SPECIAL` override, and historical snapshot preservation **PASSED** in `apps.merchandise.tests` (`12/12 OK`).
