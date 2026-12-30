# Database Migration Guide

See also:
- [PEEKPAGE_DATABASE_MIGRATION_GUIDE.md](./PEEKPAGE_DATABASE_MIGRATION_GUIDE.md) — full schema creation & verification guide for Merchandise + OrderItem integration.
- [PEEKPAGE_PRICING_AND_MERCHANDISE_FIX_SQL.md](./PEEKPAGE_PRICING_AND_MERCHANDISE_FIX_SQL.md) — SQL verification queries confirming default pricing profiles, tiers, merchandise tables, and preserved historical orders.

### Quick Apply Command

From `bengali-poster-store/backend/`:

```powershell
.\.venv\Scripts\python.exe manage.py migrate
```

- **Django-managed migrations**: `merchandise.0001_initial`, `orders.0019_orderitem_merchandise_product_and_more`, `recycle_bin.0002_alter_recyclebinentry_item_type`.
- **Manual SQL required**: **None**. Zero destructive operations.
