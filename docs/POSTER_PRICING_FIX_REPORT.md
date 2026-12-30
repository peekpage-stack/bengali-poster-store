# PeekPage Poster Pricing Fix Report

## 1. Root Causes Identified

Inspection of the full pricing pipeline (`models.py`, `pricing_profiles_service.py`, `pricing_service.py`, `views.py`, `extended_views.py`, `serializers.py`, `GlobalPricingModal.jsx`, `posterPricing.js`, `ProductDetail.jsx`, `QuickViewModal.jsx`, `CartContext.jsx`, and `orders/services/pricing.py`) uncovered **7 concrete root causes** explaining why the admin panel appeared to work while the customer frontend displayed stale or incorrect prices:

1. **Split-Brain Between `GlobalPricingProfile` and Legacy `GlobalPosterPricingTier`**:
   - The admin panel (`GlobalPricingModal.jsx`) saves edits (base prices, frame prices, custom sizes, and quantity tiers) to `GlobalPricingProfile`, `GlobalPricingSize`, and `GlobalPricingProfileTier`.
   - The customer pricing engine (`pricing_service.py`) read **only** the legacy `GlobalPosterPricingTier` table.
   - Edits to non-default profiles were never synced to `GlobalPosterPricingTier`, and sizes without explicit tiers were skipped during sync.
2. **Non-Default Profiles Were Ignored and Wrongly Pooled**:
   - `calculate_cart_pricing()` pooled all `STANDARD` posters of the same size together regardless of `poster.pricing_profile`. Posters on different profiles could either receive the wrong profile's tiers or contaminate each other's quantity discounts.
3. **Framed Posters Bypassed Quantity Tiers on Frontend & Quick View**:
   - `ProductDetail.jsx` treated `isFramed === true` as a hard price override (`hasBackendOverride`), ignoring quantity changes, backend quotes, savings, and next-tier hints.
   - `QuickViewModal.jsx` similarly skipped live backend quotes when framed.
4. **Cart Froze `lockedUnitPrice` for Framed Items**:
   - `CartContext.jsx`'s `evaluateItemsWithOverrides()` froze framed items at `lockedUnitPrice`, preventing recalculation when customers incremented or decremented quantities in the cart.
5. **Hardcoded `A5 / A4 / A3` Restriction in `calculate_cart_pricing()`**:
   - Custom sizes added via `GlobalPricingSize` were rejected by `calculate_cart_pricing()` despite being supported in the admin modal.
6. **Missing Pricing Version & Cache Invalidation**:
   - There was no authoritative `pricing_version` token returned by public pricing endpoints or bumped on profile updates, custom option edits, or product assignments.
7. **Security Issue — `cost_price` Exposed in Public Poster API**:
   - `PosterSerializer` exposed `cost_price` in public storefront endpoints.

---

## 2. Changes Made

### Backend
- **`backend/apps/products/pricing_version.py`** *(new)*: Centralized `get_pricing_version()` and `bump_pricing_version()` combining cache invalidation with a DB timestamp signature across all pricing tables (safe across multi-worker deployments).
- **`backend/apps/products/pricing_profiles_service.py`**:
  - Added `get_profile_tiers_by_size(profile)` reading directly from `GlobalPricingProfile` → `GlobalPricingSize` → `GlobalPricingProfileTier`.
  - Fixed `_sync_legacy_global_tiers_from_default()` so base price changes also sync when tiers are empty.
  - Called `bump_pricing_version()` on profile create, update, and duplicate.
  - Enriched `build_poster_purchase_options()` with `tiers`, `bulk_discount_enabled`, `image_url`, `framed_image_url`, `pricing_mode`, and `pricing_version`.
  - Enriched `resolve_single_line_price()` with `poster_unit_price` and `frame_pricing_mode`.
- **`backend/apps/products/pricing_service.py`**:
  - Made `_load_global_tiers_by_size()` read from the default active `GlobalPricingProfile` first (with legacy `GlobalPosterPricingTier` fallback).
  - Updated `update_global_pricing_table()` to also sync the default `GlobalPricingProfile` and bump `pricing_version`.
  - Upgraded `serialize_size_pricings()` to use each poster's **assigned** `GlobalPricingProfile`.
  - Upgraded `calculate_cart_pricing()` to:
    - Pool eligible `STANDARD` posters strictly by `(effective_profile_id, size)`.
    - Support all enabled custom sizes (not just `A5/A4/A3`).
    - Support both unframed and framed posters (`ADDITIONAL`: `poster_tier_price + frame_price`; `TOTAL`: `frame_price`).
    - Return full breakdown (`poster_unit_price`, `frame_price`, `frame_pricing_mode`, `poster_subtotal`, `frame_subtotal`, `savings`, `pricing_profile_id`, `pricing_profile_name`, `pricing_version`).
  - Upgraded `calculate_poster_price()` to accept `is_framed`, `frame_type`, `custom_option_id`, `collection_id`, `collection_option_name`.
  - Bumped `pricing_version` in `sync_poster_pricing()` and `bulk_update_poster_pricing()`.
- **`backend/apps/products/views.py` & `extended_views.py`**:
  - Mounted unified **`POST /api/pricing/calculate/`** (and upgraded `POST /api/products/calculate-price/`).
  - Added `pricing_version` to `GET /api/products/global-pricing/`.
  - Bumped `pricing_version` on profile delete and product assignment.
- **`backend/apps/products/serializers.py`**:
  - Stripped `cost_price` in `PosterSerializer.to_representation()` whenever not in admin context.
- **`backend/apps/orders/services/pricing.py`**:
  - Passed framed & custom-size poster lines through `calculate_cart_pricing()` so checkout uses the exact same pricing engine as the product page.
  - Preserved full immutable pricing snapshots on `OrderItem`.

### Customer Frontend
- **`customer-frontend/src/utils/posterPricing.js`**:
  - Added profile-aware pooling (`${pricingProfileId}:${sizeId}`), framed/unframed calculation (`ADDITIONAL` vs `TOTAL`), and strict exclusion of `MERCHANDISE`/`BUNDLE` items from poster pools.
- **`customer-frontend/src/services/api.js`**:
  - Passed `is_framed`, `frame_type`, `custom_option_id`, `collection_id`, `collection_option_name` to `productsApi.calculatePrice()`.
  - Added `pricingApi.calculate(payload)` targeting `POST /api/pricing/calculate/`.
- **`customer-frontend/src/context/CartContext.jsx`**:
  - Tracked `pricingVersion` and invalidated/refreshed immediately on version changes.
  - Stopped freezing `lockedUnitPrice` on framed posters so quantity updates recalculate live.
  - Scoped `getStandardCartQtyForSize()` by `profileId`.
- **`customer-frontend/src/pages/ProductDetail.jsx`**:
  - Always requests authoritative server-side quotes for both framed and unframed selections (debounced 120ms).
  - Displays transparent breakdown: quantity, poster unit price & subtotal, frame charge & subtotal (when framed), genuine quantity savings (only when > 0), final calculated total, and explicit error banner if a quote fails.
- **`customer-frontend/src/components/QuickViewModal.jsx`**:
  - Added debounced backend price quote fetching for both framed and unframed posters with live savings display.

---

## 3. Pricing Priority Order (Preserved & Unified)

1. Valid Collection Context override (when accessed/purchased through an active collection)
2. Active Product-Specific Custom Pricing Option (`custom_option_id`)
3. Product-Specific `SPECIAL` Fixed Override (or per-size `PosterSizePricing` frame override)
4. Assigned Active `GlobalPricingProfile` (`GlobalPricingSize` + `GlobalPricingProfileTier`)
5. Default Active `GlobalPricingProfile`
6. Legacy `GlobalPosterPricingTier` / `Poster.base_price` fallback

---

## 4. Verification Summary

- `python manage.py check`: **0 issues**
- Dynamic poster pricing automated tests (`apps.merchandise.tests.DynamicPosterPricingEngineTests` + `test_total_frame_pricing_mode_and_historical_snapshot_preservation`): **ALL PASSED**
  - Quantity tier updates (qty 1 / 2 / 5 / 10)
  - Framed poster (`ADDITIONAL` mode): tier discount + frame charge
  - Framed poster (`TOTAL` mode): fixed package price
  - Profile isolation & non-default profile update bumping `pricing_version`
  - `SPECIAL` product override ignores global tiers
  - Historical `OrderItem` snapshot remains unchanged after admin updates pricing profile
  - Public API hides `cost_price`
- `customer-frontend` production Vite build: **PASSED (739ms)**
- `admin-panel` production Vite build: **PASSED (1.22s)**
