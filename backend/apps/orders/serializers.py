"""
Order Serializers
-----------------
Handles validation for customer checkout payloads from guest carts[cite: 1],
data shaping for order history[cite: 1], and nested serialization for order line items[cite: 1].
"""

import re
import unicodedata

from rest_framework import serializers
from .models import Order, OrderItem, OrderStatusHistory
from .services.fulfillment import allowed_next_statuses


def get_poster_details(obj, context):
    poster = obj.poster
    image_url = None
    if poster.image:
        try:
            image_url = poster.image.url
        except ValueError:
            image_url = None

    request = context.get('request')
    if image_url and request is not None:
        image_url = request.build_absolute_uri(image_url)

    return {
        'id': poster.pk,
        'title': obj.poster_title or poster.title,
        'bengali_title': poster.bengali_title,
        'image_url': image_url,
    }


class AdminOrderItemSerializer(serializers.ModelSerializer):
    poster_details = serializers.SerializerMethodField()
    line_subtotal = serializers.SerializerMethodField()

    class Meta:
        model = OrderItem
        fields = [
            'id',
            'poster',
            'poster_details',
            'poster_title',
            'size',
            'frame_type',
            'price',
            'quantity',
            'line_subtotal',
        ]

    def get_poster_details(self, obj):
        return get_poster_details(obj, self.context)

    def get_line_subtotal(self, obj):
        return f'{obj.price * obj.quantity:.2f}'


class AdminOrderStatusHistorySerializer(serializers.ModelSerializer):
    class Meta:
        model = OrderStatusHistory
        fields = [
            'id',
            'previous_status',
            'new_status',
            'changed_at',
            'actor_type',
            'changed_by',
            'customer_visible_note',
        ]
        read_only_fields = fields


class AdminOrderListSerializer(serializers.ModelSerializer):
    items = AdminOrderItemSerializer(many=True, read_only=True)
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    customer_name = serializers.CharField(source='user.full_name', read_only=True)
    customer_email = serializers.EmailField(source='user.email', read_only=True)
    items_count = serializers.SerializerMethodField()

    class Meta:
        model = Order
        fields = [
            'id',
            'full_name',
            'customer_name',
            'customer_email',
            'phone',
            'city',
            'pincode',
            'total_amount',
            'status',
            'status_display',
            'courier_name',
            'tracking_number',
            'items',
            'items_count',
            'created_at',
            'updated_at',
        ]
        read_only_fields = fields

    def get_items_count(self, obj):
        return sum(item.quantity for item in obj.items.all())


class AdminOrderDetailSerializer(AdminOrderListSerializer):
    status_history = AdminOrderStatusHistorySerializer(many=True, read_only=True)
    allowed_next_statuses = serializers.SerializerMethodField()

    class Meta(AdminOrderListSerializer.Meta):
        fields = [
            *AdminOrderListSerializer.Meta.fields,
            'address',
            'shipping_charge',
            'discount_amount',
            'coupon_code',
            'delivery_notes',
            'internal_notes',
            'cancellation_reason',
            'cancelled_at',
            'inventory_deducted',
            'inventory_restored',
            'status_history',
            'allowed_next_statuses',
        ]
        read_only_fields = fields

    def get_allowed_next_statuses(self, obj):
        return allowed_next_statuses(obj.status)


class CustomerOrderStatusHistorySerializer(serializers.ModelSerializer):
    status = serializers.CharField(source='new_status', read_only=True)
    note = serializers.CharField(source='customer_visible_note', read_only=True)

    class Meta:
        model = OrderStatusHistory
        fields = ['status', 'changed_at', 'note']
        read_only_fields = fields

class CustomerOrderItemSerializer(serializers.ModelSerializer):
    poster_details = serializers.SerializerMethodField()
    line_subtotal = serializers.SerializerMethodField()

    class Meta:
        model = OrderItem
        fields = [
            'id',
            'poster',
            'poster_details',
            'poster_title',
            'size',
            'frame_type',
            'price',
            'quantity',
            'line_subtotal',
        ]

    def get_poster_details(self, obj):
        return get_poster_details(obj, self.context)

    def get_line_subtotal(self, obj):
        return f'{obj.price * obj.quantity:.2f}'


class CustomerOrderSerializer(serializers.ModelSerializer):
    items = CustomerOrderItemSerializer(many=True, read_only=True)
    status_history = CustomerOrderStatusHistorySerializer(many=True, read_only=True)
    status_display = serializers.SerializerMethodField()

    CUSTOMER_STATUS_LABELS = {
        'PENDING': 'Order Placed',
        'PROCESSING': 'Processing',
        'SHIPPED': 'Shipped',
        'OUT_FOR_DELIVERY': 'Out for Delivery',
        'DELIVERED': 'Delivered',
        'CANCELLED': 'Cancelled',
    }

    class Meta:
        model = Order
        fields = [
            'id',
            'full_name',
            'phone',
            'address',
            'city',
            'pincode',
            'total_amount',
            'shipping_charge',
            'discount_amount',
            'coupon_code',
            'status',
            'status_display',
            'courier_name',
            'tracking_number',
            'delivery_notes',
            'items',
            'status_history',
            'created_at',
            'updated_at',
        ]
        read_only_fields = fields

    def get_status_display(self, obj):
        return self.CUSTOMER_STATUS_LABELS.get(obj.status, 'Status update unavailable')


class CreateOrderItemInputSerializer(serializers.Serializer):
    """
    Validates individual item structures in the checkout payload sent from the React cart[cite: 1].
    """
    poster_id = serializers.IntegerField(
        required=True,
        help_text="Primary key of the Poster product in PostgreSQL[cite: 1]."
    )
    size = serializers.CharField(max_length=10, default='A4')
    frame_type = serializers.CharField(max_length=50, default='None')
    mat_type = serializers.CharField(max_length=20, default='none')
    quantity = serializers.IntegerField(min_value=1, max_value=20, default=1)


class CreateOrderSerializer(serializers.Serializer):
    """
    Validates complete checkout payloads submitted by authenticated customers[cite: 1].
    Converts guest cart arrays stored in localStorage into persistent order instances[cite: 1].
    """
    full_name = serializers.CharField(max_length=200, required=True)
    phone = serializers.CharField(max_length=20, required=True)
    address = serializers.CharField(required=True)
    city = serializers.CharField(max_length=100, required=True)
    pincode = serializers.CharField(max_length=10, required=True)
    coupon_code = serializers.CharField(max_length=32, required=False, allow_blank=True, default='')
    expected_total = serializers.DecimalField(max_digits=10, decimal_places=2, required=True)
    items = CreateOrderItemInputSerializer(many=True, allow_empty=False)

    def validate_full_name(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError('Full name is required.')
        return value

    def validate_phone(self, value):
        if not re.fullmatch(r'(?:\+91[\s-]?)?[6-9]\d{9}', value.strip()):
            raise serializers.ValidationError('Enter a valid Indian mobile number.')
        return value.strip()

    def validate_address(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError('Shipping address is required.')
        return value

    def validate_city(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError('City is required.')
        return value

    def validate_pincode(self, value):
        value = value.strip()
        if not re.fullmatch(r'[1-9]\d{5}', value):
            raise serializers.ValidationError('Enter a valid six-digit Indian PIN code.')
        return value

    def validate_items(self, value):
        if not value:
            raise serializers.ValidationError('Order must include at least one poster item.')
        if len(value) > 30:
            raise serializers.ValidationError('A cart can contain at most 30 line items.')
        return value


class CheckoutPreviewSerializer(serializers.Serializer):
    coupon_code = serializers.CharField(max_length=32, required=False, allow_blank=True, default='')
    items = CreateOrderItemInputSerializer(many=True, allow_empty=False)

    def validate_items(self, value):
        if len(value) > 30:
            raise serializers.ValidationError('A cart can contain at most 30 line items.')
        return value


class AdminOrderDeliveryUpdateSerializer(serializers.Serializer):
    expected_updated_at = serializers.DateTimeField(required=True)
    status = serializers.ChoiceField(choices=Order.STATUS_CHOICES, required=False)
    courier_name = serializers.CharField(max_length=100, required=False, allow_blank=True)
    tracking_number = serializers.CharField(max_length=100, required=False, allow_blank=True)
    delivery_notes = serializers.CharField(max_length=1000, required=False, allow_blank=True)
    internal_notes = serializers.CharField(max_length=5000, required=False, allow_blank=True)
    cancellation_reason = serializers.CharField(max_length=1000, required=False, allow_blank=True)

    def to_internal_value(self, data):
        if hasattr(data, 'keys'):
            unknown_fields = set(data.keys()) - set(self.fields.keys())
            if unknown_fields:
                raise serializers.ValidationError({
                    field: 'This field cannot be changed through order fulfilment.'
                    for field in sorted(unknown_fields)
                })
        return super().to_internal_value(data)

    def validate(self, attrs):
        if attrs.get('status') == 'CANCELLED':
            reason = attrs.get('cancellation_reason', '').strip()
            if not reason:
                raise serializers.ValidationError({
                    'cancellation_reason': 'A cancellation reason is required.'
                })
            attrs['cancellation_reason'] = reason
        elif 'cancellation_reason' in attrs:
            raise serializers.ValidationError({
                'cancellation_reason': 'A cancellation reason is only accepted when cancelling an order.'
            })

        for field in ('courier_name', 'tracking_number', 'delivery_notes', 'internal_notes'):
            if field in attrs:
                attrs[field] = attrs[field].strip()
        return attrs

    def validate_courier_name(self, value):
        value = value.strip()
        if any(unicodedata.category(character) == 'Cc' for character in value):
            raise serializers.ValidationError('Control characters are not allowed.')
        return value

    def validate_tracking_number(self, value):
        value = value.strip()
        if any(unicodedata.category(character) == 'Cc' for character in value):
            raise serializers.ValidationError('Control characters are not allowed.')
        return value