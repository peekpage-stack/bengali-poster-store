"""
Order Scheduled Soft-Deletion Service
-------------------------------------
Implements a 15-minute cancellation window for order deletion requests.
Orders are never physically erased; financial records, payment records,
order items, and status history are preserved.
"""

from datetime import timedelta
from zoneinfo import ZoneInfo

from django.db import transaction
from django.utils import timezone

from apps.orders.models import Order

ORDER_DELETION_GRACE_MINUTES = 15
INELIGIBLE_DELETION_STATUSES = {'SHIPPED', 'OUT_FOR_DELIVERY', 'DELIVERED'}
IST_TZ = ZoneInfo('Asia/Kolkata')


class OrderDeletionError(Exception):
    """Base error for order deletion operations."""


class OrderDeletionConflict(OrderDeletionError):
    """Raised when an order is ineligible, already scheduled, or already deleted."""


class OrderDeletionExpired(OrderDeletionError):
    """Raised when the 15-minute cancellation window has expired."""


def format_ist(dt):
    """Format a timezone-aware datetime in Asia/Kolkata."""
    if not dt:
        return ''
    return dt.astimezone(IST_TZ).strftime('%d %b %Y, %I:%M:%S %p IST')


def _admin_identity(admin_user):
    if not isinstance(admin_user, dict):
        return 'admin'
    username = str(admin_user.get('username') or '').strip()
    admin_id = str(admin_user.get('_id') or '').strip()
    if username and admin_id:
        return f"{username} ({admin_id})"
    return username or admin_id or 'admin'


def _log_order_deletion_event(action, order, admin_user=None, extra=None):
    try:
        from apps.admin_auth.mongo import get_admin_logs_collection

        doc = {
            'admin': (admin_user or {}).get('username', 'system'),
            'admin_id': str((admin_user or {}).get('_id', '')),
            'action': action,
            'order_id': order.id,
            'order_status': order.status,
            'timestamp': timezone.now(),
        }
        if extra:
            doc.update(extra)
        get_admin_logs_collection().insert_one(doc)
    except Exception:
        pass


def serialize_pending_deletion(order, now=None):
    now = now or timezone.now()
    remaining_seconds = 0
    if order.deletion_scheduled_for:
        remaining_seconds = max(0, int((order.deletion_scheduled_for - now).total_seconds()))

    return {
        'order_id': order.id,
        'display_id': f'#{order.id}',
        'customer_name': order.full_name,
        'status': order.status,
        'deletion_requested_at': order.deletion_requested_at.isoformat() if order.deletion_requested_at else None,
        'deletion_scheduled_for': order.deletion_scheduled_for.isoformat() if order.deletion_scheduled_for else None,
        'deletion_requested_at_ist': format_ist(order.deletion_requested_at),
        'deletion_scheduled_for_ist': format_ist(order.deletion_scheduled_for),
        'deletion_requested_by': order.deletion_requested_by,
        'remaining_seconds': remaining_seconds,
        'server_now': now.isoformat(),
    }


def finalize_expired_order_deletions(now=None):
    """
    Atomically finalize any scheduled order deletions whose 15-minute
    cancellation window has elapsed.
    """
    now = now or timezone.now()
    with transaction.atomic():
        expired_orders = list(
            Order.objects.select_for_update().filter(
                is_deleted=False,
                deletion_scheduled_for__isnull=False,
                deletion_scheduled_for__lte=now,
            )
        )
        for order in expired_orders:
            order.is_deleted = True
            order.deleted_at = order.deletion_scheduled_for or now
            order.save(update_fields=['is_deleted', 'deleted_at', 'updated_at'])
            _log_order_deletion_event(
                'ORDER_DELETION_FINALIZED',
                order,
                extra={
                    'deletion_requested_by': order.deletion_requested_by,
                    'deletion_scheduled_for': order.deletion_scheduled_for.isoformat()
                    if order.deletion_scheduled_for else None,
                },
            )
        return len(expired_orders)


@transaction.atomic
def schedule_order_deletion(order_id, admin_user, now=None):
    """
    Validate eligibility and schedule an order for soft deletion in 15 minutes.
    """
    now = now or timezone.now()
    finalize_expired_order_deletions(now=now)

    order = Order.objects.select_for_update().get(pk=order_id)

    if order.is_deleted:
        raise OrderDeletionConflict('This order has already been deleted.')
    if order.deletion_scheduled_for is not None:
        raise OrderDeletionConflict('This order is already scheduled for deletion.')
    if order.status in INELIGIBLE_DELETION_STATUSES:
        raise OrderDeletionConflict(
            f'Orders with status "{order.get_status_display()}" cannot be deleted. '
            'Only pre-shipment, cancelled, failed, returned, or refunded orders are eligible.'
        )

    scheduled_for = now + timedelta(minutes=ORDER_DELETION_GRACE_MINUTES)
    order.deletion_requested_at = now
    order.deletion_scheduled_for = scheduled_for
    order.deletion_requested_by = _admin_identity(admin_user)
    order.save(update_fields=[
        'deletion_requested_at',
        'deletion_scheduled_for',
        'deletion_requested_by',
        'updated_at',
    ])

    _log_order_deletion_event(
        'ORDER_DELETION_SCHEDULED',
        order,
        admin_user=admin_user,
        extra={
            'deletion_requested_at': now.isoformat(),
            'deletion_scheduled_for': scheduled_for.isoformat(),
        },
    )
    return order


def cancel_order_deletion(order_id, admin_user, now=None):
    """
    Cancel a scheduled order deletion within the 15-minute grace window.
    """
    now = now or timezone.now()
    finalize_expired_order_deletions(now=now)

    with transaction.atomic():
        order = Order.objects.select_for_update().get(pk=order_id)

        if order.is_deleted:
            raise OrderDeletionExpired(
                'The 15-minute cancellation window has expired and the order deletion has already been finalized.'
            )
        if order.deletion_scheduled_for is None:
            raise OrderDeletionConflict('This order is not scheduled for deletion.')

        if now >= order.deletion_scheduled_for:
            raise OrderDeletionExpired(
                'The 15-minute cancellation window has expired and the order has been deleted.'
            )

        previous_requested_by = order.deletion_requested_by
        previous_scheduled_for = order.deletion_scheduled_for
        order.deletion_requested_at = None
        order.deletion_scheduled_for = None
        order.deletion_requested_by = ''
        order.save(update_fields=[
            'deletion_requested_at',
            'deletion_scheduled_for',
            'deletion_requested_by',
            'updated_at',
        ])

        _log_order_deletion_event(
            'ORDER_DELETION_CANCELLED',
            order,
            admin_user=admin_user,
            extra={
                'previous_requested_by': previous_requested_by,
                'previous_scheduled_for': previous_scheduled_for.isoformat() if previous_scheduled_for else None,
            },
        )
        return order
