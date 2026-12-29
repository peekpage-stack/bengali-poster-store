"""
Payments Serializers
--------------------
Handles validation and serialization for payment transactions and refunds.
"""

from decimal import Decimal
from rest_framework import serializers
from .models import PaymentTransaction, RefundRequest, PaymentMethod


class RefundRequestSerializer(serializers.ModelSerializer):
    """Serializer for RefundRequest model."""

    payment_id = serializers.IntegerField(source='payment.id', read_only=True)
    transaction_id = serializers.CharField(source='payment.transaction_id', read_only=True)
    order_id = serializers.IntegerField(source='payment.order.id', read_only=True)
    customer_name = serializers.SerializerMethodField()
    customer_email = serializers.SerializerMethodField()
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    requested_by_display = serializers.CharField(source='requested_by', read_only=True)

    class Meta:
        model = RefundRequest
        fields = [
            'id',
            'payment',
            'payment_id',
            'order_id',
            'transaction_id',
            'customer_name',
            'customer_email',
            'amount',
            'reason',
            'status',
            'status_display',
            'requested_by',
            'requested_by_display',
            'approved_by',
            'rejection_reason',
            'requested_at',
            'processed_at',
            'refund_transaction_id',
            'refund_speed',
        ]
        read_only_fields = fields

    def get_customer_name(self, obj):
        order = getattr(obj.payment, 'order', None)
        if not order:
            return ''
        return order.full_name or (order.user.full_name if order.user else '')

    def get_customer_email(self, obj):
        order = getattr(obj.payment, 'order', None)
        if not order or not order.user:
            return ''
        return order.user.email


class PaymentTransactionSerializer(serializers.ModelSerializer):
    """Serializer for PaymentTransaction model."""

    order_id = serializers.IntegerField(source='order.id', read_only=True)
    order_number = serializers.CharField(source='order.order_number', read_only=True)
    order_status = serializers.CharField(source='order.status', read_only=True)
    order_payment_status = serializers.CharField(source='order.payment_status', read_only=True)
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    payment_method_display = serializers.CharField(source='get_payment_method_display', read_only=True)
    customer_name = serializers.SerializerMethodField()
    customer_email = serializers.SerializerMethodField()
    customer_phone = serializers.SerializerMethodField()
    remaining_refundable = serializers.SerializerMethodField()
    refund_requests = RefundRequestSerializer(many=True, read_only=True)

    class Meta:
        model = PaymentTransaction
        fields = [
            'id',
            'order',
            'order_id',
            'order_number',
            'order_status',
            'order_payment_status',
            'transaction_id',
            'payment_method',
            'payment_method_display',
            'payment_gateway',
            'razorpay_order_id',
            'razorpay_payment_id',
            'amount',
            'currency',
            'status',
            'status_display',
            'gateway_status',
            'verification_status',
            'failure_reason',
            'cod_collected_by',
            'cod_collected_at',
            'paid_at',
            'refunded_amount',
            'remaining_refundable',
            'refund_reason',
            'customer_name',
            'customer_email',
            'customer_phone',
            'gateway_response',
            'refund_requests',
            'created_at',
            'updated_at',
        ]
        read_only_fields = fields

    def get_customer_name(self, obj):
        return obj.order.full_name or (obj.order.user.full_name if obj.order.user else '')

    def get_customer_email(self, obj):
        return obj.order.user.email if obj.order.user else ''

    def get_customer_phone(self, obj):
        return obj.order.phone or (obj.order.user.phone if obj.order.user else '')

    def get_remaining_refundable(self, obj):
        return max(Decimal('0.00'), obj.amount - obj.refunded_amount)


class RefundCreateSerializer(serializers.Serializer):
    """Serializer for requesting or initiating a refund."""

    payment_id = serializers.IntegerField(required=True)
    amount = serializers.DecimalField(max_digits=10, decimal_places=2, required=True)
    reason = serializers.CharField(required=True, max_length=1000)

    def validate_amount(self, value):
        if value <= Decimal('0.00'):
            raise serializers.ValidationError('Refund amount must be greater than zero.')
        return value


class RefundRejectSerializer(serializers.Serializer):
    """Serializer for rejecting a refund request."""

    rejection_reason = serializers.CharField(required=False, allow_blank=True, max_length=1000)


class RefundApproveSerializer(serializers.Serializer):
    """Serializer for approving and processing a refund request."""

    note = serializers.CharField(required=False, allow_blank=True, max_length=500)
