# PeekPage – Customer Frontend Full-Screen Layout Optimization & Colour Contrast Report

**Date:** 2026-12-30  
**Scope:** Full-screen responsive layout expansion, laptop/desktop/wide-monitor optimization, homepage hero scaling, product grid expansion, and WCAG AA colour contrast enrichment across `customer-frontend/` only.  
**Unchanged by scope:** `admin-panel/`, Django APIs, PostgreSQL models, MongoDB admin auth, Razorpay integration, animations, Buy Now, Add to Cart, Collections, and Checkout logic.

---

## 1. Problems Discovered & 2. Root Causes

1. **Severe narrow content column on laptops and large monitors:**
   - **Root cause:** 30+ container wrappers across 17 files hardcoded Tailwind `max-w-7xl` (`1280px`) combined with heavy `lg:px-12` (`96px` horizontal padding), plus `max-w-6xl` / `max-w-5xl` on `MyOrders`, `OrderTracking`, `PaymentHistory`, and `OrderDetails`.
   - **Measured usable width before optimization:**
     - `1440px` laptop: `1184px` (**82%** of viewport)
     - `1600px` desktop: `1184px` (**74%** of viewport)
     - `1920px` Full HD: `1184px` (**62%** of viewport — **736px wasted**)
     - `2560px` QHD: `1184px` (**46%** of viewport — **1,376px wasted**)
2. **Product grids capped at 4 columns even on 1920px–2560px monitors:**
   - **Root cause:** Grids used `lg:grid-cols-4` with no `2xl`/`3xl` breakpoints, making cards overly stretched or sparse on wide displays.
3. **Hero section proportions felt compact on wide displays:**
   - **Root cause:** Fixed `text-6xl` headline cap, `max-w-xl` paragraph cap, and `lg:w-64` hero poster frames inside a `1280px` container.
4. **Several brand colour tokens fell slightly below WCAG AA (`4.5:1`) for normal text:**
   - `primary` (`#c2652a`) on `surface` (`#faf5ee`): `3.73:1`
   - `white` on `primary` CTA (`#c2652a`): `4.05:1`
   - `secondary` (`#78706a`) on `surface`: `4.48:1`
   - `gold-dark` (`#9e803a`) on `surface`: `3.46:1`
   - Faint card borders (`#f2ece4`) reduced separation between white product cards and `#faf5ee` paper background.

---

## 3. Files Modified

- [tailwind.config.js](file:///d:/Coding/projects/Bagui/Design%204/bengali-poster-store/customer-frontend/tailwind.config.js) — Added `3xl: 1920px` breakpoint; deepened primary, secondary, tertiary, outline, border, gold-dark, and text tokens while keeping `#faf5ee` archival paper unchanged.
- [index.css](file:///d:/Coding/projects/Bagui/Design%204/bengali-poster-store/customer-frontend/src/index.css) — Added unified `.atelier-container` fluid utility (`~94–96%` viewport width, max `2360–2400px`, zero `100vw` overflow risk); enriched `.btn-atelier-cta`, `.btn-atelier-secondary`, `.size-card-atelier`, `.atelier-card`, and body contrast styles.
- [Navbar.jsx](file:///d:/Coding/projects/Bagui/Design%204/bengali-poster-store/customer-frontend/src/components/Navbar.jsx) — Replaced `max-w-7xl` in announcement bar, header bar, and maintenance bar with `.atelier-container`; improved nav link contrast (`text-on-surface` + bold active state), size (`13.5px`), and wide-screen spacing (`xl:gap-9 2xl:gap-11`).
- [Footer.jsx](file:///d:/Coding/projects/Bagui/Design%204/bengali-poster-store/customer-frontend/src/components/Footer.jsx) — Upgraded to `.atelier-container`.
- [Home.jsx](file:///d:/Coding/projects/Bagui/Design%204/bengali-poster-store/customer-frontend/src/pages/Home.jsx) — Upgraded all 7 sections to `.atelier-container`; improved Hero typography with fluid `clamp()` sizing, wider copy column, larger layered poster triptych scaling up through `xl`/`2xl`/`3xl`, tighter vertical padding, and expanded grids (`2xl:grid-cols-5 3xl:grid-cols-6`, showing up to 12 items per featured row on wide monitors).
- [Shop.jsx](file:///d:/Coding/projects/Bagui/Design%204/bengali-poster-store/customer-frontend/src/pages/Shop.jsx) — Upgraded all containers to `.atelier-container` and expanded grid to `grid-cols-2 sm:gap-5 lg:grid-cols-4 2xl:grid-cols-5 3xl:grid-cols-6`.
- [Collections.jsx](file:///d:/Coding/projects/Bagui/Design%204/bengali-poster-store/customer-frontend/src/pages/Collections.jsx) — Upgraded to `.atelier-container`; expanded archive grid to `md:grid-cols-2 xl:grid-cols-3`.
- [CollectionDetail.jsx](file:///d:/Coding/projects/Bagui/Design%204/bengali-poster-store/customer-frontend/src/pages/CollectionDetail.jsx) — Upgraded to `.atelier-container`; expanded poster grid to `2xl:grid-cols-5`.
- [QuickViewModal.jsx](file:///d:/Coding/projects/Bagui/Design%204/bengali-poster-store/customer-frontend/src/components/QuickViewModal.jsx) — Widened dialog from `max-w-3xl` to `max-w-4xl` with crisper border contrast.
- [ProductDetail.jsx](file:///d:/Coding/projects/Bagui/Design%204/bengali-poster-store/customer-frontend/src/pages/ProductDetail.jsx) — Upgraded to `.atelier-container`; expanded related products grid to `2xl:grid-cols-5`.
- [ProductCardSkeleton.jsx](file:///d:/Coding/projects/Bagui/Design%204/bengali-poster-store/customer-frontend/src/components/ProductCardSkeleton.jsx) — Matched skeleton grid to `2xl:grid-cols-5 3xl:grid-cols-6`.
- [Cart.jsx](file:///d:/Coding/projects/Bagui/Design%204/bengali-poster-store/customer-frontend/src/pages/Cart.jsx) — Upgraded to `.atelier-container`; balanced summary sidebar to `xl:grid-cols-[1fr_430px]`.
- [Checkout.jsx](file:///d:/Coding/projects/Bagui/Design%204/bengali-poster-store/customer-frontend/src/pages/Checkout.jsx) — Upgraded to `.atelier-container`.
- [Wishlist.jsx](file:///d:/Coding/projects/Bagui/Design%204/bengali-poster-store/customer-frontend/src/pages/Wishlist.jsx) — Upgraded to `.atelier-container` and `2xl:grid-cols-5`.
- [Account.jsx](file:///d:/Coding/projects/Bagui/Design%204/bengali-poster-store/customer-frontend/src/pages/Account.jsx), [Contact.jsx](file:///d:/Coding/projects/Bagui/Design%204/bengali-poster-store/customer-frontend/src/pages/Contact.jsx), [PolicyLayout.jsx](file:///d:/Coding/projects/Bagui/Design%204/bengali-poster-store/customer-frontend/src/components/PolicyLayout.jsx), [MyOrders.jsx](file:///d:/Coding/projects/Bagui/Design%204/bengali-poster-store/customer-frontend/src/pages/MyOrders.jsx), [OrderTracking.jsx](file:///d:/Coding/projects/Bagui/Design%204/bengali-poster-store/customer-frontend/src/pages/OrderTracking.jsx), [PaymentHistory.jsx](file:///d:/Coding/projects/Bagui/Design%204/bengali-poster-store/customer-frontend/src/pages/PaymentHistory.jsx), [OrderDetails.jsx](file:///d:/Coding/projects/Bagui/Design%204/bengali-poster-store/customer-frontend/src/pages/OrderDetails.jsx) — Upgraded to `.atelier-container`.

Verified **0 remaining `max-w-7xl` instances** across `customer-frontend/src/`.

---

## 4. Layout Improvements (Calculated Container Widths)

| Viewport Width | Old Content Width (excl. padding) | New `.atelier-container` Width (incl. modest gutters) | Utilization Improvement |
|---|---|---|---|
| `1280px` | `1184px` | `~1216px` (`95%`) | Cleaner, balanced gutters |
| `1366px` | `1184px` | `~1298px` (`95%`) | +114px wider |
| `1440px` | `1184px` | `~1361px` (`94.5%`) | +177px wider |
| `1600px` | `1184px` | `~1512px` (`94.5%`) | +328px wider |
| `1920px` | `1184px` | `~1805px` (`94%`) | +621px wider (5–6 cols) |
| `2560px` | `1184px` | `~2400px` (capped comfortably) | +1,216px wider (6 cols) |

No global CSS `transform`, no browser zoom hacks, and no `100vw` declarations were used.

---

## 5. Colour Contrast Improvements (Computed WCAG 2.1 Ratios)

All ratios were computed programmatically against PeekPage's preserved archival background `#faf5ee`:

| Token Pair | Before | After | WCAG 2.1 Target |
|---|---|---|---|
| `on-surface` / `surface` (`#3a302a` → `#261e1a`) | `11.83:1` | **`15.09:1`** | PASS AAA |
| `on-surface-variant` / `surface` (`#605850` → `#4e453e`) | `6.43:1` | **`8.62:1`** | PASS AAA |
| `primary` / `surface` (`#c2652a` → `#ad5119`) | `3.73:1` | **`4.88:1`** | PASS AA (was fail for normal text) |
| `white` / `primary` CTA (`#c2652a` → `#ad5119`) | `4.05:1` | **`5.29:1`** | PASS AA (was fail for normal text) |
| `white` / `primary-hover` (`#8b3d10`) | — | **`7.57:1`** | PASS AAA |
| `secondary` / `surface` (`#78706a` → `#5f564f`) | `4.48:1` | **`6.61:1`** | PASS AA (was borderline fail) |
| `tertiary` / `surface` (`#8c3c3c` → `#7a2e2e`) | `6.85:1` | **`8.58:1`** | PASS AAA |
| `gold-dark` / `surface` (`#9e803a` → `#836522`) | `3.46:1` | **`5.03:1`** | PASS AA (was fail for normal text) |

---

## 6. Build, Lint & Viewport Verification Results

| Check | Status | Notes |
|---|---|---|
| Zero remaining `max-w-7xl` caps in `customer-frontend/src/` | **PASS** | `Count: 0` via `Select-String`. |
| Production Vite build (`npx.cmd vite build`) | **PASS** | 2,190 modules built cleanly in 851 ms. |
| ESLint across 16 modified files | **PASS (2 pre-existing errors)** | 15/16 files returned **0 errors / 0 warnings**; 2 pre-existing `react-hooks/set-state-in-effect` errors remain untouched in `Shop.jsx` (lines 68, 149). |
| WCAG contrast calculations | **PASS** | Every primary/secondary/text/gold-dark pair meets WCAG AA (`>= 4.5:1`) or AAA. |
| Live screenshots across 360px–2560px viewports | **NOT TESTED** | No live headless browser/screenshot run was executed in this turn; manual visual inspection across 360/768/1280/1440/1920/2560px is recommended. |

---

## 7. Remaining Issues & Recommendations

1. **Before/after screenshots:** Open `customer-frontend` locally (`npm run dev` on port `5173`) and visually verify 360px, 768px, 1280×720, 1440×900, 1920×1080, and 2560×1440 in Chrome DevTools Device Mode (specifically confirming the hero triptych parallax overlap at 1280×720 and 6-column card spacing at 1920px+).
2. **Pre-existing ESLint warnings in `Shop.jsx` (lines 68, 149):** Unrelated `react-hooks/set-state-in-effect` rules left untouched to avoid altering shop filter behavior.
3. **OrderConfirmation / Auth narrow pages:** Intentionally kept focused (`max-w-3xl` / `max-w-4xl` / `max-w-md`) for clean reading and centered form aesthetics.
