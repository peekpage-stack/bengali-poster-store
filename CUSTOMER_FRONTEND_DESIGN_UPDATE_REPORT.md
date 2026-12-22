# PeekPage Customer Frontend Design & UX Enhancement Report

> **Scope:** Strictly `bengali-poster-store/customer-frontend/`  
> **Preserved Identity:** Warm Archival Museum Paper / Bengali Art Atelier (`#faf5ee`, `#c2652a`, `#8c3c3c`, `#3a302a`, `#c8a75d`, `#ffffff`; `EB Garamond`, `Playfair Display`, `Manrope`, `Noto Serif Bengali`).  
> **Untouched Systems:** Admin panel (`admin-panel/`), Django backend (`backend/`), database models, API contracts, auth/authorization logic, pricing calculations, cart state logic, and order processing rules were **not** modified.

---

## 1. Summary of Design Improvements

PeekPage's customer-facing storefront has been elevated into a cohesive, editorial Bengali art gallery experience while keeping every real backend integration and business rule intact:

- **Standardized Design System (`tailwind.config.js` + `src/index.css`):** Fixed all missing Tailwind v3 tokens (`xs:` breakpoint, spacing `0.2`/`18`/`22`/`26`, opacity `8`/`12`/`98`, `shadow-xs`), added `.page-x`, `.scrollbar-none`, `.paper-grain` texture, `.editorial-rule`, realistic room wall gradients (`.wall-gallery`, `.wall-living`, `.wall-study`), drop-in `.animate-in` keyframes (replacing uninstalled `tailwindcss-animate`), and reusable component classes (`.btn-atelier-cta`, `.btn-atelier-secondary`, `.atelier-input`, `.atelier-badge`, `.atelier-card`, `.atelier-skeleton`).
- **Immersive Gallery Presentation:** Upgraded the Homepage hero with archival paper grain, subtle oversized Bengali calligraphy watermark (`বাংলা`), mouse-driven layered triptych parallax, and prominent dual CTAs (`Explore the Collection` / `Discover Our Archives`). Upgraded collection cards to exhibition-room cards with dark gradient scrims, poster counts, hover image zoom, and animated arrow transitions.
- **Interactive Product Discovery:** Introduced reusable `QuickViewModal` (size switcher, live pricing, wishlist toggle, add-to-bag) and shimmer `ProductCardSkeleton` loading grids across `Home`, `Shop`, `CollectionDetail`, `ProductDetail` related items, and `Wishlist`.
- **Honest Store Copy Alignment:** Replaced conflicting luxury claims (e.g., teakwood framing, passe-partout, 300 GSM cotton rag, embossed wax seals) across `Home`, `ProductDetail`, `FrameVisualizer`, `Navbar`, `CartDrawer`, and `DeliveryBoyAnimation` with accurate descriptions matching the real unframed A5/A4/A3 poster catalog, flat ₹69 shipping, mixed-design bulk pricing, and West Bengal solo-store operations.
- **Zero New Dependencies:** Implemented scroll reveals, quick-view modals, shimmer skeletons, heart-pop, zoom magnification, and hero parallax using pure CSS GPU-friendly transforms + lightweight native React / `IntersectionObserver`.

---

## 2. Pages Modified

| Page | File | Key Enhancements |
|---|---|---|
| **Home** | `src/pages/Home.jsx` | Archival `.paper-grain` hero, subtle mouse parallax triptych, decorative Bengali watermark, dual CTAs (`Explore the Collection` / `Discover Our Archives`), gallery-style Curated Collections cards with plate counters & skeleton loading, animated filter pills + 2-col mobile grid + Quick View in Featured Art Plates, honest unframed Interactive Poster Showcase spotlight, scroll-revealed **The PeekPage Promise** section |
| **Shop Catalog** | `src/pages/Shop.jsx` | Fixed sticky filter bar offset (`top-[104px] sm:top-[116px]`), editorial header band with matching artwork count card, refined `.atelier-input` search & sort bar, animated category chips with counts, `ProductGridSkeleton` loading, staggered card entrance animations, `QuickViewModal`, polished pagination pills & empty state |
| **Product Detail** | `src/pages/ProductDetail.jsx` | Sticky desktop `FrameVisualizer`, accurate star rating rendering (`Math.round(product.rating)` instead of unconditional 5 filled stars), heart-pop wishlist button + `aria-label` on Share button, honest store guarantee strip, fade-transition tabs, 2-col mobile related grid with `QuickViewModal` |
| **Collections** | `src/pages/Collections.jsx` | Editorial `.paper-grain` header, exhibition card shimmer skeletons, plate count pills, hover image zoom & arrow shift, palette fallback for categories without thumbnails |
| **Collection Detail** | `src/pages/CollectionDetail.jsx` | Polished hero banner with fallback graphic, clean exhibition info block, 2-col mobile grid with `QuickViewModal` & staggered card animations |
| **Cart** | `src/pages/Cart.jsx` | Aligned sticky order summary offset (`lg:top-[132px]`) with fixed header |
| **Checkout** | `src/pages/Checkout.jsx` | Visual numbered step progress bar (`Bag → Checkout → Confirmed`), refined input focus rings (`.atelier-input` style), unified `.btn-atelier-cta` submit button, aligned sticky summary offset (`lg:top-[132px]`) |
| **Order Confirmation** | `src/pages/OrderConfirmation.jsx` | Fixed mobile horizontal padding via `.page-x`, elevated `rounded-3xl shadow-atelier` summary card with entrance animation, standardized `.btn-atelier-cta` & `.btn-atelier-secondary` action buttons |
| **My Orders** | `src/pages/MyOrders.jsx` | Fixed mobile padding via `.page-x`, elevated `.atelier-card` order cards |
| **Account** | `src/pages/Account.jsx` | Elevated `.atelier-card` KPI dashboard cards, fixed `font-headline` italic greeting, added `htmlFor`/`id` bindings on guardian edit form, added `role="switch"` & `aria-checked` on consent toggles, replaced `/contact` redirect link with `/contact-us` |
| **Wishlist** | `src/pages/Wishlist.jsx` | Complete gallery redesign with editorial header, 2-col mobile `.atelier-card` grid, Quick View trigger, `formatINRPrice()`, fixed legacy hardcoded `A2` size bug in `handleMoveToBag` (now selects `A4` or first available size dynamically & only removes if `addToCart` succeeds), `aria-label` on delete button |
| **Login** | `src/pages/Login.jsx` | Added `.paper-grain` background & entrance animation, show/hide password toggle (`Eye`/`EyeOff`), refined focus rings, `.btn-atelier-cta` submit button |
| **Forgot / Reset Password** | `src/pages/ForgotPassword.jsx`, `src/pages/ResetPassword.jsx` | Unified `.btn-atelier-cta` primary submit buttons |
| **Contact / FAQs** | `src/pages/Contact.jsx`, `src/pages/FAQs.jsx` | Unified `.btn-atelier-cta` button on Contact; added `aria-expanded`, `aria-controls`, and visible `focus-visible:` ring + smooth answer fade on FAQs accordion |
| **Not Found (404)** | `src/pages/NotFound.jsx` + `src/App.jsx` | Rebuilt `NotFound.jsx` in the Atelier theme and wired catch-all `<Route path="*" />` in `App.jsx` (previously unknown routes rendered an empty `<main>`) |

---

## 3. Components Modified

- **`src/components/Navbar.jsx`**: Scroll-aware frosted glass header (`glass-nav-scrolled`, `shadow-nav-scrolled`), interactive `BENGAL10` announcement button that copies the promo code with confirmation feedback, fixed blank username bug (`user?.fullName || user?.full_name` instead of `user?.name`), kept direct link to `/collections` (**Archives**) inside the desktop Collections dropdown, animated underline active links, replaced clickable `<div onClick>` search suggestions with accessible `<button>` elements, added `Escape` key closing & body scroll-lock for mobile drawer and search modal, added `aria-label` on close buttons, and updated prices to use `formatINRPrice()`.
- **`src/components/Footer.jsx`**: Editorial `.paper-grain` & `.editorial-rule` polish, elevated service highlight cards, interactive hover states on email/WhatsApp/Instagram icon badges, added Saved Wishlist link.
- **`src/components/ProductCard.jsx`**: Elevated gallery-mat `.atelier-card` design with uniform `h-full` heights, hover Quick-View pill (desktop) + icon button (mobile), animated wishlist heart pop (`animate-heart-pop`) with `aria-pressed` & dynamic `aria-label`, crisp `Art Print` / `Special Edition` badge styling, honest unframed print label, clean `focus-visible:` rings.
- **`src/components/FrameVisualizer.jsx`**: Realistic room wall gradients (`.wall-gallery`, `.wall-living`, `.wall-study`) with smooth ambient furniture reference transitions, soft cast wall shadow under poster sheet, smooth size-scale animation, **fixed badge overlap** (poster badge moved to `top-2 left-2` inside sheet while canvas dimension pill sits top-left and room switcher sits top-right), upgraded close-up zoom modal with interactive mouse-origin 2× magnification, click-to-toggle zoom, `role="dialog"`, `aria-modal="true"`, `Escape` key closing, and fixed ESLint `react-hooks/set-state-in-effect` via `failedImageSrc`.
- **`src/components/CartDrawer.jsx`**: Added `Escape` key close and body scroll lock; aligned empty-bag copy with actual catalog.
- **`src/components/OrderStatusTimeline.jsx`**: Added vertical gradient connecting rail line, pulsing ring around latest event node, staggered entrance animation, and clearer timestamp hierarchy.
- **`src/components/PolicyLayout.jsx`**: Aligned sticky sidebar offset to `lg:top-[132px]`.
- **`src/components/DeliveryBoyAnimation.jsx`**: Replaced stale `"300 GSM archival print in preparation."` string with accurate `"Your poster print is in preparation."`.

---

## 4. New Reusable Components Created

1. **`src/components/RevealOnScroll.jsx`** — Lightweight `IntersectionObserver` scroll-reveal component that reveals sections smoothly on enter and shows immediately when `prefers-reduced-motion: reduce` is enabled.
2. **`src/components/ProductCardSkeleton.jsx`** — Exports `ProductCardSkeleton` and `ProductGridSkeleton` using `.atelier-skeleton` shimmer matching exact `ProductCard` proportions.
3. **`src/components/QuickViewModal.jsx`** — Gallery-style modal dialog (`role="dialog"`, `aria-modal="true"`, `Escape` close, scroll lock) allowing instant size selection, live bulk/special price preview, wishlist toggling, and add-to-bag without leaving listing pages. Uses keyed inner component `QuickViewContent` to cleanly reset state per product with zero `setState`-in-effect warnings.

---

## 5. Animations Introduced

All animations use GPU-friendly `transform` / `opacity` keyframes and are cleanly disabled inside `@media (prefers-reduced-motion: reduce)`:

- Scroll-triggered fade + slide-up reveals (`.reveal-section` + `RevealOnScroll`).
- Subtle mouse-driven depth parallax on Homepage hero triptych and Bengali calligraphy watermark (desktop only).
- Poster gentle floating animations (`animate-poster-float-a`, `animate-poster-float-b`).
- Gallery shimmer skeletons (`@keyframes skeletonShimmer`, `.atelier-skeleton`).
- Wishlist heart pop burst (`animate-heart-pop`).
- Smooth button sheen & tactile press (`.btn-atelier-cta`, `.btn-atelier-secondary`).
- Drop-in modal/drawer/accordion animations (`animate-in fade-in`, `zoom-in-95`, `slide-in-from-left`, `slide-in-from-right`, `slide-in-from-bottom`).
- Smooth room-environment & poster-scale transitions in `FrameVisualizer`.
- Hover image zoom & card elevation across product and collection cards.
- Staggered card entrance animations on `Home`, `Shop`, `CollectionDetail`, `Wishlist`, and `OrderStatusTimeline`.

---

## 6. Responsive Improvements

- Added missing **`xs: 420px`** Tailwind breakpoint — fixes permanently hidden `"BAG "` text in `Navbar`, `"Inspect"` label in `FrameVisualizer`, and `"Full Bag"` link in `CartDrawer`.
- Defined **`.page-x`** utility (`px-4 sm:px-8 lg:px-12`) — restores missing mobile/tablet horizontal padding on `OrderConfirmation`, `OrderTracking`, `MyOrders`, and `OrderDetails`.
- Defined **`.scrollbar-none`** utility — hides raw scrollbars on horizontal filter/tab strips (`Home`, `Shop`, `ProductDetail`).
- Standardized **2-column mobile product grids** (`grid-cols-2 gap-3 sm:gap-6 lg:grid-cols-4`) across `Home`, `Shop`, `CollectionDetail`, `ProductDetail` related items, and `Wishlist`.
- Aligned **sticky header offsets**: `Shop` sticky filter bar moved from `top-16 sm:top-20` to `top-[104px] sm:top-[116px]`; desktop sticky sidebars standardized at `lg:top-[132px]`.
- Fixed **`FrameVisualizer` badge overlap** between poster size badge and room selector controls on narrow screens.
- Eliminated sub-10px unreadable badge text in primary cards and ensured touch-friendly `h-9`/`h-10`/`h-11` button targets.

---

## 7. Accessibility Improvements

- Replaced non-semantic clickable `<div onClick>` search suggestions in `Navbar.jsx` with keyboard-accessible `<button>` elements.
- Added `Escape` key closing & body scroll locking to `Navbar` (mobile drawer & search overlay), `CartDrawer`, `FrameVisualizer` zoom modal, and `QuickViewModal`.
- Added `role="dialog"` and `aria-modal="true"` on mobile drawer, search overlay, `FrameVisualizer` zoom modal, and `QuickViewModal`.
- Added missing `aria-label` attributes on close buttons, Share button, Wishlist delete button, and room selector buttons.
- Added `aria-pressed` / `aria-expanded` / `aria-controls` / `role="switch"` / `aria-checked` states on wishlist buttons, category filter chips, room toggles, FAQ accordions, and Account communication consent toggles.
- Added `htmlFor`/`id` bindings on Account guardian edit form fields.
- Added visible `focus-visible:ring-2 focus-visible:ring-primary` rings across interactive controls.
- Removed unused `Material Symbols Outlined` Google Font request from `index.html` (reduces render-blocking CSS/font payload).
- Full `prefers-reduced-motion: reduce` coverage disabling all keyframe animations, shimmer effects, and transitions.

---

## 8. Dependencies Added or Removed

- **Added:** None (0 new packages installed).
- **Removed:** None from `package.json`. Removed unused `Material Symbols Outlined` external stylesheet link from `index.html`.

---

## 9. Files Changed

### Created
- `customer-frontend/src/components/RevealOnScroll.jsx`
- `customer-frontend/src/components/ProductCardSkeleton.jsx`
- `customer-frontend/src/components/QuickViewModal.jsx`
- `CUSTOMER_FRONTEND_DESIGN_UPDATE_REPORT.md`

### Modified
- `customer-frontend/tailwind.config.js`
- `customer-frontend/index.html`
- `customer-frontend/src/index.css`
- `customer-frontend/src/App.jsx`
- `customer-frontend/src/components/Navbar.jsx`
- `customer-frontend/src/components/Footer.jsx`
- `customer-frontend/src/components/ProductCard.jsx`
- `customer-frontend/src/components/FrameVisualizer.jsx`
- `customer-frontend/src/components/CartDrawer.jsx`
- `customer-frontend/src/components/OrderStatusTimeline.jsx`
- `customer-frontend/src/components/PolicyLayout.jsx`
- `customer-frontend/src/components/DeliveryBoyAnimation.jsx`
- `customer-frontend/src/pages/Home.jsx`
- `customer-frontend/src/pages/Shop.jsx`
- `customer-frontend/src/pages/ProductDetail.jsx`
- `customer-frontend/src/pages/Collections.jsx`
- `customer-frontend/src/pages/CollectionDetail.jsx`
- `customer-frontend/src/pages/Cart.jsx`
- `customer-frontend/src/pages/Checkout.jsx`
- `customer-frontend/src/pages/OrderConfirmation.jsx`
- `customer-frontend/src/pages/MyOrders.jsx`
- `customer-frontend/src/pages/Account.jsx`
- `customer-frontend/src/pages/Wishlist.jsx`
- `customer-frontend/src/pages/Login.jsx`
- `customer-frontend/src/pages/ForgotPassword.jsx`
- `customer-frontend/src/pages/ResetPassword.jsx`
- `customer-frontend/src/pages/Contact.jsx`
- `customer-frontend/src/pages/FAQs.jsx`
- `customer-frontend/src/pages/NotFound.jsx`

---

## 10. Build and Testing Results

- **ESLint (`npm.cmd run lint`):**
  - **0 new errors or warnings** in any created or edited code (fixed 2 transient `react-hooks/set-state-in-effect` errors in `FrameVisualizer.jsx` and `QuickViewModal.jsx` immediately after detection).
  - **9 pre-existing errors & 1 pre-existing warning** remain in untouched files/hooks (`RecaptchaWidget.jsx`, `AuthContext.jsx`, `CartContext.jsx`, `WishlistContext.jsx`, `hooks/useFetch.js`, `vite.config.js`, and existing effects in `ProductDetail.jsx` / `Shop.jsx`). Left untouched to avoid altering existing auth/cart/fetch logic.
- **Vite Build (`npx.cmd vite build --mode development`):**
  - **Passed cleanly** (`✓ 2179 modules transformed`, `✓ built in 891ms`).
  - CSS output: `dist/assets/index-Er-MdX29.css` (`85.93 kB | gzip: 15.29 kB`).
  - Production `npm run build` requires `VITE_RECAPTCHA_SITE_KEY` (enforced by existing `vite.config.js` guard; no dummy `.env` was created).
- **Browser Screenshot Verification:** Not executed in this session because no live Django backend or Vite dev server is running in this environment. Manual visual QA recommended across desktop (1440px), tablet (768px), and mobile (390px) viewports once servers are started.

---

## 11. Known Limitations and Remaining Issues

Documented intentionally without making risky logic/backend modifications:

1. **Stale Guardian Verification Guard in `Checkout.jsx:232–233`:** Still blocks submission if `user?.isUnder18 && !user?.isGuardianVerified`, even though guardian OTP verification was previously removed. Needs a deliberate business-logic decision before modifying.
2. **Stale Razorpay / Guardian Verification Copy in Policy Pages (`PrivacyPolicy.jsx`, `TermsConditions.jsx`):** Legal copy mentions online payment via Razorpay and guardian verification before checkout while current frontend checkout records unpaid order requests only. Update legal copy once live payment integration is finalized.
3. **Hardcoded Client Promo Set in `CartContext.jsx:25`:** Contains `new Set(['PEEL10', 'BENGAL10'])` — `'PEEL10'` appears to be a typo left in `CartContext` logic (untouched per strict rules).
4. **Orphaned Legacy Files Still on Disk:** `About.jsx`, `Faq.jsx`, `OrderSuccess.jsx`, `AuthLayout.jsx`, `Layout.jsx`, `PosterArt.jsx`, `ui.jsx`, `data/catalog.js`, `services/catalog.js`, `hooks/useFetch.js`, `utils/format.js`, duplicate `postcss.config.js` / `postcss.config.cjs`. Safe to delete in a separate cleanup commit.
5. **Pre-existing ESLint Errors (9 errors, 1 warning):** Located in untouched auth/cart/wishlist contexts, `RecaptchaWidget.jsx`, `hooks/useFetch.js`, `vite.config.js`, and pre-existing `useEffect` fetchers in `Shop.jsx` and `ProductDetail.jsx`.
6. **Live Visual QA:** Start Django backend + `npm run dev` in `customer-frontend/` to visually inspect animations, quick-view overlays, mobile sticky header clearance, and live API poster imagery across viewports.
