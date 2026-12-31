# PeekPage – Quick View Image Fix, Admin-Uploaded Framed Image & Admin Session Timeout Report

**Date:** 2026-12-31  
**Workspace:** `d:\Coding\projects\Bagui\Design 4\bengali-poster-store\`

## 1. Root Cause of Broken Quick View Images

Two issues caused broken / cropped images in Quick View:
1. **Relative `/media/...` URLs overwriting working absolute URLs:**
   - `PosterSerializer` returned absolute URLs (`http://127.0.0.1:8000/media/posters/...`), so product cards worked.
   - When Quick View opened, `GET /api/products/<id>/purchase-options/` called `build_poster_purchase_options(...)` **without `request`**, returning relative URLs (`/media/posters/...` and `/media/posters/framed/...`).
   - `QuickViewModal.jsx` prioritized `purchaseOptions.image_url` over `product.image`. Because `customer-frontend/vite.config.js` has no `/media` proxy, the browser requested `http://localhost:5173/media/...` (404) and rendered a broken image.
2. **Stuck error state & cropping:**
   - `QuickViewModal.jsx` used a boolean `imageFailed` state instead of tracking `failedImageSrc`, and used `object-cover` (cropping artwork) instead of `object-contain`.

### Note on Production Media Serving
`backend/config/urls.py` serves `MEDIA_URL` directly only when `settings.DEBUG` is `True`. In production (`DEBUG=False`), configure nginx / CDN to serve `MEDIA_ROOT` at `/media/` with proper cache headers.

## 2. Image Upload Changes (Admin Panel)

The existing `Poster.image` and optional `Poster.framed_image` schema and upload API (`productManagementApi.js` → `image`, `framed_image`, `remove_framed_image`) were reused without duplicating models or endpoints.

Updated `admin-panel/src/components/ProductModal.jsx`:
- **Image 1 — Unframed Poster Image**: clearly labeled as shown when customers select Unframed, preview switched to `object-contain`.
- **Framed Product Image** (optional): clearly labeled to upload the actual framed photo with zero artificial borders, preview switched to `object-contain`, retaining existing JPG/PNG/WebP + 10 MB validation, preview, Replace, and Remove actions.
- Added safe recoverable `sessionStorage` draft persistence (`peekpage_draft_poster_<id|new>`) for text form fields with a **Restore Draft** / **Discard** banner, cleared on successful save.

## 3. Database / Model / API Changes

- **PostgreSQL / Django Models:** **No new migrations or manual SQL required.** The existing `Poster.image` (`posters/`) and optional `Poster.framed_image` (`posters/framed/`) columns already exist in `backend/apps/products/models.py`.
- **API Changes:**
  - `build_poster_purchase_options(..., request=None)` in `backend/apps/products/pricing_profiles_service.py` now resolves `image_url` and `framed_image_url` to absolute URLs when `request` is passed.
  - `PublicPosterPurchaseOptionsView` and `PublicCollectionDetailView` in `backend/apps/products/extended_views.py` pass `request=request`.
  - When `framed_image` is not uploaded, `purchase-options` returns `framed_image_url: ""` (never substituting the unframed image URL).
  - Existing `resolve_single_line_price` order snapshot behavior remains backward compatible (verified by `test_collection_framed_content.py`).

## 4. How Framed Images Are Stored

- Unframed poster images: `media/posters/<uuid>.<ext>` via `poster_image_upload_to`.
- Optional framed product images: `media/posters/framed/<uuid>.<ext>` via `poster_framed_image_upload_to`.
- Both validate actual image format via Pillow (`PIL.Image.open`) and stay optional so existing single-image products are unaffected.

## 5. How Customers Switch Images

- **`QuickViewModal.jsx`**:
  - Resolves URLs through `resolveMediaUrl()` (handles relative `/media/...` paths defensively using `VITE_API_URL` origin).
  - **Unframed** → displays exact admin-uploaded `unframedImg` with `object-contain`, loading indicator, and smooth opacity transition.
  - **Framed** → displays exact admin-uploaded `framedImg` with `object-contain`.
  - **Missing framed image** → displays **no artificial border**, **no broken image**, and **no misleading unframed image**; renders: `"Framed product preview is currently unavailable."` (while keeping the authoritative framed price unchanged).
- **`FrameVisualizer.jsx`** (Product Detail page):
  - Same exact behavior: shows admin-uploaded `framedImage` when `isFramed` is true, renders `"Framed product preview is currently unavailable."` if missing, uses `object-contain`, and removes the white paper-mat padding when `isFramed` is true.
- **Cart / Full Cart / Checkout / Orders:** Continue to preserve `selected_image_url` / `framedImage` from the backend resolver and `transformPoster` (now normalized via `resolveMediaUrl`).

## 6. Confirmation: Zero Artificial Frame Borders Generated

All simulated CSS frame borders were removed:
- `QuickViewModal.jsx`: removed `border-[6px] border-ink/90 ring-2 ring-gold/40`.
- `PosterArt.jsx`: removed `border-[10px] border-[#6b4426]` and `border-[10px] border-[#1f1b18]`.
- `FrameVisualizer.jsx`: removed white mat padding (`p-[4px] sm:p-[6px] ring-1 ring-black/10`) for framed product photos.
- Static verification (`Select-String` across `customer-frontend/src`) confirmed **0** remaining matches for `border-[4|5|6|8|10|12]px`, `ring-gold/40`, or `border-[#6b4426]`.

## 7. Authentication Architecture Identified

- **MongoDB-isolated custom admin authentication** (`backend/apps/admin_auth/`).
- Credentials & audit logs stored in MongoDB (`admin_users`, `admin_audit_logs`).
- Authenticated via an **HttpOnly HS256 JWT cookie** (`peekpage_admin_access`, path `/api/`, dedicated `ADMIN_JWT_SIGNING_KEY`, CSRF enforced on mutations, `token_version` revocation).
- Previously defaulted to a hard `30`-minute JWT lifetime (`ADMIN_ACCESS_TOKEN_LIFETIME_MINUTES = 30`) with no server-side inactivity tracking or keepalive endpoint.

## 8. 90-Minute Session Timeout Implementation

- **`backend/config/settings.py` & `.env.example`:** Updated default `ADMIN_ACCESS_TOKEN_LIFETIME_MINUTES` from `30` to **`90`** (`5400` seconds).
- **MongoDB-backed inactivity tracking (`views.py`, `permissions.py`, `urls.py`):**
  - On login (`POST /api/admin-portal/login/`): generates a unique `active_session_id` (`sid` claim in JWT), truncates timestamps to whole seconds (matching JWT `exp`), persists `active_session_id`, `session_last_activity_at`, and `session_expires_at` (`now + 90m`) on the MongoDB admin document, and returns `session_expires_at`, `server_time`, and `inactivity_timeout_seconds`.
  - On protected requests (`IsMongoDBAdminAuthenticated`): enforces `sid` match, `token_version`, JWT `exp`, and `now < session_expires_at`. **Does NOT extend inactivity on GET / background polling** (e.g., `Header.jsx` 30s notification polling or `verify/`).
  - On `GET /api/admin-portal/verify/`: returns current `session_expires_at`, `server_time`, and `inactivity_timeout_seconds` without extending the session.
  - On **`POST /api/admin-portal/session/activity/`** (`AdminSessionActivityView`): atomically verifies `session_expires_at > now` before extending by 90 minutes and re-issuing the HttpOnly cookie. Expired sessions are rejected and **cannot** be extended.
  - On logout (`POST /api/admin-portal/logout/`): increments `token_version` and `$unset`s `active_session_id`, `session_last_activity_at`, and `session_expires_at`.
- **Important DRF 403 Expiry Catch:** Because `authentication_classes = []` on admin views, DRF converts `AuthenticationFailed` into HTTP **`403 Forbidden`** (not `401`). Updated `admin-panel/src/services/api.js` and `AdminAuthContext.jsx` to catch expired-session `403` responses (matching server detail messages) so expired sessions cleanly redirect to `/login`.

## 9. Live Countdown Timer Implementation

- Added unobtrusive **`Admin Session: HH:MM:SS`** pill in `admin-panel/src/components/Header.jsx` (`tabular-nums`, matching the existing admin theme, shifting to amber/orange/red at 15m/5m/1m).
- Reconciled with server time via `serverOffsetMs = serverTimeMs - Date.now()` so client clock skew cannot break or bypass expiry.
- Multi-tab sync via `BroadcastChannel('peekpage_admin_session')` + `localStorage` fallback (`peekpage_admin_session_sync`): shares only `{ type, expiresAt, serverOffsetMs, ts }` — never tokens. Manual logout or expiry in one tab immediately logs out all tabs.
- Genuine DOM activity (`pointerdown`, `keydown`, `wheel`, `touchstart`, `submit`) triggers throttled `POST /api/admin-portal/session/activity/` (at most once per 60 seconds). Background API polling never calls it.

## 10. Warning & Unsaved-Work Behavior

- **`admin-panel/src/components/AdminSessionWarning.jsx`** (non-blocking banner directly under `<Header />`):
  - **15 min remaining:** `"Your admin session will expire in 15 minutes due to inactivity. Please save your work."`
  - **5 min remaining:** `"Your admin session will expire in 5 minutes. Save your changes to avoid losing your work."`
  - **1 min remaining:** `"Your admin session is about to expire. Please save your work."`
  - Includes **`Continue Working`** button (validates & extends only active server sessions) and shows an unsaved-changes alert when dirty fields exist.
- Automatic unsaved-change detection (`input` / `change` / `submit` inside `<main>` or `[role="dialog"]`) activates a `beforeunload` warning while unsaved changes exist.
- On automatic expiry: logs out, redirects to `/login`, and displays `"Your admin session expired due to inactivity. Please sign in again."` (noting preserved local drafts when present, without exposing sensitive data).
- `ProductModal.jsx` persists unsaved text fields in `sessionStorage` with **Restore Draft** / **Discard** options and clears the draft after server save succeeds.

## 11. Security Validation

- MongoDB admin auth and customer auth remain completely separate.
- Access tokens remain strictly in HttpOnly cookies; zero tokens are stored in `localStorage`, `BroadcastChannel`, or logs.
- Expired sessions, mismatched `sid`, and revoked `token_version` cannot access protected endpoints or extend sessions.
- Client-side timer manipulation cannot bypass server-side JWT `exp` or MongoDB `session_expires_at`.
- CSRF protection remains enforced on `POST /api/admin-portal/session/activity/`.

## 12. Tests & Builds Performed

| Check | Result |
| --- | --- |
| `apps.admin_auth.test_session_timeout` (7 tests — 90m default, polling doesn't extend, activity extends, expired rejected/unextendable, expired JWT rejected, mismatched `sid` rejected, logout clears metadata) | **7/7 PASSED** |
| `apps.products.test_quickview_images` (2 tests — absolute unframed/framed URLs, missing framed image returns `""` not unframed) | **2/2 PASSED** |
| `apps.products.test_bundle_and_framed_upload` + `apps.products.test_collection_framed_content` (12 tests) | **12/12 PASSED** (21/21 total in `3.738s`) |
| Frontend helper Node.js assertions (`formatSessionDuration`, `getWarningLevel` thresholds 15m/5m/1m/expired, `resolveMediaUrl`) | **16/16 PASSED** |
| Artificial frame border scan (`Select-String` across `customer-frontend/src`) | **0 matches** |
| `customer-frontend` production build (`vite.cmd build`) | **PASSED** (`2193 modules`, `855ms`) |
| `admin-panel` production build (`npm.cmd run build`) | **PASSED** (`1702 modules`, `1.24s`) |

## 13. Files Modified / Created

**Modified:**
- `backend/apps/products/pricing_profiles_service.py`
- `backend/apps/products/extended_views.py`
- `backend/config/settings.py`
- `backend/.env.example`
- `backend/apps/admin_auth/permissions.py`
- `backend/apps/admin_auth/views.py`
- `backend/apps/admin_auth/urls.py`
- `customer-frontend/src/services/api.js`
- `customer-frontend/src/components/QuickViewModal.jsx`
- `customer-frontend/src/components/FrameVisualizer.jsx`
- `customer-frontend/src/components/PosterArt.jsx`
- `admin-panel/src/services/adminAuthApi.js`
- `admin-panel/src/services/api.js`
- `admin-panel/src/context/AdminAuthContext.jsx`
- `admin-panel/src/components/Header.jsx`
- `admin-panel/src/components/ProductModal.jsx`
- `admin-panel/src/App.jsx`
- `admin-panel/src/pages/AdminLogin.jsx`

**Created:**
- `admin-panel/src/components/AdminSessionWarning.jsx`
- `backend/apps/admin_auth/test_session_timeout.py`
- `backend/apps/products/test_quickview_images.py`
- `PEEKPAGE_QUICK_VIEW_IMAGE_AND_ADMIN_SESSION_REPORT.md`

## 14. Remaining Notes / Issues

- **Pre-existing unrelated test failure:** 5 tests in `apps.admin_auth.tests.MongoAdminAuthenticationTests` return `400` because they predate the calculation CAPTCHA requirement on `POST /api/admin-portal/login/` and do not send/mock CAPTCHA. They were left untouched to stay within task scope.
- **Interactive browser verification:** Live multi-tab browser checks, mobile/desktop visual inspection of uploaded framed images, and real MongoDB/PostgreSQL integration verification were not executed inside this sandbox because local servers, MongoDB, and PostgreSQL (`localhost:5432`) are not reachable here.
