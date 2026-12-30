# PeekPage Testing & Verification Report

## 1. Environment Note

Direct TCP connections from the sandbox to host PostgreSQL (`localhost:5432`) time out, so Django tests ran against in-memory SQLite (`backend/config/test_sqlite_settings.py`, which disables legacy PostgreSQL-only migration SQL). Frontend production bundles were compiled with Vite.

---

## 2. Backend Automated Tests (`apps.merchandise.tests`)

Command:
```powershell
.\.venv\Scripts\python.exe manage.py test apps.merchandise.tests --settings=config.test_sqlite_settings --noinput -v 2
```

**Result: `Ran 12 tests in 1.066s — OK` (12 PASSED, 0 FAILED, 0 ERRORS)**

| Test Case | Status | What It Verified |
|---|---|---|
| `test_exact_reference_price_chart_matrix_and_size_isolation` | PASS | A5 (1=₹59, 3=₹59, 4=₹49, 6=₹49, 7=₹39), A4 (1=₹69, 4=₹59, 7=₹49), A3 (1=₹149, 4=₹129, 7=₹109), and no cross-size pooling |
| `test_quantity_tiers_update_dynamically_for_unframed` | PASS | Dynamic unit price, total, and savings recalculation across tiers |
| `test_framed_poster_applies_quantity_tier_plus_frame_charge` | PASS | `ADDITIONAL` mode framed posters receive quantity tier discount + frame charge |
| `test_total_frame_pricing_mode_and_historical_snapshot_preservation` | PASS | `TOTAL` mode charges fixed framed price; historical `OrderItem` snapshot unchanged after admin profile update |
| `test_profile_isolation_and_non_default_profile_sync` | PASS | Non-default profile applies its own tiers without pooling with default profile; edits bump `pricing_version` |
| `test_special_override_ignores_global_tiers` | PASS | `SPECIAL` override stays fixed regardless of quantity |
| `test_unified_pricing_endpoint_and_cost_price_hidden` | PASS | `POST /api/pricing/calculate/` accurate; `cost_price` omitted on public API |
| `test_merchandise_upload_formats_svg_security_and_validation` | PASS | No image, single JPEG, single PNG, single WebP, multi-image, `.svg` rejected with filename, disguised SVG `.png` rejected, duplicate SKU, negative price, missing title, variations |
| `test_merchandise_variation_pricing_stock_and_privacy` | PASS | Variant price override, out-of-stock blocking, `cost_price` hidden on product & variants |
| `test_mixed_cart_never_mixes_merchandise_into_poster_bulk_pool` | PASS | 2 posters + 2 tees does NOT trigger poster 3+ bulk tier |
| `test_unified_homepage_endpoint_returns_both_types` | PASS | `GET /api/homepage/products/?limit=4` returns both `POSTER` & `MERCHANDISE` + `pricing_version` |
| `test_invoice_and_recycle_bin_restore_work_for_merchandise` | PASS | Invoice subtotal accuracy, Recycle Bin soft delete/restore, cancellation restores variant stock |

---

## 3. Frontend Production Builds

- **Customer Frontend** (`vite build` with offline sitemap & test reCAPTCHA key): **`✓ 2193 modules transformed. ✓ built in 1.07s`** (0 errors)
- **Admin Panel** (`npm.cmd run build`): **`✓ 1701 modules transformed. ✓ built in 3.26s`** (0 errors)

---

## 4. Remaining Live-Environment Checks

1. Run `.\.venv\Scripts\python.exe manage.py migrate` against live PostgreSQL and execute the read-only verification queries in `PEEKPAGE_PRICING_AND_MERCHANDISE_FIX_SQL.md`.
2. In the browser with Django + PostgreSQL + MongoDB running:
   - Create a merchandise product with a single JPEG/PNG/WebP image, with multiple images, and verify an `.svg` file shows the explicit security message **inside** the modal.
   - Verify live poster bulk discount indicators on Product Detail, Quick View, Cart, Checkout, Order Details, and PDF Invoice.
   - Complete one mixed poster + merchandise order via COD and one via Razorpay Test Mode.
