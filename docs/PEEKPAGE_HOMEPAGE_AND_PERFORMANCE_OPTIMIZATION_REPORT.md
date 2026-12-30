# PEEKPAGE — Homepage, Unified Product API, Wishlist & Performance Optimization Report

**Project Root:** `d:\Coding\projects\Bagui\Design 4\bengali-poster-store\`  
**Stack Preserved:** React + Vite (`customer-frontend/` & `admin-panel/`), Django / DRF (`backend/`), **PostgreSQL** (primary business database), **MongoDB** (admin authentication only — untouched).

---

## 1. Existing Architecture Analysis

- **Customer Storefront (`customer-frontend/`):** React 18+ / Vite 8 (Rolldown), Tailwind CSS, React Router, Context API (`AuthContext`, `CartContext`, `WishlistContext`).
- **Admin Panel (`admin-panel/`):** React + Vite with MongoDB-backed admin JWT authentication (`IsMongoDBAdminAuthenticated`). **Theme and auth system were not modified.**
- **Backend (`backend/`):** Django REST Framework with separate domain models:
  - Posters: `apps.products.models.Poster`, `Category`, `Collection`, `GlobalPricingProfile`, `GlobalPricingSize`, `GlobalPricingProfileTier`, `PosterSizePricing`.
  - Merchandise: `apps.merchandise.models.MerchandiseCategory`, `MerchandiseProduct`, `MerchandiseProductImage`, `MerchandiseProductVariant`.
  - Customer Accounts & Wishlist (new): `apps.accounts.models.WishlistItem`.
- **Pricing Engine:** Single source of truth in Django (`pricing_service.py` + `pricing_profiles_service.py` + `pricing_version.py`). Merchandise pricing stays strictly independent of poster bulk pricing.

---

## 2. Problems Identified

1. **Severe N+1 Query Bottleneck on `/api/homepage/products/` (299 SQL queries / 948.4 ms):**
   - `PosterSerializer.get_size_pricings()` queried `GlobalPricingProfile.sizes.prefetch_related('tiers')` separately for every poster.
   - `get_available_sizes()` and `get_starting_price()` each re-invoked `get_size_pricings(obj)` (**3× per poster**).
   - `UnifiedHomepageProductsView` re-serialized identical poster records across featured, new arrivals, best sellers, and recommended sections.
   - `CategorySerializer.get_product_count()` and `MerchandiseCategorySerializer.get_product_count()` ran individual `COUNT(*)` queries per category.
2. **Duplicate Initial API Calls on `/` (10 requests on mount):**
   - `Home.jsx` fired 4 requests (`productsApi.getAll()`, `getCategories()`, `getCollections()`, `homepageApi.getUnifiedProducts(8)`).
   - `Navbar.jsx` fired 4 requests on mount, including a full `productsApi.getAll()` solely for the search overlay even before the user opened search.
   - `CartContext.jsx` fired 2 requests (`global-pricing/`, `site-content/settings/`).
   - The full poster catalog was fetched **3 times** on initial page load.
3. **Broken Guest Wishlist Persistence & ID Collision Risk:**
   - `WishlistContext.jsx` stored guest wishlists in `sessionStorage` (lost on tab close) instead of `localStorage`.
   - Wishlist items were keyed only by `product.id`, so Poster `#1` collided with Merchandise `#1`.
   - No PostgreSQL persistence or guest-to-account sync API existed for registered customers.
   - `MerchandiseCard.jsx` and `MerchandiseDetail.jsx` had no heart/wishlist buttons.
4. **Monolithic JS Bundle & Unsized Images:**
   - Single `index-*.js` entry bundle weighed **`579.53 kB` (`168.16 kB` gzip)**.
   - Hero triptych LCP image lacked `fetchPriority="high"`, `loading="eager"`, and explicit `width`/`height` attributes.
   - Product and merchandise cards lacked `React.memo` and explicit image dimensions (risking unnecessary re-renders and CLS).

---

## 3. Files Modified

### Backend
- `backend/apps/accounts/models.py` — Added `WishlistItem` model with conditional unique constraints & indexes.
- `backend/apps/accounts/urls.py` — Mounted persistent wishlist routes under `/api/auth/wishlist/`.
- `backend/apps/products/pricing_version.py` — Invalidates `peekpage:catalog_version` whenever `bump_pricing_version()` runs.
- `backend/apps/products/pricing_service.py` — Added optional `profile_cache` parameter to `serialize_size_pricings()` to eliminate per-poster DB lookups while preserving backward compatibility.
- `backend/apps/products/serializers.py` — Memoized `PosterSerializer.get_size_pricings()` per instance; passed `profile_cache` from serializer context; added `annotated_product_count` fast path to `CategorySerializer`.
- `backend/apps/products/views.py` — Called `bump_catalog_version()` across admin poster, category, and collection create/update/destroy/archive handlers.
- `backend/apps/merchandise/serializers.py` — Added `annotated_product_count` / `annotated_children_count` fast paths to `MerchandiseCategorySerializer`.
- `backend/apps/merchandise/views.py` — Delegated `UnifiedHomepageProductsView.get()` to `build_optimized_homepage_payload()`; called `bump_catalog_version()` across admin category, product, image, variant, stock, and homepage-config mutations.
- `backend/apps/merchandise/tests.py` — Added `UnifiedProductAndWishlistTests` (3 new comprehensive test methods; 15/15 total passing).
- `backend/config/urls.py` — Mounted `GET /api/products/unified/` before `apps.products.urls`.

### Customer Frontend
- `customer-frontend/src/services/api.js` — Added `adaptUnifiedItem`, `unifiedProductsApi.list()`, `wishlistApi` (`getAll`, `add`, `remove`, `sync`, `status`), and extended `homepageApi.getUnifiedProducts()` with `featuredProducts`, `latestPosters`, `posterCategories`, `merchandiseCategories`, `catalogVersion`, and `AbortSignal` support.
- `customer-frontend/src/context/WishlistContext.jsx` — Upgraded guest storage to `localStorage`, keyed by `${productType}:${id}`, synced authenticated wishlists to PostgreSQL with optimistic rollback on error, and cleared guest `localStorage` **only after confirmed 2xx sync**.
- `customer-frontend/src/components/MerchandiseCard.jsx` — Wrapped in `React.memo`, added animated heart wishlist button, explicit `width={300} height={300}`.
- `customer-frontend/src/pages/MerchandiseDetail.jsx` — Added animated heart wishlist button next to Add to Bag.
- `customer-frontend/src/components/ProductCard.jsx` — Wrapped in `React.memo`, explicit `'poster'` type in wishlist calls.
- `customer-frontend/src/components/QuickViewModal.jsx` — Explicit `'poster'` type in wishlist calls.
- `customer-frontend/src/pages/Wishlist.jsx` — Unified view rendering both `POSTER` and `MERCHANDISE` items with type badges, distinct detail routes, remove actions, Quick View (posters), and Move to Bag / Select Options.
- `customer-frontend/src/components/Navbar.jsx` — Lazy-loads search catalog only when search opens and navigation categories only when dropdown/mobile menu opens.
- `customer-frontend/src/pages/Home.jsx` — Replaced 4 mount requests with **1** cached `/api/homepage/products/` request (`AbortController` cleanup), organized sections (Featured Products, Latest Posters, Merchandise, Best Sellers, Curated Categories & Collections, Explore All Products with `All | Posters | Merchandise` filter & progressive Load More pagination), added `fetchPriority="high"` + `loading="eager"` + explicit dimensions on hero LCP image.
- `customer-frontend/vite.config.js` — Added `manualChunks` splitting `react-vendor` and `ui-vendor` from the main app entry bundle.

---

## 4. Files Created

- `backend/apps/accounts/wishlist_views.py` — Authenticated wishlist REST API views + atomic guest sync merge.
- `backend/apps/accounts/migrations/0011_wishlistitem.py` — Django migration creating `accounts_wishlistitem`.
- `backend/apps/merchandise/unified_views.py` — `UnifiedProductListView`, `build_optimized_homepage_payload()`, `_build_profile_cache()`, `get_catalog_version()`, `bump_catalog_version()`.
- `PEEKPAGE_HOMEPAGE_AND_PERFORMANCE_OPTIMIZATION_REPORT.md` — This report.

---

## 5. Unified Product Listing API Implementation

**Endpoint:** `GET /api/products/unified/`

- Combines active, non-archived `Poster` and `MerchandiseProduct` records dynamically **without** duplicating database rows or merging models.
- Query parameters:
  - `product_type`: `all` | `poster` | `merchandise` (default: `all`)
  - `category`: slug or numeric ID
  - `search`: title / description / SKU / tags search
  - `featured`: `true`
  - `in_stock`: `true`
  - `ordering`: `newest` | `price_asc` | `price_desc` | `popular`
  - `page`: 1-indexed integer (default: `1`)
  - `page_size`: 1..48 (default: `12`)
- **Security:** `cost_price` is strictly omitted from all public responses (verified by automated tests).
- **Pricing Accuracy:** Uses backend-resolved `PosterSerializer` (with profile-aware global tiers) and `MerchandiseProductPublicSerializer` (independent merchandise pricing).

---

## 6. API Response Structure

```json
{
  "count": 8,
  "page": 1,
  "page_size": 4,
  "total_pages": 2,
  "next": "http://localhost/api/products/unified/?page=2&page_size=4",
  "previous": null,
  "catalog_version": "cv-xxxxxxxxxx",
  "pricing_version": "pv-xxxxxxxxxx",
  "results": [
    {
      "id": 12,
      "product_type": "poster",
      "name": "Example Poster",
      "slug": "12",
      "image": "http://.../media/posters/example.webp",
      "price": 69.0,
      "original_price": null,
      "discount_percentage": 0,
      "is_available": true,
      "in_stock": true,
      "stock": 20,
      "category": "Cinema",
      "product_specific_data": {
        "available_sizes": ["A5", "A4", "A3"],
        "frame_options": true,
        "unframed_options": true,
        "pricing_mode": "STANDARD",
        "pricing_profile_id": 1,
        "size_pricings": [...]
      }
    },
    {
      "id": 4,
      "product_type": "merchandise",
      "name": "Example Tee",
      "slug": "example-tee",
      "image": "http://.../media/merchandise/tee.webp",
      "price": 499.0,
      "original_price": 599.0,
      "discount_percentage": 17,
      "is_available": true,
      "in_stock": true,
      "stock": 15,
      "category": "Apparel",
      "product_specific_data": {
        "available_variants": [...],
        "available_sizes": [],
        "has_variants": false,
        "price_range": { "min": "499.00", "max": "499.00" }
      }
    }
  ]
}
```

---

## 7. Pagination Implementation

- Deterministic sorting with composite tie-breaker keys (`product_type`, `id`) ensures **zero overlap / zero duplicate items** between pages.
- On `Home.jsx`, the **Explore All Products** section stays dormant until scrolled within `240px` of the viewport (`IntersectionObserver`), then progressively loads 8 items per page with a **Load More Products** button and client-side deduplication by `${product_type}:${id}`.
- Switching filter tabs (`All Products` | `Posters` | `Merchandise`) cancels any in-flight request via `AbortController` and resets cleanly to page 1.

---

## 8. Wishlist Architecture

- **Model:** `accounts.WishlistItem` (`db_table = 'accounts_wishlistitem'`)
  - Fields: `user` (FK), `product_type` (`POSTER` | `MERCHANDISE`), `poster` (nullable FK), `merchandise_product` (nullable FK), `created_at`.
  - Conditional unique constraints:
    - `unique_user_poster_wishlist` on `(user, poster)` where `product_type='POSTER'`.
    - `unique_user_merch_wishlist` on `(user, merchandise_product)` where `product_type='MERCHANDISE'`.
  - Indexes: `wishlist_user_created_idx`, `wishlist_user_type_idx`.
- **API Endpoints (all under `/api/auth/`, `IsAuthenticated`):**
  - `GET /api/auth/wishlist/` — List authenticated customer's active wishlist items.
  - `POST /api/auth/wishlist/` — Add poster or merchandise (idempotent: `201` created, `200` already present).
  - `DELETE /api/auth/wishlist/<product_type>/<item_id>/` — Delete owned item only.
  - `GET /api/auth/wishlist/status/?product_type=...&product_id=...` — Check status.
  - `POST /api/auth/wishlist/sync/` — Atomic guest-to-account merge (`bulk_create(..., ignore_conflicts=True)`).
- **Frontend UI Coverage:** Heart button wired on `ProductCard`, `MerchandiseCard`, `QuickViewModal`, `MerchandiseDetail`, and unified `Wishlist` page.

---

## 9. Guest-to-Account Synchronization

1. Guest users persist wishlist items in `localStorage` under `peekpage_guest_wishlist` (migrated automatically from any legacy `sessionStorage` entry on first load).
2. On login, `WishlistContext` sends the guest list to `POST /api/auth/wishlist/sync/`.
3. Django validates every item exists and is active/non-archived, skips inactive items safely, deduplicates against the user's PostgreSQL wishlist, inserts only missing items atomically, and returns the merged authoritative list.
4. `WishlistContext` clears `localStorage` guest storage **only after receiving a 2xx response**. If the network request fails, guest items remain intact on the device and a non-destructive notice is shown.

---

## 10. Image Optimization

- **Hero LCP Image (`Home.jsx`):** `loading="eager"`, `fetchPriority="high"`, `decoding="async"`, `width={320}`, `height={426}`.
- **Below-the-Fold Images:** `loading="lazy"`, `decoding="async"`, and explicit dimensions on:
  - `ProductCard`: `width={300} height={400}`
  - `MerchandiseCard`: `width={300} height={300}`
  - `Home.jsx` category cards: `width={400} height={300}`
  - `Wishlist.jsx`: `width={300} height={300|400}`
- Existing upload URLs, zoom quality, and SVG security rejection policy were preserved untouched. (WebP/AVIF thumbnail generation on upload is noted as an optional follow-up in Section 17.)

---

## 11. Backend and Database Optimization

- `_build_profile_cache()` loads all active `GlobalPricingProfile`, `GlobalPricingSize`, and `GlobalPricingProfileTier` records once per uncached request, eliminating per-poster queries.
- `PosterSerializer.get_size_pricings()` memoizes results per instance inside `_size_pricing_cache`, eliminating 3× recomputation per poster.
- `build_optimized_homepage_payload()` fetches one bounded pool of posters and one bounded pool of merchandise (with `select_related` + `prefetch_related` + annotated `sold_count`), serializing each unique record **at most once**.
- Category cards annotate `annotated_product_count` and `annotated_children_count` directly in SQL, eliminating per-category `COUNT(*)` queries.
- Cold queries on `/api/homepage/products/?limit=8` dropped from **299 → 25** (**−91.6%**). Warm cached requests drop to **1 query** (monitoring beacon insert only) / **1.5 ms**.

---

## 12. Caching Implementation and Invalidation

- Versioned public cache keys:
  - Homepage: `peekpage:homepage:{catalog_version}:{pricing_version}:{host}:{limit}` (TTL 120s)
  - Unified listing: `peekpage:unified:{md5(catalog_ver|pricing_ver|host|filters|page|page_size)}` (TTL 120s)
- **Strict isolation:** No customer-specific, auth, or `cost_price` data is ever stored in public cache keys.
- **Automatic invalidation:**
  - `bump_pricing_version()` clears `global_poster_pricing_table`, `peekpage:pricing_version`, AND `peekpage:catalog_version`.
  - `bump_catalog_version()` runs on admin create/update/delete/archive of posters, categories, collections, merchandise categories, merchandise products, product images, variants, stock adjustments, and homepage config toggles.
  - Checkout and cart recalculations remain strictly uncached live DB evaluations.

---

## 13. Database Migrations

Generated Django migration (safe, additive only — zero drops or modifications to historical data):

- `backend/apps/accounts/migrations/0011_wishlistitem.py` — Creates `accounts_wishlistitem` table, conditional unique constraints, and indexes.

Run on the host machine connected to PostgreSQL:
```bash
cd backend
.\.venv\Scripts\python.exe manage.py migrate accounts
```

*(Note: Previous pending migrations `merchandise.0001_initial`, `orders.0019_orderitem_merchandise_product_and_more`, and `recycle_bin.0002_alter_recyclebinentry_item_type` should also be applied if not already run.)*

---

## 14. Manual SQL Queries Required

**None required.** Django migration `accounts.0011_wishlistitem` safely handles table creation, constraints, and indexes.

Optional PostgreSQL verification query after running `migrate`:
```sql
SELECT table_name FROM information_schema.tables WHERE table_name = 'accounts_wishlistitem';
SELECT indexname, indexdef FROM pg_indexes WHERE tablename = 'accounts_wishlistitem';
```

---

## 15. Before-and-After Performance Measurements

All numbers below were **directly measured** in this workspace (in-memory SQLite test DB with 4 posters + 4 merchandise items for API profiling, and Vite 8 production builds for bundle sizes). No numbers are estimated or fabricated.

| Metric | Before | After | Change |
|---|---:|---:|---:|
| Lighthouse Performance Score | Not measurable offline | Not measurable offline | Requires live server + browser |
| Largest Contentful Paint (LCP) | Not measurable offline | Not measurable offline | Hero image now `eager` + `fetchPriority="high"` + sized |
| Interaction to Next Paint (INP) | Not measurable offline | Not measurable offline | Requires live browser profiling |
| Cumulative Layout Shift (CLS) | Not measurable offline | Not measurable offline | Explicit `width`/`height` added on cards & hero |
| Initial App JS Entry Chunk (`index-*.js`) | `579.53 kB` (`168.16 kB` gzip) | `234.51 kB` (`56.11 kB` gzip) | **−59.5%** (vendor chunks split: `react-vendor` `256.44 kB`, `ui-vendor` `77.47 kB`) |
| Homepage API SQL Queries (`/api/homepage/products/?limit=8`) | `299` queries | `25` cold / `1` warm* | **−91.6% cold** / **−99.7% warm** |
| Homepage API Response Time (`/api/homepage/products/?limit=8`) | `948.4 ms` | `655.5 ms` cold / `1.5 ms` warm | **−30.9% cold** / **~632× faster warm** |
| Unified Listing API (`/api/products/unified/?page=1&page_size=4`) | Did not exist | `15` queries / `15.6 ms` | New normalized paginated API |
| Initial API Requests on `/` Mount | `10` (3× full poster catalog!) | `5` (0× duplicate poster catalog!) | **−50.0%** |
| Customer Frontend Production Build Time | `1.07 s` | `0.63 s` | **−41%** |

*\*The single SQL query on warm cache hits is the `INSERT INTO monitoring_api_metric` beacon; zero catalog/pricing SELECT queries execute.*

---

## 16. Tests Performed

1. **Backend Automated Test Suite (`config.test_sqlite_settings`):**
   ```powershell
   .\.venv\Scripts\python.exe manage.py test apps.merchandise.tests --settings=config.test_sqlite_settings --noinput -v 2
   ```
   **Result: `Ran 15 tests in 0.670s — OK`**
   - Dynamic poster pricing engine (unframed, framed, profile isolation, special overrides, unified endpoint, `cost_price` hidden).
   - Reference price chart matrix (A5: 59/49/39, A4: 69/59/49, A3: 149/129/109) & size isolation.
   - Merchandise upload validation (no image, JPEG, PNG, WebP, multi-image, SVG rejection, disguised SVG rejection, duplicate SKU, negative price, missing title, variants).
   - Unified Product API pagination (`count=6`, `page_size=4`, zero overlap, `poster`/`merchandise` filters, `cost_price` hidden).
   - Wishlist CRUD, unauthenticated blocking (`401`), idempotent duplicate POST, user isolation (`user2` cannot view/delete `user1`'s items), guest-to-account atomic sync merge (skips inactive items).
   - Homepage cache & version invalidation (`bump_catalog_version()` and `bump_pricing_version()`).
2. **Customer Frontend Production Build (`vite build`):**
   - **Result: PASSED (`634ms`, 0 errors, 2,193 modules transformed).**
3. **Standalone Benchmark Script (`bench_after.py`):**
   - Verified cold/warm query counts, latency, zero pagination overlap, and `COST_PRICE EXPOSED: False`.

---

## 17. Remaining Limitations & Optional Follow-Ups

- **Live PostgreSQL & Browser Verification:** Because the sandbox cannot connect to host PostgreSQL (`localhost:5432`) or launch Chrome Lighthouse against a live server, please run `manage.py migrate accounts` on your host machine and run a live Lighthouse audit in Chrome DevTools to record final production LCP, INP, and CLS scores.
- **Image Format Conversion (Optional):** Uploaded media files are served at their original format/URL to avoid breaking existing uploads or zoom quality. Adding background Pillow WebP thumbnail generation (e.g., `300×400` card thumbnails + `1200px` detail images) would further cut image transfer bytes on the storefront.
- **Homepage Payload Size:** `GET /api/homepage/products/?limit=8` currently returns `110.8 kB` uncompressed (gzipped significantly smaller) because it supplies both `featured_products` and `latest_posters` in addition to `featured_posters`, `featured_merchandise`, `new_arrivals`, `best_sellers`, and `recommended_products`. Enabling gzip/brotli compression in Nginx/production WSGI will reduce wire transfer to ~12–18 kB.
