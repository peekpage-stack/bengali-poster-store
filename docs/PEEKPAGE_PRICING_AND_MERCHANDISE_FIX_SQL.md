# PeekPage Pricing & Merchandise Fix — SQL & Migration Guide

## 1. Summary

**No additional database migrations or manual SQL queries were required** for this fix round (SVG upload fix, single-image FormData fix, nested error formatting, bulk discount indicator polish across Quick View / Cart / Checkout / Order Details / Invoice).

The existing migrations created in the previous step remain the complete set to apply against PostgreSQL:

```powershell
cd "bengali-poster-store\backend"
.\.venv\Scripts\python.exe manage.py migrate
```

| Migration Type | Migration | Action Required |
|---|---|---|
| Django-managed | `merchandise.0001_initial` | Run `manage.py migrate` |
| Django-managed | `orders.0019_orderitem_merchandise_product_and_more` | Run `manage.py migrate` |
| Django-managed | `recycle_bin.0002_alter_recyclebinentry_item_type` | Run `manage.py migrate` |
| Manual SQL | **None** | Zero manual SQL required |

---

## 2. Optional Verification SQL Queries (Read-Only)

Run these queries in PostgreSQL after `manage.py migrate` to verify the default/reference poster pricing chart matches the database and that all merchandise tables exist:

```sql
-- 1. Check active Global Pricing Profiles & sizes
SELECT p.id, p.name, p.is_default, p.is_active, p.frame_pricing_mode,
       s.size_code, s.base_price, s.frame_price, s.is_enabled
FROM products_globalpricingprofile p
JOIN products_globalpricingsize s ON s.profile_id = p.id
ORDER BY p.is_default DESC, p.id, s.display_order;

-- 2. Check active quantity tiers inside each profile
SELECT p.name AS profile_name, s.size_code, t.min_quantity, t.max_quantity, t.price_per_poster, t.is_active
FROM products_globalpricingprofiletier t
JOIN products_globalpricingsize s ON s.id = t.pricing_size_id
JOIN products_globalpricingprofile p ON p.id = s.profile_id
ORDER BY p.is_default DESC, p.id, s.display_order, t.min_quantity;

-- 3. Check legacy GlobalPosterPricingTier table (kept in sync with default profile)
SELECT size, min_quantity, max_quantity, price_per_poster, is_active
FROM products_globalposterpricingtier
ORDER BY size, min_quantity;

-- 4. Verify merchandise tables exist
SELECT table_name
FROM information_schema.tables
WHERE table_schema = 'public'
  AND table_name LIKE 'merchandise_%'
ORDER BY table_name;

-- 5. Verify historical order items were preserved (existing rows default to 'POSTER')
SELECT product_type, COUNT(*)
FROM orders_orderitem
GROUP BY product_type;
```

---

## 3. Safe Rollback Instructions (If Needed)

Never roll back after real merchandise orders exist. If rolling back on a fresh database before merchandise orders:

```powershell
.\.venv\Scripts\python.exe manage.py migrate orders 0018
.\.venv\Scripts\python.exe manage.py migrate merchandise zero
.\.venv\Scripts\python.exe manage.py migrate recycle_bin 0001
```
