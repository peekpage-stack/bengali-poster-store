# PeekPage API Documentation (Pricing Fix, Merchandise & Unified Homepage)

All endpoints follow PeekPage's existing conventions:
- Public routes: `AllowAny`, rate-limited via `TokenBucketThrottle`, `never_cache`
- Customer authenticated routes: JWT (`PasswordVersionJWTAuthentication`)
- Admin routes: MongoDB JWT (`IsMongoDBAdminAuthenticated`)
- **Security**: `cost_price` is NEVER returned in public storefront APIs.

---

## 1. Unified Pricing API

### `POST /api/pricing/calculate/`
Single source of truth for calculating poster or merchandise line prices (also available at `POST /api/products/calculate-price/` for backward compatibility).

**Poster Request:**
```json
{
  "product_type": "POSTER",
  "poster_id": 1,
  "size": "A4",
  "quantity": 5,
  "is_framed": true,
  "frame_type": "Standard Frame",
  "cart_size_quantity": 0,
  "custom_option_id": null,
  "collection_id": null
}
```

**Poster Response (200 OK):**
```json
{
  "poster_id": 1,
  "poster_title": "Standard Poster A",
  "size": "A4",
  "is_framed": true,
  "frame_type": "Standard Frame",
  "frame_price": "400.00",
  "frame_pricing_mode": "ADDITIONAL",
  "quantity": 5,
  "pricing_mode": "STANDARD",
  "pricing_source": "GLOBAL_PROFILE",
  "pricing_profile_id": 1,
  "pricing_profile_name": "Default Global",
  "global_group_quantity": 5,
  "regular_poster_unit_price": "199.00",
  "poster_unit_price": "139.00",
  "regular_unit_price": "599.00",
  "unit_price": "539.00",
  "regular_total": "2995.00",
  "poster_subtotal": "695.00",
  "frame_subtotal": "2000.00",
  "total_price": "2695.00",
  "savings": "300.00",
  "discount_percent": "10.02",
  "bulk_discount_applied": true,
  "applied_tier_label": "5–9 posters",
  "next_tier": { "min_quantity": 10, "tier_price": "119.00", "quantity_needed": 5 },
  "pricing_version": "pv-a1b2c3d4e5f6",
  "currency": "INR"
}
```

**Merchandise Request:**
```json
{
  "product_type": "MERCHANDISE",
  "merchandise_product_id": 3,
  "merchandise_variant_id": 11,
  "quantity": 2
}
```

### `GET /api/products/global-pricing/`
Returns the active default global pricing table plus `pricing_version` for cache invalidation.

### `GET /api/products/<id>/purchase-options/?collection=<slug_or_id>`
Returns resolved sizes (including `tiers`, `frame_price`, `framed_price`, `unframed_price`, `allow_framed`, `allow_unframed`), `custom_options`, `image_url`, `framed_image_url`, and `pricing_version`.

---

## 2. Unified Homepage API

### `GET /api/homepage/products/?limit=8`
Returns curated, capped discovery sections (`limit` between 4 and 16):
- `pricing_version`
- `featured_posters` (`product_type: "POSTER"`)
- `featured_merchandise` (`product_type: "MERCHANDISE"`)
- `new_arrivals` (mixed posters & merchandise sorted by `created_at`)
- `best_sellers` (backed by real `OrderItem` sales counts + admin flags)
- `popular_categories` (poster + merchandise categories with links)
- `featured_collections` (`product_type: "COLLECTION"`)
- `recommended_products` (balanced mix of posters & merchandise)

---

## 3. Public Merchandise APIs

| Method & Endpoint | Description |
|---|---|
| `GET /api/merchandise/categories/` | List active, non-archived categories (`?featured=true`, `?root_only=true`) |
| `GET /api/merchandise/categories/<slug>/` | Category detail with active child subcategories |
| `GET /api/merchandise/products/` | Paginated products. Filters: `category`, `search`, `featured`, `new_arrival`, `best_seller`, `promotional`, `ids`. Sorting: `display_order`, `newest`, `popular`, `price_asc`, `price_desc` |
| `GET /api/merchandise/products/<slug>/` | Product detail with gallery, active variants (no `cost_price`), and `related_products` |
| `POST /api/merchandise/calculate-price/` | Authoritative price & stock quote for merchandise + optional variant + quantity |

---

## 4. Admin Merchandise & Homepage APIs (`IsMongoDBAdminAuthenticated`)

| Method & Endpoint | Description |
|---|---|
| `GET/POST /api/admin-portal/merchandise/categories/` | List / create merchandise categories |
| `GET/PATCH/PUT/DELETE /api/admin-portal/merchandise/categories/<id>/` | Retrieve / edit / move to Recycle Bin |
| `GET/POST /api/admin-portal/merchandise/products/` | List / create merchandise products (multipart supported) |
| `GET/PATCH/PUT/DELETE /api/admin-portal/merchandise/products/<id>/` | Retrieve / edit / move to Recycle Bin |
| `POST /api/admin-portal/merchandise/products/<id>/images/` | Upload gallery image |
| `PATCH/DELETE /api/admin-portal/merchandise/products/<id>/images/<img_id>/` | Set primary / update alt / delete image |
| `GET/POST /api/admin-portal/merchandise/products/<id>/variants/` | List / create product variations |
| `PATCH/DELETE /api/admin-portal/merchandise/products/<id>/variants/<var_id>/` | Update / delete product variation |
| `POST /api/admin-portal/merchandise/products/<id>/stock/` | Atomic stock adjustment with `MerchandiseStockMovement` record |
| `GET/PATCH /api/admin-portal/merchandise/homepage-config/` | Control featured / new arrival / best seller / active / promotional / display order across Posters & Merchandise |

---

## 5. Mixed Cart Checkout (`POST /api/orders/checkout/preview/` & `POST /api/orders/checkout/`)

Accepts mixed `items[]` containing any combination of:
- Poster: `{ "product_type": "POSTER", "poster_id": 1, "size": "A4", "is_framed": true, "quantity": 2 }`
- Merchandise: `{ "product_type": "MERCHANDISE", "merchandise_product_id": 3, "merchandise_variant_id": 11, "quantity": 1 }`
- Collection Bundle: `{ "product_type": "COLLECTION", "bundle_collection_id": 2, "is_bundle": true, "size": "A4", "quantity": 1 }`

Response includes `product_subtotal`, `merchandise_subtotal`, `bundle_subtotal`, `regular_subtotal`, `bulk_savings`, `subtotal`, `discount`, `shipping_charge`, and authoritative `total_amount`.
