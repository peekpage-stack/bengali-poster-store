# Pricing Profile Synchronization Report

## 1. Authoritative Hierarchy

1. Valid active **Collection Context** override (only when browsed/purchased inside that collection)
2. Active **Product-Specific Custom Pricing Option** (`custom_option_id`)
3. **Product-Specific Override** (`SPECIAL` mode fixed price or per-size `PosterSizePricing` frame override)
4. Assigned active **`GlobalPricingProfile`** (`GlobalPricingSize` + `GlobalPricingProfileTier`)
5. Default active **`GlobalPricingProfile`**
6. Legacy `GlobalPosterPricingTier` / `Poster.base_price` fallback

## 2. Profile Isolation Guarantee

- `calculate_cart_pricing()` groups eligible `STANDARD` posters strictly by **`(effective_profile_id, size)`**.
- Two posters assigned to different profiles (e.g., Default Global vs Premium Art Profile) **never** mix into the same quantity pool or receive each other's prices.
- Mixed poster sizes (`A5`, `A4`, `A3`) **never** cross-pool into each other's quantity tiers.
- Merchandise products **never** enter poster bulk pools.

## 3. Real-Time Synchronization & Versioning

- `backend/apps/products/pricing_version.py` maintains a cache-invalidated + DB-timestamp-backed `pricing_version` token (`pv-<12-hex>`).
- Every admin write (`create_pricing_profile`, `update_pricing_profile`, `duplicate_pricing_profile`, profile delete, product assignment, `update_global_pricing_table`, `sync_poster_pricing`, `bulk_update_poster_pricing`) immediately bumps `pricing_version`.
- `GET /api/products/global-pricing/` and `GET /api/products/<id>/purchase-options/` return `pricing_version`, which `CartContext.jsx` tracks and uses to refresh cart items & bump `priceRevision` whenever admin changes pricing.

## 4. Historical Order Snapshots

Each `OrderItem` stores an immutable snapshot at checkout: `pricing_profile_id`, `pricing_profile_name`, `pricing_source`, `pricing_mode`, `regular_unit_price`, `price`, `frame_price`, `applied_tier_label`, `applied_tier_min_qty`, `applied_tier_max_qty`, `discount_amount`, and `total_price`. Editing a pricing profile later does not alter historical orders or invoices.
