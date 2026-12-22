"""
Order Serializers
-----------------
Handles validation for customer checkout payloads from guest carts[cite: 1],
data shaping for order history[cite: 1], and nested serialization for order line items[cite: 1].
"""

import re
import unicodedata

from urllib.parse import urlparse

from rest_framework import serializers
from .models import Order, OrderItem, OrderStatusHistory, OrderTermsAcceptance, ReturnRequest
from .services.fulfillment import allowed_next_statuses
from utils.security_validation import sanitize_text


def _safe_tracking_url(raw_url):
    """Returns raw_url only if it is a safe http/https URL; otherwise empty string."""
    url = str(raw_url or '').strip()
    if not url:
        return ''
    if any(unicodedata.category(ch) == 'Cc' for ch in url):
        return ''
    parsed = urlparse(url)
    if parsed.scheme.lower() not in ('http', 'https') or not parsed.netloc:
        return ''
    return url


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
            'pricing_mode',
            'regular_unit_price',
            'price',
            'applied_tier_label',
            'applied_tier_min_qty',
            'applied_tier_max_qty',
            'discount_amount',
            'quantity',
            'total_price',
            'line_subtotal',
        ]

    def get_poster_details(self, obj):
        return get_poster_details(obj, self.context)

    def get_line_subtotal(self, obj):
        snapshot_total = obj.total_price if obj.total_price is not None else obj.price * obj.quantity
        return f'{snapshot_total:.2f}'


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


class ReturnRequestSerializer(serializers.ModelSerializer):
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    customer_email = serializers.EmailField(source='customer.email', read_only=True)
    customer_name = serializers.CharField(source='customer.full_name', read_only=True)

    class Meta:
        model = ReturnRequest
        fields = [
            'id',
            'order',
            'customer',
            'customer_name',
            'customer_email',
            'reason',
            'status',
            'status_display',
            'admin_notes',
            'refund_amount',
            'reviewed_by',
            'reviewed_at',
            'requested_at',
            'updated_at',
        ]
        read_only_fields = ['id', 'order', 'customer', 'customer_name', 'customer_email', 'requested_at', 'updated_at']


class ReturnRequestReviewSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=ReturnRequest.STATUS_CHOICES, required=True)
    admin_notes = serializers.CharField(required=False, allow_blank=True, default='')
    refund_amount = serializers.DecimalField(max_digits=10, decimal_places=2, required=False)


class AdminOrderListSerializer(serializers.ModelSerializer):
    items = AdminOrderItemSerializer(many=True, read_only=True)
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    payment_status_display = serializers.CharField(source='get_payment_status_display', read_only=True)
    customer_name = serializers.CharField(source='user.full_name', read_only=True)
    customer_email = serializers.EmailField(source='user.email', read_only=True)
    items_count = serializers.SerializerMethodField()
    # awb_number is a UI-friendly alias for tracking_number
    awb_number = serializers.CharField(source='tracking_number', read_only=True)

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
            'payment_status',
            'payment_status_display',
            'payment_method',
            'courier_name',
            'tracking_number',
            'awb_number',
            'tracking_url',
            'dispatch_date',
            'items',
            'items_count',
            'is_deleted',
            'deleted_at',
            'deletion_requested_at',
            'deletion_scheduled_for',
            'deletion_requested_by',
            'created_at',
            'updated_at',
        ]
        read_only_fields = fields

    def get_items_count(self, obj):
        return sum(item.quantity for item in obj.items.all())


class OrderTermsAcceptanceSerializer(serializers.ModelSerializer):
    class Meta:
        model = OrderTermsAcceptance
        fields = [
            'accepted',
            'policy_version',
            'policy_effective_date',
            'accepted_at',
        ]
        read_only_fields = fields


class AdminOrderDetailSerializer(AdminOrderListSerializer):
    status_history = AdminOrderStatusHistorySerializer(many=True, read_only=True)
    return_requests = ReturnRequestSerializer(many=True, read_only=True)
    terms_acceptance = OrderTermsAcceptanceSerializer(read_only=True)
    allowed_next_statuses = serializers.SerializerMethodField()
    pricing_breakdown = serializers.SerializerMethodField()

    class Meta(AdminOrderListSerializer.Meta):
        fields = [
            *AdminOrderListSerializer.Meta.fields,
            'address',
            'billing_address',
            'shipping_charge',
            'discount_amount',
            'tax_amount',
            'coupon_code',
            'delivery_notes',
            'internal_notes',
            'cancellation_reason',
            'cancelled_at',
            'inventory_deducted',
            'inventory_restored',
            'status_history',
            'allowed_next_statuses',
            'return_requests',
            'terms_acceptance',
            'pricing_breakdown',
        ]
        read_only_fields = fields

    def get_allowed_next_statuses(self, obj):
        return allowed_next_statuses(obj.status)

    def get_pricing_breakdown(self, obj):
        items_subtotal = sum(
            (item.total_price if item.total_price is not None else item.price * item.quantity)
            for item in obj.items.all()
        )
        bulk_savings = sum((item.discount_amount or 0) for item in obj.items.all())
        return {
            'subtotal': float(round(items_subtotal, 2)),
            'bulk_savings': float(round(bulk_savings, 2)),
            'discount_amount': float(obj.discount_amount),
            'shipping_charge': float(obj.shipping_charge),
            'tax_amount': float(obj.tax_amount),
            'total_amount': float(obj.total_amount),
        }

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
            'pricing_mode',
            'regular_unit_price',
            'price',
            'applied_tier_label',
            'applied_tier_min_qty',
            'applied_tier_max_qty',
            'discount_amount',
            'quantity',
            'total_price',
            'line_subtotal',
        ]

    def get_poster_details(self, obj):
        return get_poster_details(obj, self.context)

    def get_line_subtotal(self, obj):
        snapshot_total = obj.total_price if obj.total_price is not None else obj.price * obj.quantity
        return f'{snapshot_total:.2f}'


class CustomerOrderSerializer(serializers.ModelSerializer):
    items = CustomerOrderItemSerializer(many=True, read_only=True)
    status_history = CustomerOrderStatusHistorySerializer(many=True, read_only=True)
    terms_acceptance = OrderTermsAcceptanceSerializer(read_only=True)
    status_display = serializers.SerializerMethodField()
    tracking_url = serializers.SerializerMethodField()
    latest_status_at = serializers.SerializerMethodField()

    CUSTOMER_STATUS_LABELS = {
        'PENDING': 'Order Placed',
        'CONFIRMED': 'Confirmed',
        'PROCESSING': 'Processing',
        'PACKED': 'Packed',
        'SHIPPED': 'Shipped',
        'OUT_FOR_DELIVERY': 'Out for Delivery',
        'DELIVERED': 'Delivered',
        'CANCELLED': 'Cancelled',
        'FAILED_DELIVERY': 'Delivery Attempt Failed',
        'RETURNED': 'Returned',
        'REFUNDED': 'Refunded',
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
            'tracking_url',
            'dispatch_date',
            'delivery_notes',
            'latest_status_at',
            'items',
            'status_history',
            'terms_acceptance',
            'created_at',
            'updated_at',
        ]
        read_only_fields = fields

    def get_status_display(self, obj):
        return self.CUSTOMER_STATUS_LABELS.get(obj.status, 'Status update unavailable')

    def get_tracking_url(self, obj):
        return _safe_tracking_url(obj.tracking_url)

    def get_latest_status_at(self, obj):
        last = obj.status_history.last()
        if last and last.changed_at:
            return last.changed_at.isoformat()
        return obj.updated_at.isoformat() if obj.updated_at else None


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
    quantity = serializers.IntegerField(min_value=1, max_value=500, default=1)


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
    terms_accepted = serializers.BooleanField(
        required=True,
        error_messages={
            'required': 'Please read and accept the Terms & Conditions before placing your order.',
            'invalid': 'Please read and accept the Terms & Conditions before placing your order.',
        },
    )
    items = CreateOrderItemInputSerializer(many=True, allow_empty=False)

    def validate_terms_accepted(self, value):
        if value is not True:
            raise serializers.ValidationError(
                'Please read and accept the Terms & Conditions before placing your order.'
            )
        return True

    def validate_full_name(self, value):
        value = sanitize_text(value, max_length=200)
        if not value:
            raise serializers.ValidationError('Full name is required.')
        return value

    def validate_phone(self, value):
        if not re.fullmatch(r'(?:\+91[\s-]?)?[6-9]\d{9}', value.strip()):
            raise serializers.ValidationError('Enter a valid Indian mobile number.')
        return value.strip()

    def validate_address(self, value):
        value = sanitize_text(value, max_length=500)
        if not value:
            raise serializers.ValidationError('Shipping address is required.')
        return value

    def validate_city(self, value):
        value = sanitize_text(value, max_length=100)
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
    # tracking_number is the canonical DB field; awb_number is accepted as a UI alias
    tracking_number = serializers.CharField(max_length=100, required=False, allow_blank=True)
    awb_number = serializers.CharField(max_length=100, required=False, allow_blank=True,
                                       help_text='Alias for tracking_number (AWB). Merged into tracking_number on save.')
    tracking_url = serializers.URLField(max_length=500, required=False, allow_blank=True)
    delivery_notes = serializers.CharField(max_length=1000, required=False, allow_blank=True)
    internal_notes = serializers.CharField(max_length=5000, required=False, allow_blank=True)
    cancellation_reason = serializers.CharField(max_length=1000, required=False, allow_blank=True)
    payment_status = serializers.ChoiceField(choices=Order.PAYMENT_STATUS_CHOICES, required=False)
    payment_method = serializers.CharField(max_length=30, required=False, allow_blank=True)
    billing_address = serializers.CharField(required=False, allow_blank=True)
    dispatch_date = serializers.DateField(required=False, allow_null=True)
    status_note = serializers.CharField(max_length=1000, required=False, allow_blank=True)
    notify_customer = serializers.BooleanField(required=False, default=False)

    # Fields accepted by this serializer (kept in sync with the allowed-field check below)
    _KNOWN_FIELDS = {
        'expected_updated_at', 'status', 'courier_name', 'tracking_number',
        'awb_number', 'tracking_url', 'dispatch_date', 'delivery_notes',
        'internal_notes', 'cancellation_reason', 'payment_status',
        'payment_method', 'billing_address', 'status_note', 'notify_customer',
    }

    def to_internal_value(self, data):
        if hasattr(data, 'keys'):
            unknown_fields = set(data.keys()) - self._KNOWN_FIELDS
            if unknown_fields:
                raise serializers.ValidationError({
                    field: 'This field cannot be changed through order fulfilment.'
                    for field in sorted(unknown_fields)
                })
        return super().to_internal_value(data)

    def validate(self, attrs):
        # Merge awb_number into tracking_number (awb_number wins if both supplied)
        if 'awb_number' in attrs:
            attrs.setdefault('tracking_number', attrs.pop('awb_number'))
        attrs.pop('awb_number', None)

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

        for field in ('courier_name', 'tracking_number', 'tracking_url', 'delivery_notes', 'internal_notes'):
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

    def validate_tracking_url(self, value):
        cleaned = str(value or '').strip()
        if not cleaned:
            return ''
        if any(unicodedata.category(character) == 'Cc' for character in cleaned):
            raise serializers.ValidationError('Control characters are not allowed in tracking URL.')
        parsed = urlparse(cleaned)
        if parsed.scheme.lower() not in ('http', 'https') or not parsed.netloc:
            raise serializers.ValidationError('Only valid HTTP or HTTPS courier tracking URLs are allowed.')
        return cleaned

    def validate_awb_number(self, value):
        value = value.strip()
        if any(unicodedata.category(character) == 'Cc' for character in value):
            raise serializers.ValidationError('Control characters are not allowed.')
        return value