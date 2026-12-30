# PeekPage Merchandise Marketplace Implementation Report

## 1. Architecture Summary

A dedicated Django app **`apps.merchandise`** was created alongside `apps.products` so merchandise logic and pricing remain completely isolated from poster-specific global pricing profiles and quantity tiers.

PostgreSQL stores all merchandise data; MongoDB remains exclusively responsible for admin authentication and audit logging (unchanged).

---

## 2. Database Models (`backend/apps/merchandise/models.py`)

| Table | Purpose | Key Features |
|---|---|---|
| `merchandise_category` | Hierarchical merchandise categories | Unique `slug`, self-FK `parent`, `image`, `description`, `display_order`, `is_active`, `is_archived` (recycle bin), `is_featured`, `seo_title`, `seo_description` |
| `merchandise_product` | Merchandise catalog items | Unique `slug` & `sku`, FK `category` + M2M `categories`, `selling_price`, `original_price`, **admin-only** `cost_price`, `stock_quantity`, `low_stock_threshold`, `has_variants`, `variant_options_schema` (JSON), `badges`, homepage flags (`is_featured`, `is_new_arrival`, `is_best_seller`, `is_promotional`), `display_order`, SEO metadata |
| `merchandise_product_image` | Multi-image product gallery | `image`, `alt_text`, `is_primary`, `display_order` |
| `merchandise_product_variant` | Flexible per-product variations | Unique nullable `sku`, `options` JSON (e.g. `{"Size":"L","Colour":"Black"}`), optional `price`/`original_price`/`cost_price` overrides, `stock_quantity`, `is_active`, optional variant `image` |
| `merchandise_stock_movement` | Inventory audit trail | Tracks `SALE`, `RESTOCK`, `ADJUSTMENT`, `RETURN`, `CANCEL_RESTORE` with `running_balance` and `order` FK |

---

## 3. Merchandise Pricing & Validation (`backend/apps/merchandise/services.py`)

- Completely independent of poster quantity tiers and global pricing profiles.
- Variant price overrides `product.selling_price` when explicitly set (> 0); otherwise falls back to `product.selling_price`.
- Discounts & savings are computed and shown **only** when `original_price > unit_price`.
- Validates active/non-archived status, valid variant ownership, and live stock before adding or checking out.
- Never exposes `cost_price` in any public serializer or endpoint.

---

## 4. Recycle Bin Integration

Extended `apps.recycle_bin`:
- Added `MERCHANDISE_CATEGORY` and `MERCHANDISE_PRODUCT` to `RecycleBinEntry.ITEM_TYPE_CHOICES`.
- Admin deletes soft-archive items and create Recycle Bin entries.
- Restore restores original visibility (`was_active`).
- Permanent delete safeguards historical order integrity by retaining archived products referenced by `OrderItem`.

---

## 5. Mixed Cart, Checkout, Orders, Invoices & Razorpay Integration

- Extended `OrderItem` (`orders/migrations/0019_orderitem_merchandise_product_and_more.py`):
  - `product_type`: `POSTER` (default) | `MERCHANDISE` | `COLLECTION`
  - Nullable `poster` FK (backward compatible)
  - `merchandise_product` FK (`PROTECT`), `merchandise_variant` FK (`SET_NULL`)
  - `merchandise_variant_snapshot` (JSON) and `merchandise_sku`
- `calculate_checkout()` handles mixed carts in one request while strictly isolating merchandise from poster bulk pools.
- `CustomerOrderCreateView` locks both `Poster` rows and `MerchandiseProduct` / `MerchandiseProductVariant` rows with `select_for_update()` inside `transaction.atomic()` to prevent overselling and race conditions.
- Razorpay order creation & COD continue using server-calculated `Order.total_amount`.
- `update_order_fulfillment()` restores both poster and merchandise/variant stock upon cancellation.
- `documents.py` and `pdf_invoice.py` render `[Merchandise]` items, SKU, variation options, and `merchandise_subtotal`.

---

## 6. Frontend & Admin Panel Additions

### Customer Frontend
- Added **Merchandise** link to `Navbar.jsx` (`Home`, `Shop`, `Collections`, `Merchandise`, `About`, `FAQs`, `Contact`).
- Routes added in `App.jsx`:
  - `/merchandise`
  - `/merchandise/category/:slug`
  - `/merchandise/:slug`
- New components/pages matching PeekPage's theme:
  - `MerchandiseCard.jsx`
  - `Merchandise.jsx` (hero banner, category strip, Featured / Best Sellers / New Arrivals / Promotional sections, search, sorting including popularity from real orders, pagination)
  - `MerchandiseDetail.jsx` (gallery, dynamic option selectors, live stock & server-verified price, Add to Bag, Buy Now, related merchandise)
- Updated `Home.jsx` to consume `GET /api/homepage/products/` and display Featured Merchandise, Best Sellers, New Arrivals, and Recommended Products with `POSTER` / `MERCHANDISE` badges.
- Updated `Cart.jsx`, `CartDrawer.jsx`, `Checkout.jsx`, and `OrderDetails.jsx` for mixed carts & orders.

### Admin Panel
- Preserved the existing warm archival admin theme and sidebar design.
- Added sidebar routes:
  - `/merchandise` — `MerchandiseManager.jsx` (CRUD, multi-image upload, dynamic variations builder, SKU, selling/MRP/cost prices, stock, badges, SEO, recycle bin)
  - `/merchandise-categories` — `MerchandiseCategoryManager.jsx` (CRUD, parent/child categories, image, ordering, SEO, recycle bin)
  - `/homepage-manager` — `HomepageManager.jsx` (toggle active, featured, new arrival, best seller, promotional flags across posters & merchandise)
- Updated `OrderDetailsModal.jsx` to display `MERCHANDISE` badge, SKU, and variation details.
