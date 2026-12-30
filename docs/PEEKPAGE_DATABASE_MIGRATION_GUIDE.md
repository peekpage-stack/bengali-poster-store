# PeekPage Database Migration Guide

## 1. Summary

All schema changes for the **Poster Pricing Fix** and **Merchandise Marketplace** are safely handled by standard **Django Migrations**.

- **No manual SQL execution is required** to apply these changes.
- **No existing tables are dropped.**
- **No existing customer, poster, category, collection, or order records are deleted or modified destructively.**
- **MongoDB (admin authentication) requires zero schema or data changes.**

---

## 2. Django Migrations to Apply (`manage.py migrate`)

Run the following command from `bengali-poster-store/backend/`:

```powershell
# Activate virtualenv (Windows PowerShell)
.\.venv\Scripts\python.exe manage.py migrate merchandise
.\.venv\Scripts\python.exe manage.py migrate orders
.\.venv\Scripts\python.exe manage.py migrate recycle_bin
```

Or simply apply all pending migrations together:

```powershell
.\.venv\Scripts\python.exe manage.py migrate
```

### Migrations Created

| App | Migration File | Purpose |
|---|---|---|
| `merchandise` | `apps/merchandise/migrations/0001_initial.py` | Creates `merchandise_category`, `merchandise_product`, `merchandise_product_image`, `merchandise_product_variant`, `merchandise_stock_movement`, plus all constraints & indexes |
| `orders` | `apps/orders/migrations/0019_orderitem_merchandise_product_and_more.py` | Adds `product_type` (default `'POSTER'`), nullable `merchandise_product` FK, nullable `merchandise_variant` FK, `merchandise_variant_snapshot` (JSONB), `merchandise_sku`, and makes `poster` FK nullable for merchandise lines |
| `recycle_bin` | `apps/recycle_bin/migrations/0002_alter_recyclebinentry_item_type.py` | Expands `item_type` choices to include `MERCHANDISE_CATEGORY` and `MERCHANDISE_PRODUCT` (metadata-only choice change) |

---

## 3. Manual SQL Required?

**None.** Django's `manage.py migrate` safely applies all table creations, column additions, foreign keys, check constraints, and indexes inside transactions on PostgreSQL.

> **DO NOT** run destructive SQL (`DROP TABLE`, `TRUNCATE`, or `DELETE FROM orders_orderitem`).

---

## 4. Reference PostgreSQL Inspection / Verification Queries

After running `manage.py migrate`, run these read-only queries in PostgreSQL to confirm everything succeeded:

```sql
-- 1. Verify merchandise tables exist
SELECT table_name
FROM information_schema.tables
WHERE table_schema = 'public'
  AND table_name LIKE 'merchandise_%'
ORDER BY table_name;

-- 2. Verify new OrderItem columns (all existing rows default to product_type = 'POSTER')
SELECT column_name, data_type, is_nullable, column_default
FROM information_schema.columns
WHERE table_name = 'orders_orderitem'
  AND column_name IN (
    'product_type',
    'poster_id',
    'merchandise_product_id',
    'merchandise_variant_id',
    'merchandise_variant_snapshot',
    'merchandise_sku'
  )
ORDER BY column_name;

-- 3. Confirm zero existing order items were lost or altered improperly
SELECT product_type, COUNT(*)
FROM orders_orderitem
GROUP BY product_type;

-- 4. Verify Django migration records are applied
SELECT app, name, applied
FROM django_migrations
WHERE (app = 'merchandise' AND name = '0001_initial')
   OR (app = 'orders' AND name = '0019_orderitem_merchandise_product_and_more')
   OR (app = 'recycle_bin' AND name = '0002_alter_recyclebinentry_item_type')
ORDER BY app, name;
```

---

## 5. Exact Generated SQL Preview (Optional)

Once PostgreSQL is reachable from your shell, you can inspect the exact SQL Django will execute before migrating:

```powershell
.\.venv\Scripts\python.exe manage.py sqlmigrate merchandise 0001
.\.venv\Scripts\python.exe manage.py sqlmigrate orders 0019
.\.venv\Scripts\python.exe manage.py sqlmigrate recycle_bin 0002
```

---

## 6. Data Migration & Backfill Notes

- Existing `orders_orderitem` rows automatically receive `product_type = 'POSTER'`, `merchandise_variant_snapshot = '{}'`, and `merchandise_sku = ''`.
- Existing posters, global pricing profiles, sizes, and tiers remain untouched and are immediately read by the unified pricing engine (`GlobalPricingProfile` → `GlobalPricingSize` → `GlobalPricingProfileTier`, falling back to `GlobalPosterPricingTier` if needed).
- No manual data backfill script is required.

---

## 7. Safe Rollback Instructions (If Ever Needed)

Only perform rollback **before** real merchandise orders exist (otherwise historical merchandise order records would be lost):

```powershell
# Roll back only if no merchandise orders have been created yet:
.\.venv\Scripts\python.exe manage.py migrate orders 0018
.\.venv\Scripts\python.exe manage.py migrate merchandise zero
.\.venv\Scripts\python.exe manage.py migrate recycle_bin 0001
```
