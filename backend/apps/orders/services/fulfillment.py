import uuid

from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from apps.products.models import Poster
from apps.orders.models import Order, OrderItem, OrderStatusHistory


ALLOWED_STATUS_TRANSITIONS = {
    'PENDING': {'CONFIRMED', 'PROCESSING', 'CANCELLED'},
    'CONFIRMED': {'PROCESSING', 'CANCELLED'},
    'PROCESSING': {'PACKED', 'SHIPPED', 'CANCELLED'},
    'PACKED': {'SHIPPED', 'CANCELLED'},
    'SHIPPED': {'OUT_FOR_DELIVERY', 'DELIVERED', 'FAILED_DELIVERY', 'RETURNED'},
    'OUT_FOR_DELIVERY': {'DELIVERED', 'FAILED_DELIVERY', 'RETURNED'},
    'DELIVERED': {'RETURNED'},
    'FAILED_DELIVERY': {'OUT_FOR_DELIVERY', 'RETURNED', 'CANCELLED'},
    'RETURNED': {'REFUNDED'},
    'CANCELLED': {'REFUNDED'},
    'REFUNDED': set(),
}
CANCELLABLE_STATUSES = {'PENDING', 'CONFIRMED', 'PROCESSING', 'PACKED'}
DELIVERY_FIELDS = (
    'courier_name',
    'tracking_number',
    'tracking_url',
    'dispatch_date',
    'delivery_notes',
    'internal_notes',
    'payment_status',
    'payment_method',
    'billing_address',
)


class FulfillmentError(Exception):
    def __init__(
        self,
        detail,
        *,
        code='invalid_fulfillment_update',
        status_code=400,
        current_order=None,
        field_errors=None,
    ):
        super().__init__(detail)
        self.detail = detail
        self.code = code
        self.status_code = status_code
        self.current_order = current_order
        self.field_errors = field_errors or {}


def allowed_next_statuses(current_status):
    return sorted(ALLOWED_STATUS_TRANSITIONS.get(current_status, set()))


UNDO_WINDOW_SECONDS = 30


def _build_undo_action_for_cancel(order, actor_username, actor_id, pre_cancel_snapshot):
    """
    Creates and persists an UndoAction record for an order cancellation.
    Returns the action_id so the caller can surface it to the admin UI.
    pre_cancel_snapshot must reflect the Order's state *before* cancellation
    fields were applied so the undo restorer can correctly revert.
    """
    from apps.undo.models import UndoAction

    action_id = f"order-cancel-{order.pk}-{uuid.uuid4().hex[:8]}"
    UndoAction.objects.create(
        action_id=action_id,
        action_type='ORDER_CANCEL',
        admin_username=actor_username,
        admin_id=str(actor_id or ''),
        affected_record_id=str(order.pk),
        affected_record_type='Order',
        previous_state=pre_cancel_snapshot,
        restoration_data={
            'status': 'CANCELLED',
            'cancellation_reason': order.cancellation_reason,
            'cancelled_at': order.cancelled_at.isoformat() if order.cancelled_at else None,
        },
        expiry_at=timezone.now() + timezone.timedelta(seconds=UNDO_WINDOW_SECONDS),
    )
    return action_id


@transaction.atomic
def update_order_fulfillment(order_id, actor_username, values, actor_id=''):
    from apps.orders.services.deletion import finalize_expired_order_deletions

    finalize_expired_order_deletions()
    try:
        order = Order.objects.select_for_update().get(pk=order_id)
    except Order.DoesNotExist:
        raise

    if order.is_deleted is True:
        raise FulfillmentError(
            'This order has been deleted and can no longer be modified.',
            code='order_deleted',
            status_code=400,
            current_order=order,
        )

    from datetime import datetime

    if getattr(order, 'deletion_scheduled_for', None) is not None and isinstance(order.deletion_scheduled_for, datetime):
        raise FulfillmentError(
            'This order is scheduled for deletion. Cancel deletion before modifying it.',
            code='order_deletion_pending',
            status_code=409,
            current_order=order,
        )

    if values['expected_updated_at'] != order.updated_at:
        raise FulfillmentError(
            'This order changed after it was opened. Review the latest order before saving.',
            code='stale_order',
            status_code=409,
            current_order=order,
        )

    previous_status = order.status
    requested_status = values.get('status', previous_status)
    status_changed = requested_status != previous_status

    if status_changed and requested_status not in ALLOWED_STATUS_TRANSITIONS.get(previous_status, set()):
        raise FulfillmentError(
            f'The order cannot move from {previous_status} to {requested_status}.',
            code='invalid_status_transition',
            status_code=409,
            current_order=order,
        )

    if previous_status == 'CANCELLED':
        changed_terminal_fields = [
            field for field in DELIVERY_FIELDS
            if field in values and getattr(order, field) != values[field]
        ]
        if status_changed or changed_terminal_fields:
            raise FulfillmentError(
                'This order is in a terminal status and can no longer be changed.',
                code='terminal_order',
                status_code=409,
                current_order=order,
            )

    if status_changed and requested_status == 'SHIPPED':
        courier_name = values.get('courier_name', order.courier_name)
        tracking_number = values.get('tracking_number', order.tracking_number)
        if not courier_name or not tracking_number:
            raise FulfillmentError(
                'A courier name and tracking number are required before dispatch.',
                code='shipment_details_required',
                field_errors={
                    field: 'Required before dispatch.'
                    for field, value in (
                        ('courier_name', courier_name),
                        ('tracking_number', tracking_number),
                    )
                    if not value
                },
            )

    if status_changed and requested_status == 'CANCELLED':
        if previous_status not in CANCELLABLE_STATUSES:
            raise FulfillmentError(
                'Only pending, confirmed, processing, or packed orders can be cancelled.',
                code='cancellation_not_allowed',
                status_code=409,
                current_order=order,
            )
        if not order.inventory_deducted:
            raise FulfillmentError(
                'Inventory deduction for this legacy order cannot be verified. Reconcile inventory before cancelling.',
                code='inventory_reconciliation_required',
                status_code=409,
                current_order=order,
            )
        if order.inventory_restored:
            raise FulfillmentError(
                'Inventory was already restored for this order.',
                code='inventory_already_restored',
                status_code=409,
                current_order=order,
            )

    changed_fields = []
    for field in DELIVERY_FIELDS:
        if field in values and getattr(order, field) != values[field]:
            setattr(order, field, values[field])
            changed_fields.append(field)

    if status_changed:
        order.status = requested_status
        changed_fields.append('status')

    cancelled = status_changed and requested_status == 'CANCELLED'

    # Snapshot the pre-cancellation state for the undo window *before* we mutate
    # cancellation_reason / cancelled_at so the restoration payload is accurate.
    pre_cancel_snapshot = None
    if cancelled:
        pre_cancel_snapshot = {
            'status': previous_status,
            'cancellation_reason': '',
            'cancelled_at': None,
            'inventory_restored': False,
            'inventory': [],
        }

    if cancelled:
        order_items = list(OrderItem.objects.filter(order=order).order_by('id'))
        restore_map = {}
        merch_restore_list = []
        for oi in order_items:
            if getattr(oi, 'product_type', 'POSTER') == 'MERCHANDISE' and oi.merchandise_product_id:
                merch_restore_list.append((oi.merchandise_product_id, oi.merchandise_variant_id, oi.quantity))
            elif oi.is_bundle and isinstance(oi.bundle_products_snapshot, list) and oi.bundle_products_snapshot:
                for entry in oi.bundle_products_snapshot:
                    bp_id = entry.get('poster_id')
                    if bp_id:
                        restore_map[int(bp_id)] = restore_map.get(int(bp_id), 0) + oi.quantity
            elif oi.poster_id:
                restore_map[oi.poster_id] = restore_map.get(oi.poster_id, 0) + oi.quantity
        quantities = [
            {'poster_id': pid, 'quantity': qty}
            for pid, qty in sorted(restore_map.items())
        ]
        if not quantities and not merch_restore_list:
            raise FulfillmentError(
                'This order has no recorded items for inventory reconciliation.',
                code='inventory_reconciliation_required',
                status_code=409,
                current_order=order,
            )
        poster_ids = [item['poster_id'] for item in quantities]
        posters = list(
            Poster.objects.select_for_update()
            .filter(pk__in=poster_ids)
            .order_by('pk')
        ) if poster_ids else []
        poster_map = {poster.pk: poster for poster in posters}
        if len(poster_map) != len(poster_ids):
            raise FulfillmentError(
                'One or more ordered products are unavailable for inventory reconciliation.',
                code='inventory_reconciliation_required',
                status_code=409,
                current_order=order,
            )

        from apps.inventory.models import StockMovement

        for item in quantities:
            poster = poster_map[item['poster_id']]
            if pre_cancel_snapshot is not None:
                pre_cancel_snapshot['inventory'].append({
                    'poster_id': poster.pk,
                    'before_cancel': poster.stock,
                    'after_cancel': poster.stock + item['quantity'],
                })
            poster.stock += item['quantity']
            poster.save(update_fields=['stock', 'updated_at'])
            StockMovement.objects.create(
                poster=poster,
                movement_type='RETURN',
                quantity_change=item['quantity'],
                running_balance=poster.stock,
                reason=f"Order #{order.pk} cancellation: {values.get('cancellation_reason', '')[:200]}",
                admin=actor_username,
                order=order,
            )

        if merch_restore_list:
            from apps.merchandise.models import MerchandiseProduct, MerchandiseProductVariant, MerchandiseStockMovement
            for mpid, mvid, qty in merch_restore_list:
                mp = MerchandiseProduct.objects.select_for_update().filter(pk=mpid).first()
                if not mp:
                    continue
                if mvid:
                    mv = MerchandiseProductVariant.objects.select_for_update().filter(pk=mvid, product=mp).first()
                    if mv:
                        mv.stock_quantity += qty
                        mv.save(update_fields=['stock_quantity', 'updated_at'])
                        MerchandiseStockMovement.objects.create(
                            product=mp, variant=mv,
                            movement_type='CANCEL_RESTORE',
                            quantity_change=qty, running_balance=mv.stock_quantity,
                            reason=f"Order #{order.pk} cancellation: {values.get('cancellation_reason', '')[:200]}",
                            admin=actor_username, order=order,
                        )
                        continue
                mp.stock_quantity += qty
                mp.save(update_fields=['stock_quantity', 'updated_at'])
                MerchandiseStockMovement.objects.create(
                    product=mp,
                    movement_type='CANCEL_RESTORE',
                    quantity_change=qty, running_balance=mp.stock_quantity,
                    reason=f"Order #{order.pk} cancellation: {values.get('cancellation_reason', '')[:200]}",
                    admin=actor_username, order=order,
                )

        order.cancellation_reason = values['cancellation_reason']
        order.cancelled_at = timezone.now()
        order.inventory_restored = True
        changed_fields.extend(['cancellation_reason', 'cancelled_at', 'inventory_restored'])

    if not changed_fields:
        return {
            'order': order,
            'previous_status': previous_status,
            'status_changed': False,
            'changed_fields': [],
            'cancelled': False,
            'undo_action_id': None,
        }

    order.save()

    history_note = (
        values.get('status_note')
        or values.get('note')
        or order.delivery_notes
        or ''
    )

    if status_changed:
        OrderStatusHistory.objects.create(
            order=order,
            previous_status=previous_status,
            new_status=order.status,
            actor_type='ADMIN',
            changed_by=actor_username,
            customer_visible_note=history_note,
        )
    elif values.get('status_note') or values.get('note'):
        # Admin added a specific note to the status history without changing status
        OrderStatusHistory.objects.create(
            order=order,
            previous_status=order.status,
            new_status=order.status,
            actor_type='ADMIN',
            changed_by=actor_username,
            customer_visible_note=history_note,
        )

    undo_action_id = None
    if cancelled and pre_cancel_snapshot is not None:
        undo_action_id = _build_undo_action_for_cancel(order, actor_username, actor_id, pre_cancel_snapshot)

    if status_changed:
        try:
            from apps.notifications.models import NotificationType
            from apps.notifications.services import create_admin_notification

            if order.status == 'CANCELLED':
                create_admin_notification(
                    NotificationType.ORDER_CANCELLED,
                    f"Order #{order.pk} cancelled",
                    f"Order #{order.pk} ({order.full_name}) was cancelled from {previous_status}. {history_note}".strip(),
                    actor=actor_username,
                    related_order=order,
                    metadata={'previous_status': previous_status, 'new_status': 'CANCELLED'},
                )
            elif order.status == 'FAILED_DELIVERY':
                create_admin_notification(
                    NotificationType.FAILED_DELIVERY,
                    f"Failed delivery for Order #{order.pk}",
                    f"Delivery attempt failed for Order #{order.pk} ({order.full_name}). {history_note}".strip(),
                    actor=actor_username,
                    related_order=order,
                    metadata={'previous_status': previous_status, 'new_status': 'FAILED_DELIVERY'},
                )
        except Exception:
            pass

        # Optional transactional notification to guardian of under-18 customer
        try:
            from apps.accounts.guardian_service import GuardianNotificationService
            GuardianNotificationService.send_order_status_notification(order, requested_status)
        except Exception:
            pass

    return {
        'order': order,
        'previous_status': previous_status,
        'status_changed': status_changed,
        'changed_fields': changed_fields,
        'cancelled': cancelled,
        'undo_action_id': undo_action_id,
    }
