"""
Centralized Recycle Bin Service
-------------------------------
Handles idempotent recording, conflict-safe restoration, and integrity-preserving
permanent deletion across PeekPage's admin-managed models.
"""

from decimal import Decimal
from django.db import transaction
from django.utils import timezone

from .models import RecycleBinEntry


class RecycleBinConflictError(Exception):
    def __init__(self, detail, status_code=409):
        super().__init__(detail)
        self.detail = detail
        self.status_code = status_code


def _write_rb_audit(admin_username, action, entry, extra=None):
    try:
        from apps.admin_auth.mongo import get_admin_logs_collection
        doc = {
            'admin': admin_username,
            'action': action,
            'item_type': entry.item_type,
            'original_id': entry.original_id,
            'item_name': entry.item_name,
            'timestamp': timezone.now(),
        }
        if extra:
            doc.update(extra)
        get_admin_logs_collection().insert_one(doc)
    except Exception:
        pass


def record_recycle_entry(*, item_type, original_id, item_name, original_section, deleted_by, metadata=None):
    """Idempotently records or refreshes a Recycle Bin entry (never creates duplicates)."""
    entry, _ = RecycleBinEntry.objects.update_or_create(
        item_type=str(item_type).upper(),
        original_id=str(original_id),
        defaults={
            'item_name': str(item_name or f'{item_type} #{original_id}')[:255],
            'original_section': str(original_section or item_type)[:100],
            'deleted_by': str(deleted_by or 'admin')[:150],
            'metadata': metadata if isinstance(metadata, dict) else {},
        },
    )
    return entry


@transaction.atomic
def restore_recycle_entry(entry, admin_username):
    """Restores a deleted record back to its original section with conflict protection."""
    t = entry.item_type
    oid = entry.original_id
    meta = entry.metadata or {}

    if t == 'PRODUCT':
        from apps.products.models import Poster
        poster = Poster.objects.filter(pk=int(oid)).first()
        if not poster:
            raise RecycleBinConflictError('Original product record no longer exists.', 404)
        poster.is_archived = False
        poster.is_active = bool(meta.get('was_active', True))
        poster.save(update_fields=['is_archived', 'is_active', 'updated_at'])

    elif t == 'ORDER':
        from apps.orders.models import Order
        order = Order.objects.filter(pk=int(oid)).first()
        if not order:
            raise RecycleBinConflictError('Original order record no longer exists.', 404)
        order.is_deleted = False
        order.deleted_at = None
        order.deletion_requested_at = None
        order.deletion_scheduled_for = None
        order.deletion_requested_by = ''
        order.save(update_fields=['is_deleted', 'deleted_at', 'deletion_requested_at', 'deletion_scheduled_for', 'deletion_requested_by', 'updated_at'])

    elif t == 'CUSTOMER':
        from django.contrib.auth import get_user_model
        User = get_user_model()
        user = User.objects.filter(pk=int(oid)).first()
        if not user:
            raise RecycleBinConflictError('Original customer record no longer exists.', 404)
        if User.objects.exclude(pk=user.pk).filter(email__iexact=user.email, is_deleted=False).exists():
            raise RecycleBinConflictError(f'Another active customer already uses email "{user.email}".')
        user.is_deleted = False
        user.is_active = bool(meta.get('was_active', True))
        user.save(update_fields=['is_deleted', 'is_active'])

    elif t == 'CATEGORY':
        from apps.products.models import Category, Poster
        slug = meta.get('slug') or f'cat-{oid}'
        if Category.objects.filter(slug=slug).exists():
            raise RecycleBinConflictError(f'Category slug "{slug}" is already in use by an active category.')
        if Category.objects.filter(name_en__iexact=meta.get('name_en', '')).exists():
            raise RecycleBinConflictError(f'Category name "{meta.get("name_en")}" already exists.')
        cat = Category.objects.create(
            name_en=meta.get('name_en') or entry.item_name,
            name_bn=meta.get('name_bn', ''),
            slug=slug,
            description=meta.get('description', ''),
            display_order=int(meta.get('display_order', 0) or 0),
            is_active=bool(meta.get('is_active', True)),
            thumbnail=meta.get('thumbnail') or None,
        )
        m2m_ids = meta.get('m2m_poster_ids') or []
        if m2m_ids:
            for p in Poster.objects.filter(pk__in=m2m_ids):
                p.categories.add(cat)
                if not p.category_fk_id:
                    p.category_fk = cat
                    p.save(update_fields=['category_fk'])

    elif t == 'COLLECTION':
        from apps.products.models import Collection, CollectionItem
        slug = meta.get('slug') or f'col-{oid}'
        if Collection.objects.filter(slug=slug).exists():
            raise RecycleBinConflictError(f'Collection slug "{slug}" is already in use by an active collection.')
        col = Collection.objects.create(
            name_en=meta.get('name_en') or entry.item_name,
            name_bn=meta.get('name_bn', ''),
            slug=slug,
            rule_type=meta.get('rule_type', 'MANUAL'),
            rule_value=meta.get('rule_value', ''),
            display_order=int(meta.get('display_order', 0) or 0),
            is_active=bool(meta.get('is_active', True)),
            is_featured=bool(meta.get('is_featured', False)),
            show_on_home=bool(meta.get('show_on_home', True)),
            is_bundle=bool(meta.get('is_bundle', True)),
            bundle_price=Decimal(meta['bundle_price']) if meta.get('bundle_price') else None,
            bundle_size_prices=meta.get('bundle_size_prices') or {},
            allow_framed=bool(meta.get('allow_framed', True)),
            allow_unframed=bool(meta.get('allow_unframed', True)),
            description=meta.get('description', ''),
            bundle_description=meta.get('bundle_description', ''),
        )
        mat_ids = meta.get('bundle_material_ids') or []
        if mat_ids:
            col.bundle_materials.set(mat_ids)
        for item_data in meta.get('items') or []:
            pid = item_data.get('poster_id')
            if pid:
                CollectionItem.objects.get_or_create(
                    collection=col,
                    poster_id=int(pid),
                    defaults={'display_order': int(item_data.get('display_order', 0) or 0)},
                )

    elif t == 'COUPON':
        from apps.promotions.models import Coupon
        code = meta.get('code') or entry.item_name
        if Coupon.objects.filter(code__iexact=code).exists():
            raise RecycleBinConflictError(f'Coupon code "{code}" already exists.')
        coupon = Coupon.objects.create(
            code=code,
            discount_type=meta.get('discount_type', 'FIXED'),
            discount_value=Decimal(str(meta.get('discount_value', '0'))),
            min_order_amount=Decimal(str(meta.get('min_order_amount', '0'))),
            max_discount_amount=Decimal(str(meta['max_discount_amount'])) if meta.get('max_discount_amount') else None,
            usage_limit=meta.get('usage_limit'),
            per_customer_limit=meta.get('per_customer_limit'),
            start_date=meta.get('start_date') or timezone.now(),
            expiry_date=meta.get('expiry_date') or (timezone.now() + timezone.timedelta(days=30)),
            is_active=bool(meta.get('is_active', True)),
        )
        if meta.get('product_ids'):
            coupon.applicable_products.set(meta['product_ids'])
        if meta.get('category_ids'):
            coupon.applicable_categories.set(meta['category_ids'])

    elif t == 'ANNOUNCEMENT':
        from apps.site_content.models import Announcement
        Announcement.objects.create(
            title=meta.get('title') or entry.item_name,
            content=meta.get('content', ''),
            icon=meta.get('icon', ''),
            announcement_type=meta.get('announcement_type', 'GENERAL'),
            display_location=meta.get('display_location', 'TOP_BAR'),
            is_active=bool(meta.get('is_active', True)),
            start_at=meta.get('start_at') or None,
            end_at=meta.get('end_at') or None,
            scheduled_window_text=meta.get('scheduled_window_text', ''),
            priority=int(meta.get('priority', 0) or 0),
            link_url=meta.get('link_url', ''),
            link_text=meta.get('link_text', ''),
            is_dismissible=bool(meta.get('is_dismissible', True)),
        )

    elif t == 'BANNER':
        from apps.site_content.models import PromotionalBanner
        PromotionalBanner.objects.create(
            title=meta.get('title') or entry.item_name,
            promo_text=meta.get('promo_text', ''),
            link_url=meta.get('link_url', ''),
            link_text=meta.get('link_text', ''),
            display_location=meta.get('display_location', 'HOME_BANNER'),
            bg_style=meta.get('bg_style', 'PRIMARY'),
            is_active=bool(meta.get('is_active', True)),
            priority=int(meta.get('priority', 0) or 0),
            start_at=meta.get('start_at') or None,
            end_at=meta.get('end_at') or None,
            timer_enabled=bool(meta.get('timer_enabled', False)),
            expires_at=meta.get('expires_at') or None,
            hide_when_expired=bool(meta.get('hide_when_expired', True)),
        )

    elif t == 'MERCHANDISE_CATEGORY':
        from apps.merchandise.models import MerchandiseCategory
        cat = MerchandiseCategory.objects.filter(pk=int(oid)).first()
        if not cat:
            raise RecycleBinConflictError('Original merchandise category no longer exists.', 404)
        cat.is_archived = False
        cat.is_active = bool(meta.get('was_active', True))
        cat.save(update_fields=['is_archived', 'is_active', 'updated_at'])

    elif t == 'MERCHANDISE_PRODUCT':
        from apps.merchandise.models import MerchandiseProduct
        prod = MerchandiseProduct.objects.filter(pk=int(oid)).first()
        if not prod:
            raise RecycleBinConflictError('Original merchandise product no longer exists.', 404)
        prod.is_archived = False
        prod.is_active = bool(meta.get('was_active', True))
        prod.save(update_fields=['is_archived', 'is_active', 'updated_at'])

    _write_rb_audit(admin_username, 'RECYCLE_BIN_RESTORED', entry)
    name = entry.item_name
    item_type = entry.item_type
    entry.delete()
    return {'restored': True, 'item_type': item_type, 'item_name': name}


@transaction.atomic
def permanently_delete_recycle_entry(entry, admin_username):
    """
    Permanently removes a Recycle Bin item while safeguarding financial/legal records:
    Orders with payment transactions are restricted/retained safely rather than dropping payments.
    """
    t = entry.item_type
    oid = entry.original_id

    if t == 'ORDER':
        from apps.orders.models import Order
        order = Order.objects.filter(pk=int(oid)).first()
        if order:
            has_payments = order.payments.exists() if hasattr(order, 'payments') else False
            if has_payments:
                raise RecycleBinConflictError(
                    f'Order {order.order_number or f"#{order.pk}"} has payment transaction history and cannot be physically erased. Keep it archived for financial compliance.',
                    status_code=409,
                )
            order.delete()
    elif t == 'PRODUCT':
        from apps.products.models import Poster
        poster = Poster.objects.filter(pk=int(oid)).first()
        if poster:
            if poster.order_items.exists():
                # Retain row archived to preserve historical OrderItem FK integrity
                poster.is_archived = True
                poster.is_active = False
                poster.save(update_fields=['is_archived', 'is_active', 'updated_at'])
            else:
                poster.delete()
    elif t == 'CUSTOMER':
        from django.contrib.auth import get_user_model
        User = get_user_model()
        user = User.objects.filter(pk=int(oid)).first()
        if user:
            if user.orders.exists():
                raise RecycleBinConflictError(
                    'This customer has historical orders and cannot be physically deleted. Keep the account archived to preserve order/financial records.',
                    status_code=409,
                )
            user.delete()
    elif t == 'MERCHANDISE_CATEGORY':
        from apps.merchandise.models import MerchandiseCategory
        cat = MerchandiseCategory.objects.filter(pk=int(oid)).first()
        if cat:
            cat.delete()
    elif t == 'MERCHANDISE_PRODUCT':
        from apps.merchandise.models import MerchandiseProduct
        prod = MerchandiseProduct.objects.filter(pk=int(oid)).first()
        if prod:
            if prod.order_items.exists():
                prod.is_archived = True
                prod.is_active = False
                prod.save(update_fields=['is_archived', 'is_active', 'updated_at'])
            else:
                prod.delete()

    _write_rb_audit(admin_username, 'RECYCLE_BIN_PERMANENT_DELETE', entry)
    name = entry.item_name
    item_type = entry.item_type
    entry.delete()
    return {'deleted': True, 'item_type': item_type, 'item_name': name}
