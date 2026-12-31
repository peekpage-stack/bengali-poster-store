# PEEKPAGE — Product MRP, Selling Price, Discount Calculation & Coupon System Integration Report

**Project Root:** `d:\Coding\projects\Bagui\Design 4\bengali-poster-store\`  
**Architecture Preserved:** React + Vite (`customer-frontend/` & `admin-panel/`), Django + DRF (`backend/`), **PostgreSQL** (primary DB), **MongoDB** (admin login only — untouched), **Razorpay** + COD checkout.

---

## 1. Existing Pricing Architecture

- Posters use `Poster.mrp`, `Poster.base_price`, `GlobalPricingProfile` / `GlobalPricingSize` / `GlobalPricingProfileTier`, `PosterSizePricing`, and `calculate_cart_pricing()` (`backend/apps/products/pricing_service.py` + `pricing_profiles_service.py`).
- Merchandise uses `MerchandiseProduct.original_price`, `selling_price`, `MerchandiseProductVariant`, and `resolve_merchandise_price()` (`backend/apps/merchandise/services.py`) — strictly independent of poster bulk pricing.
- Checkout & order totals are computed centrally in `backend/apps/orders/services/pricing.py` (`calculate_checkout` + `quote_response`).

---

## 2. Existing Coupon Architecture

- Managed via `apps.promotions.models.Coupon` & `CouponUsage`.
- Admin CRUD endpoints under `/api/admin-portal/coupons/` (`CouponListView`, `CouponDetailView`, `CouponToggleActiveView`, `CouponUsageListView`).
- Customer checkout preview & validation via `POST /api/orders/checkout/preview/` and order placement via `POST /api/orders/`.

---

## 3. Root Cause of Coupon Failures

1. **Hardcoded `10%` in Customer Cart (`CartContext.jsx`):**
   - `const couponDiscountPercent = coupon ? 10 : 0;` blindly showed `10% OFF` for any string typed in Cart without calling Django, breaking `FIXED`, `FREE_SHIPPING`, non-10% percentages, expired/inactive codes, min-order limits, max-discount caps, and product/category restrictions.
2. **Missing Merchandise & Rule Eligibility (`promotions.Coupon` + `pricing.py`):**
   - `Coupon` lacked `description`, `product_type_scope`, `applicable_merchandise`, `applicable_merchandise_categories`, `min_quantity`, and `first_order_only`.
   - `calculate_checkout()` skipped all `MERCHANDISE` items whenever product/category restrictions existed and checked only legacy `poster.category_fk_id` instead of M2M `poster.categories`.
3. **Concurrent Redemption Race Condition (`orders/views.py`):**
   - Order creation incremented `coupon.usage_count` in Python inside a silent `try/except: pass` with no `select_for_update()` lock and no atomic `F('usage_count') + 1` update.
4. **Missing True MRP Snapshot Breakdown:**
   - `Order` & `OrderItem` did not store `total_mrp`, `product_discount_amount`, `total_savings`, `mrp_unit_price`, or `mrp_subtotal`.

---

## 4. Files Modified

### Backend
- `backend/apps/promotions/models.py` — Extended `Coupon` with `description`, `product_type_scope`, `applicable_merchandise`, `applicable_merchandise_categories`, `min_quantity`, `first_order_only`.
- `backend/apps/promotions/serializers.py` — Exposed and validated all new fields and M2M IDs (`merchandise_ids`, `merchandise_category_ids`).
- `backend/apps/promotions/views.py` — Added `prefetch_related` for merchandise M2M relations.
- `backend/apps/orders/models.py` — Added `total_mrp`, `product_discount_amount`, `total_savings` to `Order`; `mrp_unit_price`, `mrp_subtotal` to `OrderItem`.
- `backend/apps/orders/services/pricing.py` — Added true MRP calculation (`mrp_unit_price`, `mrp_subtotal`, `total_mrp`, `product_discount`, `total_savings`), merchandise + M2M category + `min_quantity` + `first_order_only` coupon eligibility, and strict selling-price-subtotal coupon calculation.
- `backend/apps/orders/views.py` — Persisted all MRP/savings snapshots on `Order` & `OrderItem`; replaced non-atomic coupon increment with `select_for_update()`, re-validation under lock, and atomic `F('usage_count') + 1`.
- `backend/apps/orders/serializers.py` — Exposed MRP & savings snapshot fields in `AdminOrderItemSerializer`, `CustomerOrderItemSerializer`, `AdminOrderDetailSerializer.pricing_breakdown`, and `CustomerOrderSerializer`.

### Admin Panel
- `admin-panel/src/services/couponApi.js` — Extended `getCatalogOptions()` to fetch active merchandise products and categories.
- `admin-panel/src/components/CouponModal.jsx` — Added controls for `description`, `product_type_scope`, `min_quantity`, `first_order_only`, `Eligible Merchandise Categories`, and `Eligible Merchandise Products` (existing admin theme preserved).

### Customer Frontend
- `customer-frontend/src/context/CartContext.jsx` — Removed hardcoded `10%` coupon math; integrated server-validated `applyCoupon()` / auto-revalidation via `ordersApi.previewCheckout()`, guest-safe notice (no fake discount before login), and genuine `selectedMrpTotal`, `selectedProductDiscount`, `selectedTotalSavings`.
- `customer-frontend/src/pages/Cart.jsx` — Added async server-validated coupon controls and transparent **Total MRP → Product Discount → Subtotal → Coupon Discount → Shipping → Final Payable → You Save** summary.
- `customer-frontend/src/pages/Checkout.jsx` — Upgraded billing summary to show exact **Total MRP**, **Product Discount**, **Subtotal (after product discounts)**, **Coupon Code & Coupon Discount**, **Shipping Charges**, **Total Discount**, **Final Payable Amount**, and **You Saved ₹X on this order!** banner.
- `customer-frontend/src/components/ProductCard.jsx` — Added labelled `MRP ₹X` strikethrough + `Save ₹Y (Z% OFF)` badge strictly when `MRP > sellingPrice`.
- `customer-frontend/src/components/MerchandiseCard.jsx` — Added labelled `MRP ₹X` strikethrough + `You Save ₹Y (Z% OFF)` strictly when `originalPrice > minPrice`.

---

## 5. Files Created

- `backend/apps/promotions/migrations/0003_coupon_applicable_merchandise_and_more.py`
- `backend/apps/orders/migrations/0020_order_product_discount_amount_order_total_mrp_and_more.py`
- `backend/apps/orders/test_mrp_and_coupons.py`
- `PEEKPAGE_PRICING_AND_COUPON_INTEGRATION_REPORT.md`

---

## 6. Pricing Calculation Logic

For each item (Decimal arithmetic, `ROUND_HALF_UP`):
- **Poster (`unframed`):** `mrp_unit_price = poster.mrp` if valid (`> unit_price` and `>= regular_unit_price`), else `regular_unit_price` if `> unit_price`, else `unit_price`. **Never invented or inflated.**
- **Merchandise:** `mrp_unit_price = variant/product original_price` if `> unit_price`, else `unit_price`.
- **Line MRP Subtotal:** `mrp_unit_price × quantity`.
- **Order Totals:**
  - `total_mrp = sum(line.mrp_subtotal)`
  - `subtotal = sum(line.subtotal)` (selling price after bulk/product discounts)
  - `product_discount = max(0.00, total_mrp - subtotal)`
  - `total_savings = product_discount + coupon_discount`
  - `total_amount = max(0.00, subtotal - coupon_discount) + shipping_charge + tax_amount`

---

## 7. Coupon Calculation Logic

Applied strictly to the **eligible selling-price subtotal** (never MRP, never shipping unless `FREE_SHIPPING`):
1. Active status (`is_active=True`).
2. Date window (`start_date <= now <= expiry_date`).
3. Total usage limit (`usage_count < usage_limit`).
4. First-order-only check (no prior non-cancelled orders).
5. Per-customer limit (`CouponUsage` excluding cancelled orders).
6. Scope (`ALL` | `POSTER` | `MERCHANDISE`) + poster product/category (including M2M `categories`) + merchandise product/category eligibility.
7. Minimum eligible quantity (`min_quantity`).
8. Minimum order amount (`subtotal >= min_order_amount`).
9. Discount calculation (`PERCENTAGE` / `FIXED` capped by `max_discount_amount` and `eligible_subtotal`, or `FREE_SHIPPING`).

---

## 8. Database Migrations

Additive, non-destructive Django migrations (zero dropped tables or modified historical records):
- `promotions.0003_coupon_applicable_merchandise_and_more`
- `orders.0020_order_product_discount_amount_order_total_mrp_and_more`

Run on host connected to PostgreSQL:
```powershell
cd "d:\Coding\projects\Bagui\Design 4\bengali-poster-store\backend"
.\.venv\Scripts\python.exe manage.py migrate promotions orders
```

---

## 9. SQL Queries (Manual Execution)

**None required.** Django migrations handle all schema additions safely.

---

## 10. API Endpoints Reused & Extended

- `GET/POST/PATCH/DELETE /api/admin-portal/coupons/` (extended payload & read serializer)
- `POST /api/orders/checkout/preview/` (returns `total_mrp`, `product_discount`, `total_savings`, `eligible_subtotal`, `is_free_shipping`, `coupon_discount_type`, and per-item `mrp_unit_price`, `mrp_subtotal`, `product_discount`)
- `POST /api/orders/` (revalidates & locks coupon atomically; persists full pricing & MRP snapshot)

---

## 11. Order Pricing Snapshot Implementation

Stored at checkout on:
- `Order`: `total_mrp`, `product_discount_amount`, `discount_amount` (coupon), `total_savings`, `coupon_code`, `shipping_charge`, `total_amount`.
- `OrderItem`: `mrp_unit_price`, `mrp_subtotal`, `regular_unit_price`, `price`, `discount_amount`, `total_price`.

Historical orders retain exact checkout figures even if the admin later modifies product MRPs or selling prices (verified by automated test).

---

## 12. Automated Test & Build Results

- **`apps.orders.test_mrp_and_coupons`:** **`7/7` passed (`0.221s`)**
  - Mixed poster + merchandise MRP/selling/coupon breakdown on selling subtotal only (explicit ₹69 shipping verified).
  - Equal MRP does not fabricate discounts.
  - `FIXED`, `max_discount_amount`, and `FREE_SHIPPING` coupons.
  - Invalid, inactive, expired, not-started, `min_order_amount`, `min_quantity`, and `first_order_only` rejections.
  - `MERCHANDISE` scope, M2M poster category restrictions, merchandise category rejection.
  - `usage_limit` and `per_customer_limit`.
  - Historical order MRP snapshot immutability after admin price/MRP hike.
- **Combined Regression Suite** (`test_dashboard_and_webhook_fixes`, `test_razorpay`, `apps.merchandise.tests`): **`45/45` passed** (total **`52/52` passed**).
- **`customer-frontend` Vite build:** **PASSED (`815ms`, 0 errors)**.
- **`admin-panel` Vite build:** **PASSED (`2.99s`, 0 errors)**.

---

## 13. Remaining Issues / Host Steps

- Run `manage.py migrate promotions orders` on your live PostgreSQL host (sandbox cannot connect to `localhost:5432`).
- Existing `CouponManager` list table remains backward compatible; newly added fields appear immediately in the create/edit coupon modal.
