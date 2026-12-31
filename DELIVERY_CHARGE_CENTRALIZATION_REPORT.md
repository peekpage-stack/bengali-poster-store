# PeekPage – Centralized Dynamic Delivery Charge Management Report

**Date:** 2026-12-31  
**Workspace:** `d:\Coding\projects\Bagui\Design 4\bengali-poster-store\`

## 1. Architecture & Single Source of Truth

The existing singleton PostgreSQL model `StoreSettings` (`store_settings` table) was reused and extended as the **one authoritative delivery charge configuration** for PeekPage. No duplicate shipping tables, endpoints, or React contexts were created.

- **Backend calculation service:** `backend/apps/site_content/shipping.py`
  - `get_shipping_config()` (short-TTL cache, immediately invalidated on every save)
  - `invalidate_shipping_cache()` (clears cache and bumps `shipping_version`)
  - `calculate_shipping(subtotal, is_free_shipping_coupon=False, store_cfg=None)` (Decimal-accurate)
  - `build_shipping_information()` / `build_shipping_placeholders()` / `replace_shipping_placeholders()` (XSS-safe HTML escaping when rendering rich/HTML content)
- **Customer frontend context:** `customer-frontend/src/context/ShippingContext.jsx` (`ShippingProvider`, `useShipping()`).

## 2. Files Created & Modified

**Created:**
- `backend/apps/site_content/shipping.py`
- `backend/apps/site_content/migrations/0005_storesettings_free_shipping_enabled_and_more.py`
- `backend/apps/orders/migrations/0022_order_shipping_rule.py`
- `backend/apps/site_content/test_centralized_shipping.py`
- `customer-frontend/src/context/ShippingContext.jsx`
- `DELIVERY_CHARGE_CENTRALIZATION_REPORT.md`

**Modified (Backend):**
- `backend/apps/site_content/models.py` — added `free_shipping_enabled`, `shipping_is_active`, automatic cache invalidation in `StoreSettings.save()`.
- `backend/apps/site_content/serializers.py` — exposed `free_shipping_enabled`, `shipping_is_active`.
- `backend/apps/site_content/views.py` — logs `shipping_changes` (`previous` and `new` values) inside MongoDB `STORE_SETTINGS_UPDATED` audit entries, invalidates cache, returns `shipping_version` and `shipping_information`.
- `backend/apps/site_content/public_views.py` — enriched `GET /api/site-content/settings/` and resolved placeholders in `PublicSiteContentView`, `PublicSiteContentDetailView`, `PublicAnnouncementsView` (announcements & snippets), and `PublicPromotionalBannersView`.
- `backend/apps/site_content/seo_views.py` — `llms.txt` now uses `build_shipping_information()`.
- `backend/apps/orders/models.py` — added `Order.shipping_rule` snapshot field.
- `backend/apps/orders/services/pricing.py` — delegates shipping calculation to `calculate_shipping(...)` and returns `shipping_rule` in quotes.
- `backend/apps/orders/views.py` — persists `shipping_rule` snapshot alongside `shipping_charge` when creating orders.
- `backend/apps/orders/serializers.py` — exposes `shipping_rule` read-only snapshot field on orders.

**Modified (Customer Frontend):**
- `customer-frontend/src/App.jsx` — wrapped app in `<ShippingProvider>`.
- `customer-frontend/src/context/CartContext.jsx` — removed duplicate `useState(69)` / `siteContentApi.getSettings()` fetch; consumes `useShipping()`.
- `customer-frontend/src/components/Navbar.jsx`
- `customer-frontend/src/components/Footer.jsx`
- `customer-frontend/src/components/SeoHead.jsx`
- `customer-frontend/src/components/CartDrawer.jsx`
- `customer-frontend/src/pages/Cart.jsx`
- `customer-frontend/src/pages/Checkout.jsx`
- `customer-frontend/src/pages/Home.jsx`
- `customer-frontend/src/pages/Shop.jsx`
- `customer-frontend/src/pages/Collections.jsx`
- `customer-frontend/src/pages/CollectionDetail.jsx`
- `customer-frontend/src/pages/ProductDetail.jsx`
- `customer-frontend/src/pages/FAQs.jsx`
- `customer-frontend/src/pages/OurStory.jsx`
- `customer-frontend/src/pages/Contact.jsx`
- `customer-frontend/src/pages/ShippingPolicy.jsx`
- `customer-frontend/src/utils/businessInfo.js` (removed hardcoded `shippingCharge: '₹69'`)

**Modified (Admin Panel):**
- `admin-panel/src/pages/SettingsManager.jsx` — added **Shipping Configuration Active** and **Enable Free Shipping Threshold** toggles, live active rule summary banner, last-updated timestamp & actor, validation, and cross-tab broadcast (`BroadcastChannel` + `localStorage`).
- `admin-panel/src/pages/ContentManager.jsx` — added clickable placeholder chips (`{{DELIVERY_CHARGE}}`, `{{FREE_SHIPPING_THRESHOLD}}`, `{{SHIPPING_INFORMATION}}`) and **Live Placeholder Preview** using current `settingsApi.getSettings()`.

## 3. APIs Updated (Backward Compatible)

- **`GET /api/site-content/settings/`**: continues returning `default_shipping_charge`, `free_shipping_threshold`, `estimated_delivery_days`, and now also returns `free_shipping_enabled`, `shipping_is_active`, `shipping_information`, `shipping_placeholders`, `shipping_config_updated_at`, and `shipping_version`.
- **`GET /api/admin-portal/settings/` & `PUT/PATCH /api/admin-portal/settings/`**: accepts/returns `free_shipping_enabled` and `shipping_is_active`, records `shipping_changes` (`previous`/`new`) in MongoDB audit logs, invalidates cache.
- **`GET /api/site-content/` & `GET /api/site-content/<key>/` & `/announcements/` & `/promotional-banners/`**: safely substitute shipping placeholders server-side.
- **`POST /api/orders/checkout/preview/` & `POST /api/orders/`**: always recalculate shipping server-side via `calculate_shipping(...)` and return/store `shipping_charge` + `shipping_rule`.

## 4. Database Changes (Additive, Non-Destructive)

Two additive migrations were generated (apply on host PostgreSQL with `python manage.py migrate`):
1. `site_content/0005_storesettings_free_shipping_enabled_and_more.py`
2. `orders/0022_order_shipping_rule.py`

Equivalent PostgreSQL SQL (for reference only — prefer `manage.py migrate`):
```sql
ALTER TABLE store_settings
  ADD COLUMN free_shipping_enabled boolean NOT NULL DEFAULT TRUE,
  ADD COLUMN shipping_is_active boolean NOT NULL DEFAULT TRUE;

ALTER TABLE orders_order
  ADD COLUMN shipping_rule varchar(40) NOT NULL DEFAULT '';
```

## 5. `ShippingContext` & Live Synchronization

- Fetches `/api/site-content/settings/` **once** at app mount (zero duplicate component calls).
- Exposes `shippingCharge`, `standardShippingCharge`, `freeShippingThreshold`, `freeShippingEnabled`, `shippingIsActive`, `estimatedDeliveryDays`, `deliveryChargeLabel`, `freeShippingThresholdLabel`, `shippingInformation`, `shippingSummary`, `shippingVersion`, `updatedAt`, `ready`, `loading`, `error`, `getDisplayShipping(subtotal, { isFreeShippingCoupon })`, `replacePlaceholders(text)`, and `refreshShipping()`.
- **Synchronization:** refreshes on window `focus`, tab `visibilitychange`, visible-only 60s revalidation, `shipping:updated` event, and same-origin `BroadcastChannel('peekpage_shipping_config')` + `localStorage` signal emitted when admin saves settings.
- **No silent hardcoded fallback:** when config hasn't loaded or API fails, `shippingCharge` is `null` and Cart/Drawer display `"Calculated at checkout"` instead of a stale hardcoded price.

## 6. Hardcoded Charges Removed

Static scan across `customer-frontend/src` (`₹\s*69|shipping.{0,20}₹|delivery.{0,20}₹|69\s*(flat|shipping|delivery)`) returned **only 1 remaining match**: `PaymentHistory.jsx:545` displaying the immutable historical snapshot `receiptPayment.order_details.shipping_charge`. Every storefront hardcoded `₹69` (Navbar, Footer, Home, Shop, Collections, CollectionDetail, ProductDetail, CartContext, Checkout, Contact, FAQs, OurStory, ShippingPolicy, TermsConditions, SeoHead, businessInfo.js) was removed.

## 7. Dynamic Placeholders Implemented

- `{{DELIVERY_CHARGE}}` → formatted active charge (e.g. `₹79`, or `FREE`)
- `{{FREE_SHIPPING_THRESHOLD}}` → formatted threshold (e.g. `₹499`, `Disabled`, or `All orders`)
- `{{SHIPPING_INFORMATION}}` → human-readable summary sentence
- Substituted both **server-side** (HTML-escaped in content bodies to prevent XSS) and **client-side** via `useShipping().replacePlaceholders(...)`, with live preview and insert chips in `ContentManager.jsx`.

## 8. Historical Order Protection

- Confirmed orders permanently store `shipping_charge` (`DecimalField`) and `shipping_rule` (`CharField`) in PostgreSQL at order creation time.
- Customer Order History, Order Details, Order Confirmation, Payment History receipts, Admin Order Details, and downloadable PDF invoices read strictly from the stored order record and never recalculate against current `StoreSettings`.
- Changing delivery charges (`₹69 → ₹79 → ₹129`) affects **only new orders**; prior orders, payment records, and invoices remain unchanged.

## 9. Tests & Builds Performed

| Verification | Result |
| --- | --- |
| `apps.site_content.test_centralized_shipping` (5 tests: ₹69→₹79→₹49 updates + audit log + placeholders + `llms.txt`, free shipping & active toggles, historical order snapshot protection, frontend manipulation rejection/recalculation, HTML escaping against XSS) | **5/5 PASSED** |
| `apps.site_content.test_seo` | **5/5 PASSED** |
| `apps.orders.test_mrp_and_coupons` | **7/7 PASSED** |
| `apps.orders.test_razorpay` | **16/16 PASSED** (33/33 total in `0.542s`) |
| `makemigrations site_content orders --noinput` | **PASSED** (`site_content.0005`, `orders.0022`) |
| Hardcoded charge scan (`customer-frontend/src`) | **0 hardcoded charges** (only historical `order_details.shipping_charge`) |
| `customer-frontend` production build (`vite.cmd build`) | **PASSED** (`2194 modules`, `758ms`, `ShippingContext-CvOz3M0X.js` `4.44 kB`) |
| `admin-panel` production build (`npm.cmd run build`) | **PASSED** (`1702 modules`, `1.05s`) |

## 10. Remaining Notes / Issues

- **Host PostgreSQL migrations:** Apply `site_content.0005_storesettings_free_shipping_enabled_and_more` and `orders.0022_order_shipping_rule` on your host PostgreSQL database (`python manage.py migrate`) — PostgreSQL (`localhost:5432`) is unreachable from this sandbox.
- **Pre-existing unrelated test fixture failures (not caused by this change):**
  - `test_store_settings.py::test_pricing_and_invoice_use_database_store_settings` and `test_policies_and_contact.py::test_flat_69_shipping_applies_regardless_of_subtotal` fail because their test fixtures omit `PosterSizePricing` for A4 (`Size 'A4' is not available`).
  - `test_policies_and_contact.py::test_passwords_are_hashed_and_never_exposed` checks for `pbkdf2_sha256$` prefix (project uses configured password hasher).
  - `test_order_id_consent_pdf_invoice.py` fails with `invalid_pricing_profile` on `/api/orders/checkout/preview/`.
- **Cross-origin real-time push:** Open tabs on the same origin refresh instantly via `BroadcastChannel`/`localStorage`; cross-origin customer sessions refresh automatically on window focus, tab visibility change, and 60s visible-tab revalidation (no WebSocket/SSE broker is currently deployed in this repo).
