# PeekPage Customer-Facing Frontend Design & Architecture Report

> **Document Purpose:** Comprehensive, source-verified design and technical documentation of the **PeekPage** customer-facing React storefront (`bengali-poster-store/customer-frontend/`) for downstream analysis and frontend development planning.  
> **Mode:** Analysis-only — no existing application files, components, styles, assets, or configurations were modified, deleted, or refactored.  
> **Scope Boundary:** Covers **only** the customer-facing storefront (`customer-frontend/`). The Admin Panel (`admin-panel/`) is intentionally excluded.  
> **Verification Status:** All facts, paths, line numbers, tokens, routes, and issues below were verified directly from source code. Runtime/visual browser verification and live screenshots were **not** executed (see [Section 12](#12-screenshot-references)).

---

## Table of Contents

1. [Project Frontend Overview](#1-project-frontend-overview)
2. [Complete Customer-Facing Page Inventory](#2-complete-customer-facing-page-inventory)
3. [Page-by-Page Design Analysis](#3-page-by-page-design-analysis)
4. [Color Palette](#4-color-palette)
5. [Typography System](#5-typography-system)
6. [Layout and Spacing System](#6-layout-and-spacing-system)
7. [Reusable Component Inventory](#7-reusable-component-inventory)
8. [Responsive Design Analysis](#8-responsive-design-analysis)
9. [Customer Interaction and User Experience Analysis](#9-customer-interaction-and-user-experience-analysis)
10. [Frontend Technologies and Architecture](#10-frontend-technologies-and-architecture)
11. [Design Inconsistencies and Identified Problems](#11-design-inconsistencies-and-identified-problems)
12. [Screenshot References](#12-screenshot-references)
13. [Important Frontend File Paths and Component Locations](#13-important-frontend-file-paths-and-component-locations)
14. [Overall Design Summary](#14-overall-design-summary)

---

## 1. Project Frontend Overview

**PeekPage** is a Bengali poster e-commerce storefront targeting customers across India (prices in INR / `₹`, flat ₹69 shipping configured dynamically from backend settings). The customer frontend lives at:

```text
d:\Coding\projects\Bagui\Design 4\bengali-poster-store\customer-frontend\
```

### Visual Concept & Theme Identity

- **Theme aesthetic:** Warm "Archival Museum Paper / Atelier" aesthetic featuring cream parchment surfaces (`#faf5ee`), burnt sienna / terracotta primary CTAs (`#c2652a`), heritage crimson highlights (`#8c3c3c`), warm charcoal ink (`#3a302a`), classic editorial serifs (`EB Garamond`, `Playfair Display`), clean geometric sans-serif UI copy (`Manrope`, `Plus Jakarta Sans`), and Bengali serif typography (`Noto Serif Bengali`).
- **Dual-language presentation:** English UI chrome paired with Bengali (`বাংলা`) headlines, product subtitles, and section flourishes (`font-bengali`).
- **Core visual motifs:** Rounded-2xl/3xl cards on subtle cream-stepped surface containers, subtle drop shadows (`shadow-subtle`, `shadow-atelier`), frosted-glass sticky header (`glass-nav`), gradient primary CTA buttons (`.btn-atelier-cta`) with sheen hover effects, and playful motion elements (floating hero poster triptych, emoji auth mood character, delivery truck order-placement overlay, animated SVG delivery runner for active shipments).

### Implemented vs. Incomplete / Planned Features

| Area | Status | Evidence |
|---|---|---|
| Dynamic product catalog, search, multi-category filtering, sorting, server-side pagination | **Implemented** | `Shop.jsx`, `productsApi.getAll()`, `productsApi.getCategories()` |
| Curated collections & category archive views | **Implemented** | `Collections.jsx`, `CollectionDetail.jsx` |
| Poster size selection (`A5`, `A4`, `A3`) & room-scale visualizer | **Implemented (Unframed only)** | `FrameVisualizer.jsx`, `ProductDetail.jsx`; frames & mats are defined in `api.js` / `index.css` but disabled in UI & checkout |
| Global mixed-design bulk pricing per size + Special Fixed-Price editions | **Implemented** | `utils/posterPricing.js`, `CartContext.jsx`, `ProductDetail.jsx`, `Cart.jsx`, `CartDrawer.jsx` |
| Cart Drawer + Full Cart page + Toast notifications | **Implemented** | `CartDrawer.jsx`, `Cart.jsx`, `CartToast.jsx` |
| Client-side promo code validation (`BENGAL10`, `PEEL10`) | **Implemented (Hardcoded set)** | `CartContext.jsx` line 25 (`PROMO_CODES = new Set(['PEEL10', 'BENGAL10'])`) |
| Wishlist (saved in sessionStorage for guest, localStorage per user) | **Implemented (Bug in Move to Bag)** | `WishlistContext.jsx`, `Wishlist.jsx` (hardcodes legacy `A2` size) |
| Customer auth (Login, Register with under-18 guardian details — no OTP, Forgot Password, Reset Password) | **Implemented** | `AuthContext.jsx`, `Login.jsx`, `Register.jsx`, `ForgotPassword.jsx`, `ResetPassword.jsx` |
| Google reCAPTCHA v2 checkbox on Login, Register, Forgot Password | **Implemented (Client-only gate)** | `RecaptchaWidget.jsx` comment notes token is **not** sent to API; skipped in `DEV` if `VITE_RECAPTCHA_SITE_KEY` unset; production build fails without it |
| Checkout (unpaid order request only, idempotency key recovery, live server quote preview, Terms acceptance) | **Implemented (No live payment gateway)** | `Checkout.jsx` explicitly states "No payment method is connected in this stage" |
| Online Payment (Razorpay) | **Not implemented in frontend checkout** | Mentioned in `PrivacyPolicy.jsx`, `TermsConditions.jsx`, `Footer.jsx`, NOT wired in `Checkout.jsx` |
| OTP Customer Login | **Not implemented** | `Login.jsx` explicitly states "OTP login is not currently available." |
| Guardian OTP Verification | **Removed** (stale checks remain) | `Register.jsx` & `Account.jsx` operate without OTP; stale check remains in `Checkout.jsx:232` and copy in `PrivacyPolicy.jsx` / `TermsConditions.jsx` |
| Order history, order details, courier tracking, 20s polling | **Implemented** | `MyOrders.jsx`, `OrderDetails.jsx`, `OrderTracking.jsx`, `OrderConfirmation.jsx` |
| Contact enquiry form (API-backed with honeypot) | **Implemented** | `Contact.jsx`, `siteContentApi.submitContact()` |
| Policy pages (Privacy, Terms, Return/Refund, Shipping) with dynamic effective date fetch | **Implemented** | `PrivacyPolicy.jsx`, `TermsConditions.jsx`, `ReturnRefundPolicy.jsx`, `ShippingPolicy.jsx` via `PolicyLayout.jsx` |
| 404 Not Found route | **Missing route** (orphan page exists) | `NotFound.jsx` exists on disk, NOT registered in `App.jsx` |
| Dark mode | **Not implemented** | `tailwind.config.js` has `darkMode: "class"`, a few `dark:` classes exist in `Account.jsx`, no toggle or `.dark` root exists |
| Customer reviews / ratings submission | **Not implemented** | `ProductDetail.jsx` conditionally renders `product.rating` (all 5 stars filled!) if supplied by API |
| Newsletter subscription | **Not implemented in active UI** | Only exists in orphaned `components/ui.jsx` (`Newsletter`) / `pages/About.jsx` |

---

## 2. Complete Customer-Facing Page Inventory

Routing is defined in `customer-frontend/src/App.jsx` using `react-router-dom` v7 (`BrowserRouter`, `Routes`, `Route`).

### A. Active Routed Pages (27 route entries: 24 unique page components + 2 redirects; `OrderTracking` handles 2 paths)

| Route Path | Component File | Loading | Auth Guard | Indexing (`robots`) | SEO Head |
|---|---|---|---|---|---|
| `/` | `src/pages/Home.jsx` | Eager | Public | `index, follow` | Yes (`SeoHead` + `Organization` JSON-LD) |
| `/shop` | `src/pages/Shop.jsx` | Eager | Public | `index, follow` | Yes (`SeoHead` + `BreadcrumbList` JSON-LD) |
| `/product/:id` | `src/pages/ProductDetail.jsx` | Eager | Public | `index, follow` | Yes (`SeoHead` + `Product` & `BreadcrumbList` JSON-LD) |
| `/collections` | `src/pages/Collections.jsx` | Lazy | Public | `index, follow` | Yes (`SeoHead` + `BreadcrumbList` JSON-LD) |
| `/collections/:id` | `src/pages/CollectionDetail.jsx` | Lazy | Public | `index, follow` | Yes (`SeoHead` + `BreadcrumbList` JSON-LD) |
| `/privacy-policy` | `src/pages/PrivacyPolicy.jsx` | Lazy | Public | `index, follow` | Yes (via `PolicyLayout`) |
| `/terms-and-conditions` | `src/pages/TermsConditions.jsx` | Lazy | Public | `index, follow` | Yes (via `PolicyLayout`) |
| `/return-refund-policy` | `src/pages/ReturnRefundPolicy.jsx` | Lazy | Public | `index, follow` | Yes (via `PolicyLayout`) |
| `/shipping-policy` | `src/pages/ShippingPolicy.jsx` | Lazy | Public | `index, follow` | Yes (via `PolicyLayout`) |
| `/about-us` | `src/pages/OurStory.jsx` | Lazy | Public | `index, follow` | Yes (`SeoHead` + `BreadcrumbList` JSON-LD) |
| `/about` | `Navigate → /about-us` (`replace`) | — | Public | Redirect | — |
| `/faqs` | `src/pages/FAQs.jsx` | Lazy | Public | `index, follow` | Yes (`SeoHead` + `FAQPage` & `BreadcrumbList` JSON-LD) |
| `/contact-us` | `src/pages/Contact.jsx` | Lazy | Public | `index, follow` | Yes (`SeoHead` + `BreadcrumbList` JSON-LD) |
| `/contact` | `Navigate → /contact-us` (`replace`) | — | Public | Redirect | — |
| `/cart` | `src/pages/Cart.jsx` | Lazy | Public | `noindex, nofollow` | Yes (via `NoIndex` wrapper) |
| `/checkout` | `src/pages/Checkout.jsx` | Lazy | Self-redirect to `/login?redirect=/checkout` | `noindex, nofollow` | Yes (via `NoIndex` wrapper) |
| `/order-confirmation/:id` | `src/pages/OrderConfirmation.jsx` | Lazy | `CustomerRoute` | `noindex, nofollow` | Yes (via `NoIndex` wrapper) |
| `/order-tracking` | `src/pages/OrderTracking.jsx` | Lazy | `CustomerRoute` (internal) | `noindex, nofollow` | Yes (via `NoIndex` wrapper) |
| `/order-tracking/:id` | `src/pages/OrderTracking.jsx` | Lazy | `CustomerRoute` (internal) | `noindex, nofollow` | Yes (via `NoIndex` wrapper) |
| `/my-orders` | `src/pages/MyOrders.jsx` | Lazy | `CustomerRoute` | `noindex, nofollow` | Yes (via `NoIndex` wrapper) |
| `/my-orders/:id` | `src/pages/OrderDetails.jsx` | Lazy | `CustomerRoute` (internal) | `noindex, nofollow` | Yes (via `NoIndex` wrapper) |
| `/login` | `src/pages/Login.jsx` | Lazy | Public | `noindex, nofollow` | Yes (via `NoIndex` wrapper) |
| `/register` | `src/pages/Register.jsx` | Lazy | Public | `noindex, nofollow` | Yes (via `NoIndex` wrapper) |
| `/forgot-password` | `src/pages/ForgotPassword.jsx` | Lazy | Public | `noindex, nofollow` | Yes (via `NoIndex` wrapper) |
| `/reset-password/:uid/:token` | `src/pages/ResetPassword.jsx` | Lazy | Public | `noindex, nofollow` | Yes (via `NoIndex` wrapper) |
| `/account` | `src/pages/Account.jsx` | Lazy | `CustomerRoute` | `noindex, nofollow` | Yes (via `NoIndex` wrapper) |
| `/wishlist` | `src/pages/Wishlist.jsx` | Lazy | Public | `noindex, nofollow` | Yes (via `NoIndex` wrapper) |

> **Note:** No catch-all `<Route path="*">` exists in `App.jsx`. Unknown paths render an empty `<main>` element between `<Navbar>` and `<Footer>`.

### B. Unrouted / Orphaned Legacy Pages (exist on disk, NOT imported by `App.jsx`)

| File | Lines | Status | Replaced By |
|---|---|---|---|
| `src/pages/About.jsx` | 46 | Unrouted (0 imports), uses legacy `ui.jsx` & dead `page-x` class | `OurStory.jsx` |
| `src/pages/Faq.jsx` | 21 | Unrouted (0 imports), uses legacy `ui.jsx`, `hooks/useFetch.js`, `services/catalog.js`, `data/catalog.js` | `FAQs.jsx` |
| `src/pages/OrderSuccess.jsx` | 23 | Unrouted (0 imports), uses dead `page-x` class | `OrderConfirmation.jsx` |
| `src/pages/NotFound.jsx` | 5 | Unrouted (0 imports), uses legacy `ui.jsx` (`EmptyState`) | **None wired** |

---

## 3. Page-by-Page Design Analysis

### Global Shell (`App.jsx`, `Navbar.jsx`, `Footer.jsx`, `CartDrawer.jsx`, `CartToast.jsx`)
- **Fixed Header (`Navbar.jsx`, height total `104px` mobile / `116px` desktop matching `main` `pt-[104px] sm:pt-[116px]`):**
  - Top Announcement Bar (`bg-primary`, white uppercase text, 10–11px): "FLAT ₹69 SHIPPING ACROSS INDIA • CURATED BENGALI POSTERS • USE CODE: BENGAL10" (`BENGAL10` styled with `cursor-pointer` & underline, no click handler).
  - Main frosted-glass header (`glass-nav`, `h-16 sm:h-20`, bottom border `border-surface-container`): left hamburger (`lg:hidden`) + logo (`/logo.png` with `/logo-badge.png` fallback); center desktop nav (`hidden lg:flex`); right icons (Search button, Wishlist link with `bg-tertiary` badge, Account link `hidden sm:flex`, terracotta pill Bag button with bounce animation on `itemsCount`).
  - Dynamic Category Dropdown: replaces the `Collections` desktop nav link with a `Categories` dropdown button when `navCategories.length > 0` (losing direct click access to `/collections` on desktop). Mobile drawer keeps `Collections` link.
  - Mobile Slide-Out Drawer (`w-[85%] max-w-xs`, left-anchored, dimmed `bg-black/50` backdrop, bottom trust card claiming "300 GSM Cotton Archival Inking").
  - Search Overlay Modal (`max-w-2xl`, live client-side filter preview over `productsApi.getAll()` max 4 items + 6 hardcoded curator recommendation chips).
- **Footer (`Footer.jsx`):**
  - `bg-surface-container`, `pt-14 pb-10 mt-20`, top border `border-surface-container-high`.
  - Top strip: Bengali quote + honest Rishra address blurb + 3 trust badges (Flat ₹69 Shipping, 24/7 Support, Privacy First).
  - 5-column link grid (`md:grid-cols-2 lg:grid-cols-5`): Brand/Contact (`lg:col-span-2`), Customer Support, Legal (includes external Razorpay Privacy link), About PeekPage.
  - Bottom copyright bar with inline quick links.
- **Cart Drawer (`CartDrawer.jsx`):**
  - Right-sliding dialog (`role="dialog"`, `aria-modal="true"`, `w-screen max-w-full sm:max-w-md lg:max-w-lg`, `animate-drawer-in`).
  - Header with item count, live sync indicator, refresh button, "Full Bag" link, close button, and conditional price-update notice banner (`bg-amber-50`).
  - Body: empty art stack illustration or per-size mixed-design bulk banners + animated cart item cards with inline size toggles (`A5`/`A4`/`A3`), quantity stepper, remove animation (`animate-cart-item-out`).
  - Sticky footer: promo code form, subtotal/bulk savings/promo discount/shipping/total breakdown, gradient checkout button, "Open full Shopping Cart page" link.
- **Cart Toast (`CartToast.jsx`):**
  - Fixed top-right (`top-[112px] sm:top-[124px]`, `z-[60]`, `max-w-sm`), `role="status"`, auto-dismisses after 4.2s, shows thumbnail with green check badge, item metadata, "Open Bag" and "View Cart" CTAs.

### 1. Home (`src/pages/Home.jsx`)
- **Structure (5 stacked full-width sections inside `max-w-7xl`):**
  1. **Hero Section:** Gradient `from-surface via-surface-container-low to-surface`, 12-col asymmetric grid (`lg:col-span-6` copy left, `lg:col-span-6` layered floating poster triptych right displaying first 3 products with CSS float animations `animate-poster-float-a`, `animate-poster-float-b`, `animate-hero-rise`). Eyebrow pill with pulsing dot (`ARCHIVAL ATELIER • CALCUTTA`), Bengali tagline, `EB Garamond` H1 (`text-3xl sm:text-5xl lg:text-6xl`), dual CTAs (`Explore Exhibition` terracotta + `Curated Collections` outline), 3-column trust highlights (`A5 · A4 · A3`, `₹69 Flat`, `24/7 Care`).
  2. **Curated Collections Archives:** 4-col grid (`sm:grid-cols-2 lg:grid-cols-4`) preferring `dynamicCategories` (linking to `/shop?category=<slug>`) with fallback to `buildCollections()`. Cards have `aspect-[4/3]` hero image with dark bottom gradient overlay, Bengali + English titles, 2-line description, poster count, and hover-shifted `Browse →`.
  3. **Featured Art Plates:** Soft tinted band (`bg-surface-container-low/50 border-y`), category filter pill bar (single-select client filter), 4-col grid showing up to 8 `ProductCard`s, spinner loading state, empty catalog message, bottom CTA to `/shop`.
  4. **Interactive Frame Visualizer Spotlight:** 12-col grid (`lg:col-span-5` text & checklist left, `lg:col-span-7` interactive `FrameVisualizer` bound to `products[0]` right). Copy promotes solid teakwood & acid-free passe-partout framing even though active visualizer renders unframed posters only.
  5. **The Archival Atelier Standard:** `bg-surface-container` band with 4 equal manifesto cards (`300 GSM Heavy Rag`, `12-Color Giclée`, `Plantation Teak Timber`, `Embossed Proof Seal`).

### 2. Shop Catalog (`src/pages/Shop.jsx`)
- Breadcrumbs → Curatorial Header (eyebrow, H1 updating when 1 category is active, live matching artwork count) → **Sticky Filter & Search Bar** (`sticky top-16 sm:top-20 z-30`, frosted `bg-surface/95 backdrop-blur-md`): debounced (300ms) search input, "Clear filters" button, sort `<select>` (Newest, Price Low→High, High→Low, Title A–Z), horizontally scrollable multi-select category chip strip with backend counts.
- Product grid uses **2 columns on mobile** (`grid-cols-2 gap-3 sm:gap-6 lg:grid-cols-4`) — denser than Home/Wishlist/Related grids which use `grid-cols-1`.
- Server-side pagination (`PAGE_SIZE = 12`) with Previous/Next controls and smooth scroll-to-top.
- Dedicated loading spinner, error retry panel, and empty-filter state.

### 3. Product Detail (`src/pages/ProductDetail.jsx`)
- Breadcrumbs → 12-col split (`lg:col-span-7` `FrameVisualizer`, `lg:col-span-5` purchase column).
- Purchase column: collection pill + edition label, H1 title, Bengali title, conditional 5-star rating block (always renders 5 filled stars when `product.rating` is truthy), live **Dynamic Pricing Summary** card (server-verified quote badge, animated price pop, strikethrough regular total, savings callout, next-tier **progress bar** with one-click "Unlock" button, or Special Fixed Price badge, interactive grid of global bulk tier buttons).
- Inline **Poster Size Selector** (`radiogroup` with `.size-card-atelier` gradient active cards showing `/ea` unit price and "Popular" tag), tactile quantity stepper (`min={minOrderQty}` to `500` — note `utils/customerValidation.js` caps `isValidQuantity` at 50), animated **Add to Bag CTA** (`.btn-atelier-cta` with expanding click ripple, loading spinner, green `.btn-atelier-success` confirmation), Wishlist heart button, Share link copy button.
- 2×2 Guarantee Strip → 3-tab curatorial detail panel (`Provenance & Heritage`, `Material Specs`, `Transit & Dispatch`) → "You May Also Appraise" 4-col related artworks grid (`grid-cols-1 sm:grid-cols-2 lg:grid-cols-4`).

### 4. Collections (`src/pages/Collections.jsx`) & Collection Detail (`src/pages/CollectionDetail.jsx`)
- `Collections.jsx`: Header + 2-column gallery (`md:grid-cols-2`) of large `rounded-3xl` cards (`aspect-[16/9]` hero image + dark gradient scrim, Bengali/English titles, tagline, description, plate count).
- `CollectionDetail.jsx`: Back link + cinematic `aspect-[21/9]` (`min-h-[240px] sm:min-h-[300px]`) hero banner + "Curatorial Essay & Provenance" card (`max-w-4xl`) + 4-col product grid (`grid-cols-1 sm:grid-cols-2 lg:grid-cols-4`).

### 5. Cart (`src/pages/Cart.jsx`)
- Full-page shopping bag mirroring `CartDrawer` features in a spacious 2-column layout (`lg:grid-cols-[1fr_390px]`).
- Left: Animated article cards with `w-24 h-32 sm:w-28 sm:h-36` thumbnail, Bengali & English titles, Special/Standard & tier badges, inline size switcher buttons, quantity stepper, animated Remove button.
- Right: Sticky order summary (`lg:sticky lg:top-32`) grouped by **Standard Global Pricing Pools** (per size with next-tier prompt) and **Special Fixed-Price Editions**, promo code form, totals (`dl`), Checkout CTA (shows lock icon for guests), Continue Shopping link.
- Empty state: floating stacked poster icon card centered in `min-h-[68vh]`.

### 6. Checkout (`src/pages/Checkout.jsx`)
- Top 3-step breadcrumb strip (`01. Bag → 02. Secure Checkout → 03. Confirmation`) + live check indicator.
- 12-col grid (`lg:col-span-7` 3 numbered form cards: Recipient Information, Shipping Destination, Payment disclaimer; `lg:col-span-5` sticky order summary).
- Explicit unpaid-order disclaimer ("No payment method is connected in this stage... no card, UPI or banking credentials are requested").
- Required review checkbox (`reviewedQuote`) + required Terms & Conditions checkbox (`termsAccepted`, scrolls into view & focuses on error) + live server preview quote with idempotency key (`window.crypto.randomUUID()`) and recovery flow.
- Triggers `OrderTruckOverlay` (`processing` → `confirmed`) only during real submission; navigates to `/order-confirmation/:id` after 950ms delay.

### 7. Order Confirmation (`src/pages/OrderConfirmation.jsx`)
- Centered `max-w-4xl` layout using dead `.page-x` class. Animated `CheckCircle2` header, order metadata 3-col grid (`Order ID`, `Created`, `Status`), line items list with `/logo-badge.png` image fallback, totals breakdown (labeled "Order total (unpaid)"), shipping snapshot card, and 3 action buttons (`View details`, `Track My Order`, `Continue Shopping`).

### 8. My Orders (`src/pages/MyOrders.jsx`), Order Details (`src/pages/OrderDetails.jsx`), & Order Tracking (`src/pages/OrderTracking.jsx`)
- All three use dead `.page-x` class, implement lightweight **20-second polling** while tab is visible + refresh on tab focus, and render `DeliveryBoyAnimation` strictly matching backend status.
- `MyOrders.jsx`: `max-w-6xl`, stacked order cards with status pill, compact `DeliveryBoyAnimation`, line-item thumbnails, actions (`View details`, `Track order`, conditional safe external courier link), Previous/Next pagination.
- `OrderDetails.jsx`: `max-w-5xl`, full `DeliveryBoyAnimation`, `lg:grid-cols-3` split (`lg:col-span-2` `CourierTrackingCard`, purchased posters with pricing mode/tier/bulk savings badges, shipping card; right summary + `OrderStatusTimeline`).
- `OrderTracking.jsx`: Index view when no `:id` prompts choosing an order from My Orders. Detail view (`max-w-6xl`) shows full `DeliveryBoyAnimation`, `lg:grid-cols-12` (`lg:col-span-7` `CourierTrackingCard`, `OrderStatusTimeline`, delivery destination; `lg:col-span-5` order summary aside).

### 9. Authentication Pages (`Login.jsx`, `Register.jsx`, `ForgotPassword.jsx`, `ResetPassword.jsx`)
- Shared visual pattern (duplicated manually in each file instead of using orphaned `AuthLayout.jsx`): centered `max-w-md` (`Login`, `ForgotPassword`, `ResetPassword`) or wider multi-field card (`Register.jsx`), `rounded-3xl bg-surface-container-lowest border border-surface-container shadow-atelier`.
- `Login.jsx`: Features `AuthMoodCharacter` emoji avatar reacting to focus/typing/password/success/error, logo, Bengali heading, checkout-redirect banner, password-reset success banner, info banner noting OTP login is unavailable, email/phone + password inputs (no show/hide toggle), `RecaptchaWidget`, submit CTA ("Enter Curatorial Dossier"), link to `/register`.
- `Register.jsx`: "Patron Guild Registration" copy, validates DOB on client + backend (minimum age 13), conditionally shows **Parent / Legal Guardian Details** for under-18 users (Father / Mother / Legal Guardian / Other + 3 notification checkboxes; **no OTP verification**), marketing & transactional consent preferences, `RecaptchaWidget`.
- `ForgotPassword.jsx`: Clean modern copy ("Forgot your password?"), email input + `RecaptchaWidget` + "Check your inbox" confirmation card.
- `ResetPassword.jsx`: Validates `uid`/`token` route params, password + confirm inputs **with Eye/EyeOff visibility toggles**, handles invalid/expired link state, auto-redirects to `/login?passwordReset=success` after 1.5s.

### 10. Account (`src/pages/Account.jsx`)
- `max-w-7xl`, header with pill ("Customer account"), italic serif greeting (`Welcome back, <name>`), Bengali tagline, `My Orders` & `Sign Out` buttons.
- 4-card KPI grid (`grid-cols-2 lg:grid-cols-4`): Orders placed, Poster units ordered, Saved in folio (wishlist), Account email (`bg-primary/10` accent card).
- 12-col body: `lg:col-span-8` Recent Orders (top 3 with links to `/my-orders/:id`), `lg:col-span-4` sidebar containing Account Profile summary, conditional **Parent / Legal Guardian** card with inline edit form (under-18 only, no OTP), **Communication Consents** toggle buttons (WhatsApp order updates, Email order updates, Collector Previews), and "Curator liaison" card (links to `/contact` redirect instead of `/contact-us`).

### 11. Wishlist (`src/pages/Wishlist.jsx`)
- `max-w-7xl`, header with heart icon + count, centered empty state, or 4-col grid (`grid-cols-1 sm:grid-cols-2 lg:grid-cols-4`) of inline custom product cards (does **not** reuse `ProductCard`), trash button overlay, raw `₹{product.price}` readout, and `Move to Bag` button (contains legacy `A2` size bug).

### 12. Informational & Legal Pages (`OurStory.jsx`, `FAQs.jsx`, `Contact.jsx`, `PrivacyPolicy.jsx`, `TermsConditions.jsx`, `ReturnRefundPolicy.jsx`, `ShippingPolicy.jsx`)
- `OurStory.jsx` (`/about-us`): `max-w-4xl`, candid solo-business mission from Rishra, 2×2 value cards, Official Business Information card, 3 CTAs.
- `FAQs.jsx` (`/faqs`): `max-w-4xl`, live client-side search filter over 8 hardcoded FAQs, expandable accordion cards (first item open by default), support CTA box.
- `Contact.jsx` (`/contact-us`): `max-w-7xl`, 12-col split (`lg:col-span-7` API-backed enquiry form with hidden `sr-only` `website_url` honeypot and confirmation state; `lg:col-span-5` Official Details card with direct Email/WhatsApp buttons + helpful policy links).
- Policy pages (`PrivacyPolicy`, `TermsConditions`, `ReturnRefundPolicy`, `ShippingPolicy`): All wrap content inside `PolicyLayout.jsx` (breadcrumb, header with dynamic `effective_date` fetched via `siteContentApi.getBlock()`, sticky left TOC + related policies + "Need Help?" card at `lg:col-span-3`, readable editorial article at `lg:col-span-9`). Notice `order-2 lg:order-1` puts sidebar below policy body on mobile.

---

## 4. Color Palette

Defined in `customer-frontend/tailwind.config.js` (Tailwind v3 custom theme).

### A. Brand & Semantic Tokens

| Role | Token | Hex | Usage |
|---|---|---|---|
| Primary | `primary` | `#c2652a` | Main CTAs, active tabs/pills, announcement bar, links, Bengali subheads |
| Primary Hover | `primary-hover` | `#a34e1c` | Button hover state |
| Primary Container | `primary-container` | `#e08850` | Container accents |
| Primary Fixed | `primary-fixed` | `#fbe8d8` | Light terracotta text over dark image overlays (`Collections`) |
| Primary Fixed Dim | `primary-fixed-dim` | `#f0a878` | Muted warm highlight |
| Primary Dark | `primary-dark` | `#8a4518` | Dark accent token (unused directly in gradients — CSS uses `#9f4518` instead) |
| Primary Light | `primary-light` | `#fdf3eb` | Soft terracotta tint |
| Secondary | `secondary` | `#78706a` | Muted warm slate (also used for "FREE" shipping / success notice in places) |
| Secondary Container | `secondary-container` | `#eae2da` | Eyebrow pills, Processing status badge |
| Secondary Dark / Light | `secondary-dark` / `secondary-light` | `#504840` / `#f5f1ec` | Slate shades |
| Tertiary | `tertiary` | `#8c3c3c` | Heritage crimson: wishlist active heart, badge count, promo discount text |
| Tertiary Container / Fixed / Dark | `tertiary-container` / `tertiary-fixed` / `tertiary-dark` | `#d47070` / `#fce0e0` / `#6e3030` | Crimson scale |
| Error | `error` / `error-container` | `#c0392b` / `#fce4e0` | Validation errors, destructive hover, cancelled status |

### B. Surfaces, Text, Borders & Accents

| Role | Token | Hex |
|---|---|---|
| Main Canvas / Background | `surface`, `surface-bright`, `background`, `canvas` | `#faf5ee` |
| Lowest Surface (Cards) | `surface-container-lowest` | `#ffffff` |
| Low Surface (Panels/Inputs) | `surface-container-low` | `#f6f0e8` |
| Default Container (Footer/Muted) | `surface-container` | `#f2ece4` |
| High / Variant Container | `surface-container-high`, `surface-variant` | `#ece6dc` |
| Highest Container | `surface-container-highest` | `#e6e0d6` |
| Dim Surface | `surface-dim` | `#dcd6cc` |
| Primary Body Text | `on-surface`, `on-background` | `#3a302a` |
| Secondary Body Text | `on-surface-variant` | `#605850` |
| Ink / Deep Black | `ink` | `#111111` |
| Outline / Strong Border | `outline` | `#9a9088` |
| Outline Variant / Card Border | `outline-variant` | `#d8d0c8` |
| Subtle Borders | `border` / `border-subtle` | `#e8e2d8` / `#f0ebe1` |
| Gold Accent Scale | `gold` / `gold-light` / `gold-dark` | `#c8a75d` / `#faf5eb` / `#9e803a` |
| Vermilion | `vermilion` | `#d62828` |

### C. Hardcoded / Off-Palette Colors Found in Source

| Location | Hardcoded Colors | Purpose |
|---|---|---|
| `src/index.css` `.btn-atelier-cta` & `.size-card-atelier` | `#9f4518`, `#a54a1c`, `#2d6a4f`, `#1b4332` | Gradient terracotta & success emerald buttons |
| `src/index.css` frame classes (unused) | `#6b4423`, `#1a1918`, `#c9a674`, `#b8974a`, `#ede8e0`, `#fbf9f5` | Physical picture frame & mat colors |
| `src/components/FrameVisualizer.jsx` | `#ede8df`, `#e4ded5`, `#d8d0c3`, `#543b27`, `#7a5839` | Room preview wall backgrounds & study desk |
| `src/components/DeliveryBoyAnimation.jsx` | `#3a302a`, `#9f4518`, `#c2652a`, `#e8b892`, `#f1c7a1`, `#7c3410`, `#d99b52`, `#8a5a2b`, `#faf5ee` | Inline SVG delivery runner & road dashes |
| Multiple JSX files | Tailwind `amber-*`, `emerald-*`, `orange-*`, `sky-*`, `rose-*`, `red-*`, `teal-*`, `stone-*`, `black/*`, `white/*` | Badges, alerts, status pills, gradients, modals (not mapped to semantic theme tokens) |
| `src/components/PosterArt.jsx` (unused) | `#6b4426`, `#1f1b18`, `#3a302a`, `#c2652a` | Legacy fallback poster frame |

---

## 5. Typography System

Loaded via Google Fonts in `customer-frontend/index.html` and mapped in `tailwind.config.js`:

| Token Class | Font Stack | Loaded Weights | Primary Role |
|---|---|---|---|
| `font-headline` | `'EB Garamond', Georgia, serif` | `400..800` (+ italic) | Page H1–H3, card titles, prices, curatorial copy |
| `font-display` | `'Playfair Display', 'EB Garamond', Georgia, serif` | `400..900` (+ italic) | Display serif token (rarely invoked directly; `Account.jsx` uses generic `font-serif`) |
| `font-body` / `font-sans` / `font-label` | `'Manrope', 'Plus Jakarta Sans', sans-serif` | `Manrope: 300–800`, `Plus Jakarta Sans: 400–700` | Body prose, buttons, labels, badges, nav links, uppercase tracked eyebrows |
| `font-bengali` | `'Noto Serif Bengali', serif` | `400, 600, 700` | Bengali taglines, poster subtitles, footer quote |
| *(Unused font loaded)* | `Material Symbols Outlined` | `100..700` | Loaded in `index.html:27` — **0 references anywhere in `src/`** |

### Typical Scale & Hierarchy
- **Body base:** `line-height: 1.5`, antialiased (`antialiased` on `body` & root wrapper), `12px–16px` (`text-xs sm:text-sm md:text-base` in editorial blocks; `text-[15px]` max in policy articles).
- **Hero H1:** `text-3xl sm:text-5xl lg:text-6xl leading-[1.15] tracking-tight font-normal`.
- **Standard Page H1:** `text-2xl sm:text-4xl lg:text-5xl font-normal` (`EB Garamond`).
- **Section H2:** `text-xl sm:text-3xl lg:text-4xl font-normal`.
- **Card Titles:** `text-sm sm:text-xl font-medium` (`ProductCard`), `text-lg sm:text-xl font-medium` (`Home` collections).
- **Micro-labels / Badges:** Heavy reliance on sub-12px text: `text-[7px]`, `text-[8px]`, `text-[9px]`, `text-[10px]`, `text-[11px]` with `uppercase tracking-wider` or `tracking-widest`.
- **Alignment:** Left-aligned for editorial, forms, and catalog; centered for auth cards, empty states, order confirmation, FAQ header, and `OurStory` header.

---

## 6. Layout and Spacing System

- **Outer Container Max Widths:**
  - Storefront / Catalog / Policies / Contact / Account / Footer / Navbar: `max-w-7xl mx-auto px-4 sm:px-8 lg:px-12` (1280px max).
  - Order List & Tracking Detail: `max-w-6xl` (uses undefined `.page-x` instead of `px-*`).
  - Order Details: `max-w-5xl` (uses undefined `.page-x`).
  - Our Story / FAQs / Order Confirmation: `max-w-4xl` (`OrderConfirmation` uses undefined `.page-x`).
  - Auth cards (`Login`, `ForgotPassword`, `ResetPassword`): `max-w-md`.
- **Global Top Offset:** `<main className="flex-grow w-full max-w-full pt-[104px] sm:pt-[116px]">` to clear fixed header (`announcement bar` + `h-16 sm:h-20` nav).
- **Section Vertical Spacing:** Typically `py-12 sm:py-20` on `Home.jsx`, `pb-16 sm:pb-20` or `pb-16 sm:pb-24` on inner pages, `mt-20` above `Footer`.
- **Card Padding & Gaps:** `p-4 sm:p-6` (standard cards), `p-5 sm:p-8` (feature/policy/contact containers), grid gaps `gap-3 sm:gap-6` (`Shop`) or `gap-5 sm:gap-6` (`Home`) or `gap-8 lg:gap-12` (two-column splits).
- **Border Radius Scale (`tailwind.config.js`):** `sm: 2px`, `DEFAULT: 4px`, `md: 6px`, `lg: 8px`, `xl: 12px`, `2xl: 16px`, `rounded-3xl: 24px` (default Tailwind), `full: 9999px`.
- **Custom Shadow Scale (`tailwind.config.js`):**
  - `shadow-atelier`: `0 20px 45px -15px rgba(24,20,15,0.08), 0 0 1px 1px rgba(24,20,15,0.04)`
  - `shadow-subtle`: `0 4px 20px -2px rgba(24,20,15,0.05)`
  - `shadow-float`: `0 30px 60px -20px rgba(194,101,42,0.12)`
  - `shadow-frame`: `0 22px 48px -12px rgba(17,17,17,0.22), 0 0 0 1px rgba(17,17,17,0.08)`
  - `shadow-glass`: `0 8px 32px 0 rgba(58,48,42,0.08)`
  - `shadow-nav`: `0 1px 8px rgba(58,48,42,0.04)`
- **Z-Index Layers:** Sticky shop bar `z-30`, Fixed Header/Drawers/Modals `z-50`, Cart Toast `z-[60]`, Order Truck Overlay `z-[70]`.
- **Overflow Guards:** `overflow-x: hidden` applied on `html`, `body`, `#root`, outer app shell, and nearly every page wrapper. Custom 6px subtle scrollbar defined in `src/index.css`.

---

## 7. Reusable Component Inventory

### A. Active Components (`src/components/`)

| Component | Lines | Responsibility | Key Props / State |
|---|---|---|---|
| `Navbar.jsx` | 408 | Fixed announcement bar, glass nav, category dropdown, mobile drawer, live search overlay | Uses `useCart`, `useAuth`, `useWishlist`, fetches `getAll()` & `getCategories()` |
| `Footer.jsx` | 188 | Global footer, Bengali quote, service highlights, official contact & policy links | Reads `OFFICIAL_BUSINESS` |
| `ProductCard.jsx` | 182 | Reusable artwork card with wishlist heart, badge, dynamic `From ₹...` price, quick-add default size button | `product` |
| `CartDrawer.jsx` | 501 | Slide-over shopping bag drawer, live sync, bulk tier prompts, size switcher, promo form | Uses `useCart`, `useAuth` |
| `CartToast.jsx` | 76 | Fixed top-right notification card after adding poster to bag | Uses `useCart` |
| `FrameVisualizer.jsx` | 254 | Room-scale preview (Clean Wall, Living Room, Study Room), size selector, close-up zoom modal | `product`, `selectedSize`, `setSelectedSize`, `availableSizes` |
| `PolicyLayout.jsx` | 154 | Shared breadcrumb, header, sticky TOC, related links & help sidebar for legal/policy pages | `title`, `metaDescription`, `eyebrow`, `subtitle`, `effectiveDate`, `lastUpdated`, `sections`, `children` |
| `OrderStatusTimeline.jsx` | 64 | Chronological event list for order status history + cancelled state banner | `status`, `statusHistory` |
| `DeliveryBoyAnimation.jsx` | 355 | Status-accurate visual stage (running SVG delivery boy only for `SHIPPED` / `OUT_FOR_DELIVERY`; icon stages for others) | `status`, `updatedAt`, `compact` |
| `CourierTrackingCard.jsx` | 104 | Courier name, copyable AWB number, delivery notes, validated `http/https` external tracking link | `order` |
| `OrderTruckOverlay.jsx` | 81 | Full-screen blocking modal with animated truck during live `POST` order creation | `stage` (`processing`/`confirmed`), `orderId` |
| `AuthMoodCharacter.jsx` | 86 | Reactive emoji avatar circle with caption & micro-animations on Login/Register | `mood`, `caption` |
| `CustomerRoute.jsx` | 29 | Route guard showing restore spinner during auth hydration or redirecting to `/login?redirect=...` | `children` |
| `RecaptchaWidget.jsx` | 118 | Google reCAPTCHA v2 checkbox wrapper + exported `requireRecaptchaToken()` helper | `onChange`, `resetSignal`, `className` |
| `SeoHead.jsx` | 133 | Dynamic `<title>`, meta description/robots/OG/Twitter, canonical link, deduplicated JSON-LD injector with cleanup | `title`, `description`, `canonicalPath`, `image`, `ogType`, `robots`, `schemas` |

### B. Unused / Legacy Components (`src/components/` — do NOT confuse with active system)

| File | Lines | Notes |
|---|---|---|
| `AuthLayout.jsx` | 53 | 0 imports; broken named import `{ Logo } from './Navbar.jsx'`; uses obsolete tokens (`bg-linen`, `terracotta`, `font-bangla`) |
| `Layout.jsx` | — | 0 imports (confirmed via exact import scan) |
| `PosterArt.jsx` | — | 0 imports; hardcoded legacy hex colors |
| `ui.jsx` | 111 | Imported **only** by unrouted `About.jsx`, `Faq.jsx`, `NotFound.jsx` |

### C. Unused Utilities / Data / CSS in `src/`
- `src/data/catalog.js` (42 lines), `src/services/catalog.js` (32 lines), `src/hooks/useFetch.js` (17 lines): only referenced by unrouted `Faq.jsx`.
- `src/utils/format.js` (21 lines): 0 imports.
- `src/App.css` (1 line): comment placeholder only.
- **11 unused custom CSS classes in `src/index.css`:** `.glass-card`, `.glass-panel`, `.glass-input`, `.gold-shimmer`, `.frame-teak`, `.frame-noir`, `.frame-oak`, `.frame-gold`, `.frame-canvas`, `.mat-board`, `.reveal-section` (0 JSX refs each). Only `.glass-nav` (1), `.btn-atelier-cta` (9), and `.size-card-atelier` (1) are actively used.

---

## 8. Responsive Design Analysis

### Configured Breakpoints
- **Standard Tailwind v3 breakpoints only:** `sm: 640px`, `md: 768px`, `lg: 1024px`, `xl: 1280px`, `2xl: 1536px`.
- **Missing `xs:` breakpoint:** `xs:` is used in **4 active files** (`CartDrawer.jsx:159`, `FrameVisualizer.jsx:70,72,74,76,128`, `Navbar.jsx:247`, `ProductDetail.jsx:604`), but `tailwind.config.js` does **not** define `screens.xs`. Every `xs:*` rule is silently ignored during CSS generation.

### Viewport Behavior Across Devices
- **Mobile (`< 640px`):**
  - Header switches to compact hamburger + logo + icon actions (`BAG` text hidden — intended at `< xs` but **permanently hidden on all viewports** because `xs:` is undefined!).
  - `Shop` uses a 2-column compact product grid; `Home`, `Wishlist`, and related products fall back to 1-column grids.
  - `Home` hero triptych constrains width (`max-w-[440px] overflow-hidden`) to avoid horizontal scroll.
  - `CartDrawer` occupies full viewport width (`w-screen max-w-full`).
  - `PolicyLayout` moves the TOC/help sidebar **below** main prose (`order-2 lg:order-1`).
  - **Broken mobile horizontal padding on 4 pages:** `OrderConfirmation`, `OrderTracking`, `MyOrders`, and `OrderDetails` rely exclusively on the undefined `.page-x` class, so content touches viewport edges at `< 1024px`.
  - **Potential mobile badge overlap:** `FrameVisualizer.jsx` renders the room selector toolbar at `absolute top-2 right-2` in the same corner as the poster's `{selectedSize.id} Poster` badge inside the inner frame (can overlap when A3 fills width on narrow screens).
- **Tablet (`640px–1023px`):**
  - `sm:` reveals 2-col card grids, larger padding (`px-8`), expanded header height (`116px`), Account icon pill (label still hidden until `xl:`).
  - `md:` reveals room-selector text labels in `FrameVisualizer`, 2-col `Collections` grid, announcement bar shipping notice.
- **Desktop (`>= 1024px`):**
  - Full horizontal nav replaces hamburger drawer; `lg:grid-cols-4` product & collections grids; 12-col split layouts for `Home` hero, `Home` visualizer spotlight, `ProductDetail`, `Checkout`, `OrderTracking`, `Account`, `Contact`, and `PolicyLayout`; sticky sidebars enabled (`lg:sticky lg:top-28` / `lg:top-32`).
  - `xl:` intended to show signed-in user's first name in `Navbar.jsx` (currently blank due to `user?.name` mismatch).

---

## 9. Customer Interaction and User Experience Analysis

- **Navigation:** Fixed header always accessible; `ScrollToTop` resets scroll on pathname change; mobile drawer and search modal close on backdrop click or link click (no `Escape` key listeners found in `Navbar` or `FrameVisualizer`).
- **Product Browsing & Discovery:** Live search preview in header overlay (client-side over first page of `productsApi.getAll()`) + server-side debounced search, multi-category URL-synced chips, sorting, and pagination on `/shop`.
- **Size & Pricing Feedback:** Real-time local paise-exact previews (`utils/posterPricing.js`) cross-checked against backend quotes (`productsApi.calculatePrice()`) on `ProductDetail`. Visual progress bar nudges customers toward the next global mixed-design bulk tier with a 1-click `Unlock` button. Animated price pops (`animate-price-pop`) communicate updates.
- **Add-to-Bag & Cart Controls:** Clicking `Add` on `ProductCard` adds default size (`A4` if available) and shows a toast (`CartToast`) rather than opening the drawer automatically. Clicking `Add to Bag` on `ProductDetail` plays ripple → spinner → green success state + toast. Cart Drawer/Page allow inline size switching (merging matching variants), quantity steppers, animated removal, and live backend price sync on open/focus/visibilitychange/60s timer.
- **Checkout Flow:** Authenticated-only; merges guest session cart into account localStorage cart on login. Requires explicit review checkbox (`reviewedQuote`) and Terms acceptance checkbox (`termsAccepted`), uses session-scoped UUID idempotency keys with automatic crash/reload recovery (`ordersApi.recoverOrder()`), and shows `OrderTruckOverlay` during real API call.
- **Auth Flow:** Password login only (with friendly emoji mood reactions and client-side reCAPTCHA v2). Registration dynamically validates DOB and displays guardian fields for ages 13–17 without OTP. Password reset supports full email → tokenized link → new password flow with visibility toggles.
- **Empty, Loading & Error States:** Consistent circular spinner + serif status line across loading views; structured `role="alert"` banners for API errors; friendly empty states with primary CTA back to `/shop` on `Cart`, `CartDrawer`, `Wishlist`, `MyOrders`, `Shop`, `CollectionDetail`.
- **Motion & Reduced-Motion Support:** All custom CSS keyframes in `src/index.css` are properly disabled under `@media (prefers-reduced-motion: reduce)`.
- **UX Friction Points Identified:**
  - `BENGAL10` announcement bar text looks clickable (`cursor-pointer underline`) but does nothing.
  - `CartDrawer` quick-add from `ProductCard` skips stock-limit feedback on the card itself.
  - `Wishlist` `Move to Bag` adds legacy `A2` size and removes from wishlist unconditionally.
  - `Navbar` calls `productsApi.getAll()` on mount purely for search previews (won't cover items beyond page 1 when catalog grows).

---

## 10. Frontend Technologies and Architecture

Verified directly from `customer-frontend/package.json` and `vite.config.js`:

| Category | Technology | Version |
|---|---|---|
| UI Framework | `react`, `react-dom` | `^19.3.1` |
| Routing | `react-router-dom` | `^7.18.5` |
| HTTP Client | `axios` | `^1.21.0` |
| Icon Library | `lucide-react` | `^1.70.0` |
| Styling | `tailwindcss` / `postcss` / `autoprefixer` | `^3.4.19` / `^8.5.32` / `^10.6.2` |
| Bundler & Build | `vite` / `@vitejs/plugin-react` | `^8.3.6` / `^6.2.1` |
| Linting | `eslint` + `react-hooks` + `react-refresh` | `^10.14.0` |
| Animation Library | **None** (pure CSS `@keyframes` in `src/index.css`) | — |
| State Management | **React Context API** (`AuthProvider` → `WishlistProvider` → `CartProvider`) | Built-in |
| UI Component Library | **None** (custom Tailwind components) | — |
| Build Pipeline | `node scripts/generate-sitemap.mjs && vite build` (`base: './'`) | — |

### Architecture Patterns
- **Context Hierarchy (`App.jsx`):** `AuthProvider` wraps `WishlistProvider` wraps `CartProvider`, allowing cart/wishlist identity switching & guest→account merge upon authentication.
- **Storage Partitioning (`utils/customerStorage.js`):** Guest cart/wishlist stored in `sessionStorage`; authenticated cart/wishlist/coupon stored per-user in `localStorage`; JWT access/refresh tokens stored in `sessionStorage` with in-memory copy and automatic rotating token refresh on `401` in `services/api.js`.
- **Code Splitting:** `Home`, `Shop`, `ProductDetail` eagerly bundled for LCP; all 21 other routed page components loaded via `React.lazy()` + `<Suspense fallback={<RouteFallback />}>`.
- **SEO & Config:** `SeoHead.jsx` injects route-level meta/OG/canonical/JSON-LD; `vite.config.js` aborts production builds if `VITE_RECAPTCHA_SITE_KEY` is missing; PostCSS is configured inline inside `vite.config.js` (making both `postcss.config.js` and `postcss.config.cjs` redundant duplicates).

---

## 11. Design Inconsistencies and Identified Problems

All issues below were verified from source code. **None have been modified.**

### Critical / Functional Bugs Affecting UI
1. **Broken Legacy Size in Wishlist (`Wishlist.jsx:12–18`):** `handleMoveToBag` hardcodes `{ id: 'A2', name: 'A2 Standard', dimensions: '18 × 24 in', priceMultiplier: 1.0 }` even though active sizes are `A5`, `A4`, `A3`. It also calls `removeFromWishlist(product.id)` without checking whether `addToCart()` returned `{ success: true }`.
2. **Stale Guardian Verification Block (`Checkout.jsx:232–233`):** Blocks order submission if `user?.isUnder18 && !user?.isGuardianVerified`, referencing removed guardian OTP verification (contradicting `Register.jsx` and `Account.jsx`).
3. **Blank User First Name in Header (`Navbar.jsx:235`):** Reads `user?.name?.split(' ')[0]`, but `api.js:520` maps `fullName: user.full_name` (no `name` property exists). Signed-in users see an empty span on `xl:` screens.
4. **No Catch-All 404 Route (`App.jsx`):** `NotFound.jsx` exists on disk but is unrouted; unknown URLs render an empty `<main>` area.
5. **Fake 5-Star Rating Rendering (`ProductDetail.jsx:321–327`):** When `product.rating` is truthy, renders 5 filled stars unconditionally regardless of the numeric rating value.
6. **Stale Legal Copy vs. Actual App Behavior (`PrivacyPolicy.jsx:90,179`, `TermsConditions.jsx:62`, `Footer.jsx:126`):** Still state guardian verification is required before checkout and describe Razorpay online payment, while `Checkout.jsx` explicitly has no payment gateway connected.
7. **Brand Voice & Factual Contradictions:** `Home.jsx`, `ProductDetail.jsx`, `Navbar.jsx` (mobile drawer), and `DeliveryBoyAnimation.jsx:255` claim `"ARCHIVAL ATELIER • CALCUTTA"`, `"300 GSM cotton rag"`, `"plantation teak frames"`, `"12-Color Giclée"`, `"Embossed Proof Seal"`, and `"Provenance Wax Seal"`, whereas `OurStory.jsx` states PeekPage is an independently operated solo store in **Rishra, West Bengal**, and `Checkout.jsx` confirms **frames and mats are disabled**. `Login.jsx` / `Register.jsx` use archaic `"Patron Guild"` / `"Curatorial Dossier"` / `"centenary drops"` phrasing while `ForgotPassword.jsx` / `ResetPassword.jsx` / `Account.jsx` use modern `"Sign in"` / `"Customer account"` phrasing.
8. **Dead Interactive Element (`Navbar.jsx:88–90`):** Announcement bar `USE CODE: BENGAL10` uses `cursor-pointer` and underline with no `onClick` handler (and `CartContext.jsx:25` also includes apparent typo `'PEEL10'`).

### Broken / Non-Generating Tailwind & CSS Classes
9. **Undefined `.page-x` Utility (`OrderConfirmation.jsx:60,88`, `OrderTracking.jsx:22,131`, `MyOrders.jsx:112`, `OrderDetails.jsx:111`):** Produces zero CSS — removes all horizontal padding on mobile/tablet order pages.
10. **Undefined `.scrollbar-none` Utility (`Shop.jsx:296`, `ProductDetail.jsx:732`):** Produces zero CSS — default scrollbars show on overflowed chip/tab strips.
11. **Uninstalled `tailwindcss-animate` Classes:** `animate-in`, `fade-in`, `zoom-in-95`, `slide-in-from-left` used in `FrameVisualizer.jsx:213`, `Navbar.jsx:262,323`, `FAQs.jsx:156`, `Login.jsx:132` without `tailwindcss-animate` in `package.json` or `tailwind.config.js` plugins — transitions do not animate.
12. **Undefined `xs:` Breakpoint:** Used in `CartDrawer.jsx:159`, `FrameVisualizer.jsx:70–76,128`, `Navbar.jsx:247`, `ProductDetail.jsx:604`. Notably permanently hides the `"BAG "` text in `Navbar`, `"Zoom In"` text in `FrameVisualizer`, and `"Full Bag"` link in `CartDrawer` across **all** screen sizes.
13. **Non-Default Tailwind v3 Spacing / Opacity / Shadow Classes (no CSS generated):**
    - Spacing: `h-22`, `w-18`, `h-26` (`CartDrawer.jsx:28,245`, `Cart.jsx:96,97`), `sm:h-18`, `sm:w-18` (`AuthMoodCharacter.jsx:45`), `py-0.2` (`FrameVisualizer.jsx:187`, `Checkout.jsx:471`, `OrderDetails.jsx:218,222`).
    - Opacity: `bg-surface/98` (`CartDrawer.jsx:125`, `Navbar.jsx:153`), `bg-primary/8` (`MyOrders.jsx:255`, `ProductDetail.jsx:415`), `bg-primary/12` (`CartDrawer.jsx:130`, `DeliveryBoyAnimation.jsx:241`, `orderStatus.js:8`).
    - Shadow: `shadow-xs` (`CartDrawer.jsx:304`, `FrameVisualizer.jsx:145`, `Cart.jsx:283`, `Home.jsx:315`, `ProductDetail.jsx:606`, `Register.jsx:733`, `Shop.jsx:310,326`).
14. **Dead `dark:` Classes (`Account.jsx:397,471,520,535,550`):** `darkMode: "class"` is configured but no dark theme exists.

### Visual, Layout & Performance Inconsistencies
15. **Responsive Grid Mismatch:** `Shop.jsx` uses 2 columns on mobile (`grid-cols-2`), while `Home.jsx`, `Wishlist.jsx`, `CollectionDetail.jsx`, and `ProductDetail.jsx` related items use 1 column on mobile (`grid-cols-1`).
16. **Inconsistent Sticky Header Offsets:** `Shop.jsx` sticky bar uses `top-16 sm:top-20` (sits behind the fixed announcement bar portion of the `104px/116px` header!), while `Cart.jsx` uses `lg:top-32`, and `Checkout.jsx` / `PolicyLayout.jsx` use `lg:top-28`.
17. **Potential Overlay Overlap (`FrameVisualizer.jsx:117,135`):** Room selector pills and `{selectedSize.id} Poster` badge both anchor to `top-2 right-2` and can collide on narrow viewports with A3 scale.
18. **Duplicate UI & Config Files:** Two PostCSS configs (`postcss.config.js` & `postcss.config.cjs`) plus inline PostCSS in `vite.config.js`; `Wishlist.jsx` re-implements its own card instead of reusing `ProductCard.jsx`; `Login`, `ForgotPassword`, `ResetPassword` duplicate the auth card wrapper; orphaned legacy files (`About.jsx`, `Faq.jsx`, `OrderSuccess.jsx`, `NotFound.jsx`, `AuthLayout.jsx`, `Layout.jsx`, `PosterArt.jsx`, `ui.jsx`, `data/catalog.js`, `services/catalog.js`, `hooks/useFetch.js`, `utils/format.js`); 11 unused custom CSS classes in `src/index.css`.
19. **Wasted Network & Data Requests:** `index.html:27` loads `Material Symbols Outlined` font with 0 usages; `ProductCard.jsx:64` swaps to `product.hoverImage` which `api.js:243` sets identical to `product.image`; `Navbar.jsx:40` fetches `productsApi.getAll()` on every mount/price revision.
20. **Hardcoded Formatting & Redirect Links:** `Wishlist.jsx:104`, `Navbar.jsx:373`, and `FrameVisualizer.jsx:197` render raw `₹{price}` instead of `formatINRPrice()`; `Account.jsx:570` links to `/contact` (redirect) instead of `/contact-us`; `FAQs.jsx:29` and `Contact.jsx:55` hardcode contact strings instead of using `OFFICIAL_BUSINESS`.
21. **Desktop `Collections` Nav Inaccessibility (`Navbar.jsx:127–148`):** When backend categories load, clicking `Collections` is replaced by a `Categories` dropdown linking only to `/shop` and `/shop?category=...`, leaving no header link to `/collections` on desktop.
22. **Off-Palette Colors & Inconsistent Buttons:** Heavy mix of raw Tailwind `emerald-*`, `amber-*`, `sky-*`, `orange-*`, `stone-*` plus hardcoded hexes in `FrameVisualizer.jsx` and `DeliveryBoyAnimation.jsx`. Primary CTAs mix `.btn-atelier-cta` (gradient + sheen) with flat `bg-primary` buttons across pages.
23. **Typography Micro-sizes & Generic Font Fallbacks:** Widespread `text-[7px]–[10px]` labels hurt legibility; `Account.jsx:326` uses `font-serif` instead of `font-headline` / `font-display`.

### Accessibility Issues
24. **Non-semantic Clickable `<div>` (`Navbar.jsx:354`):** Live search suggestion rows use `<div onClick={...}>` with no `role`, `tabIndex`, or keyboard handler.
25. **Missing `aria-label` on Icon-Only Buttons:** Mobile drawer close button (`Navbar.jsx:272`), search modal close button (`Navbar.jsx:339`), share button (`ProductDetail.jsx:697` — `title` only), wishlist remove button (`Wishlist.jsx:80` — `title` only), room selector buttons (`FrameVisualizer.jsx:148` — `title` only on mobile when text hidden), close button in `FrameVisualizer` zoom modal lacks `aria-modal`/`role="dialog"` and `Escape` handler.
26. **Missing ARIA State Attributes:** `FAQs.jsx:138` accordion button lacks `aria-expanded` & `aria-controls`; `ProductCard.jsx:104` wishlist heart always reads `"Save to Wishlist"` without toggling state or `aria-pressed`; `Account.jsx:507–556` consent toggle buttons lack `role="switch"` and `aria-checked`; `Account.jsx:406–456` guardian edit form `<label>` tags lack `htmlFor`/`id` bindings; `Login.jsx` password input lacks show/hide toggle (unlike `ResetPassword.jsx`).
27. **Low Contrast / Decorative Focus Rings:** `Navbar.jsx:104` hamburger and `FAQs.jsx:138` accordion use `focus:outline-none` without a `focus-visible:` replacement ring.

---

## 12. Screenshot References

Live browser screenshots were **not** captured during this analysis because this is a static source-code inspection task and no live development servers (Django backend / Vite dev server) were started. No screenshot folders or image assets were created or altered.

**Recommended pages to capture when a visual QA pass is run:**
- Homepage (`/`) — desktop & 390px mobile
- Shop Catalog (`/shop`) — desktop & mobile (checking sticky bar offset & 2-col grid)
- Product Detail (`/product/:id`) — desktop & mobile (checking `FrameVisualizer` badge overlap)
- Cart Drawer & Full Cart (`/cart`)
- Checkout (`/checkout`)
- Login (`/login`), Register (`/register` with under-18 guardian section expanded)
- Account (`/account`), My Orders (`/my-orders`), Order Tracking (`/order-tracking/:id`) — specifically inspect missing `.page-x` mobile padding

---

## 13. Important Frontend File Paths and Component Locations

Base root: `d:\Coding\projects\Bagui\Design 4\bengali-poster-store\customer-frontend\`

| Category | File Path | Purpose |
|---|---|---|
| Entry & HTML | `index.html`, `src/main.jsx`, `src/App.jsx` | Fonts, meta tags, router, providers, lazy loading |
| Build & Styling Config | `package.json`, `vite.config.js`, `tailwind.config.js`, `postcss.config.js`, `postcss.config.cjs`, `eslint.config.js` | Dependencies, theme tokens, build rules |
| Stylesheets | `src/index.css` (478 lines), `src/App.css` (1 line placeholder) | Tailwind layers, glass/frame classes, keyframes, reduced-motion |
| State Contexts | `src/context/AuthContext.jsx`, `src/context/CartContext.jsx`, `src/context/WishlistContext.jsx` | Session auth, cart & live pricing sync, wishlist |
| API & Storage | `src/services/api.js`, `src/utils/customerStorage.js` | Axios client, JWT rotation, API adapters, storage keys |
| Business & Pricing Utils | `src/utils/posterPricing.js`, `src/utils/orderStatus.js`, `src/utils/businessInfo.js`, `src/utils/customerValidation.js`, `src/utils/recaptcha.js`, `src/utils/safeRedirect.js` | Paise-exact pricing, order status map, official contact constants, validation, redirect safety |
| Active Components | `src/components/{Navbar,Footer,ProductCard,CartDrawer,CartToast,FrameVisualizer,PolicyLayout,OrderStatusTimeline,DeliveryBoyAnimation,CourierTrackingCard,OrderTruckOverlay,AuthMoodCharacter,CustomerRoute,RecaptchaWidget,SeoHead}.jsx` | Core UI & layout components |
| Active Pages | `src/pages/{Home,Shop,ProductDetail,Collections,CollectionDetail,Cart,Checkout,OrderConfirmation,OrderTracking,MyOrders,OrderDetails,Login,Register,ForgotPassword,ResetPassword,Account,Wishlist,OurStory,FAQs,Contact,PrivacyPolicy,TermsConditions,ReturnRefundPolicy,ShippingPolicy}.jsx` | 24 unique routed page components (27 route entries incl. 2 redirects and 2 paths sharing `OrderTracking.jsx`) |
| Public Assets | `public/{logo.png,logo-badge.png,logo-square.png,favicon.svg,icons.svg,robots.txt,sitemap.xml,llms.txt}`, `public/posters/*` | Static branding, SEO files, sample poster images |
| Unrouted / Legacy Files | `src/pages/{About,Faq,NotFound,OrderSuccess}.jsx`, `src/components/{AuthLayout,Layout,PosterArt,ui}.jsx`, `src/data/catalog.js`, `src/services/catalog.js`, `src/hooks/useFetch.js`, `src/utils/format.js` | Legacy remnants — safe candidates for later cleanup review |

---

## 14. Overall Design Summary

PeekPage's customer-facing storefront has a **strong, cohesive visual foundation**: an inviting warm archival paper palette (`#faf5ee` + `#c2652a` + `#3a302a`), well-chosen editorial serif + geometric sans + Bengali serif typography, solid SEO/JSON-LD engineering (`SeoHead.jsx`), clean React Context separation with guest-to-account cart/wishlist merging, paise-accurate backend-synchronized bulk pricing, thoughtful reduced-motion support, and honest fulfilment animations (`DeliveryBoyAnimation.jsx`, `OrderTruckOverlay.jsx`).

However, the codebase reflects **multiple overlapping iterations** that left behind notable polish, consistency, and correctness gaps:
1. **CSS/Tailwind drift:** Missing `.page-x`, `.scrollbar-none`, `xs:` breakpoint, `tailwindcss-animate` plugin, and several non-default Tailwind v3 spacing/opacity/shadow classes silently drop styles and remove mobile padding on 4 order pages.
2. **Stale business/feature assumptions:** Wishlist's hardcoded `A2` size, `Checkout.jsx`'s stale guardian OTP block, policy pages referencing Razorpay/guardian verification, and luxury "Calcutta Atelier / teak frame / 300 GSM" marketing copy conflicting with `OurStory.jsx` (solo store in Rishra) and unframed-only checkout.
3. **Orphaned legacy files & minor runtime/a11y bugs:** `user?.name` blank header label, missing 404 route, duplicate PostCSS configs, unused `Material Symbols` font, 11 unused CSS classes, and several keyboard/ARIA gaps (`<div onClick>` search items, missing `aria-label`s and `aria-expanded`).

Resolving those targeted cleanup items in a future implementation phase—without altering the core warm cream-and-terracotta design identity—will bring the storefront to a clean, consistent, production-grade state.
