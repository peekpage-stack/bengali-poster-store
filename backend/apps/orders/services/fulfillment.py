from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from apps.products.models import Poster
from apps.orders.models import Order, OrderItem, OrderStatusHistory


ALLOWED_STATUS_TRANSITIONS = {
    'PENDING': {'PROCESSING', 'CANCELLED'},
    'PROCESSING': {'SHIPPED', 'CANCELLED'},
    'SHIPPED': {'OUT_FOR_DELIVERY'},
    'OUT_FOR_DELIVERY': {'DELIVERED'},
    'DELIVERED': set(),
    'CANCELLED': set(),
}
CANCELLABLE_STATUSES = {'PENDING', 'PROCESSING'}
DELIVERY_FIELDS = (
    'courier_name',
    'tracking_number',
    'delivery_notes',
    'internal_notes',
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


@transaction.atomic
def update_order_fulfillment(order_id, actor_username, values):
    try:
        order = Order.objects.select_for_update().get(pk=order_id)
    except Order.DoesNotExist:
        raise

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
                'Only pending or processing orders can be cancelled.',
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
    if cancelled:
        quantities = list(
            OrderItem.objects.filter(order=order)
            .values('poster_id')
            .annotate(quantity=Sum('quantity'))
            .order_by('poster_id')
        )
        if not quantities:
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
        )
        poster_map = {poster.pk: poster for poster in posters}
        if len(poster_map) != len(poster_ids):
            raise FulfillmentError(
                'One or more ordered products are unavailable for inventory reconciliation.',
                code='inventory_reconciliation_required',
                status_code=409,
                current_order=order,
            )

        for item in quantities:
            poster = poster_map[item['poster_id']]
            poster.stock += item['quantity']
            poster.save(update_fields=['stock', 'updated_at'])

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
        }

    order.save()

    if status_changed:
        OrderStatusHistory.objects.create(
            order=order,
            previous_status=previous_status,
            new_status=order.status,
            actor_type='ADMIN',
            changed_by=actor_username,
            customer_visible_note=order.delivery_notes,
        )

    return {
        'order': order,
        'previous_status': previous_status,
        'status_changed': status_changed,
        'changed_fields': changed_fields,
        'cancelled': cancelled,
    }
