"""
Notifications Serializers
-------------------------
Handles validation and serialization for notifications.
"""

from rest_framework import serializers
from .models import Notification, NotificationType


class NotificationSerializer(serializers.ModelSerializer):
    """
    Serializer for Notification model - read-only detailed view.
    """

    notification_type_display = serializers.CharField(
        source='get_notification_type_display',
        read_only=True
    )
    order_id = serializers.IntegerField(source='related_order.id', read_only=True, allow_null=True)
    product_id = serializers.IntegerField(source='related_product.id', read_only=True, allow_null=True)
    customer_id = serializers.IntegerField(source='related_customer.id', read_only=True, allow_null=True)

    class Meta:
        model = Notification
        fields = [
            'id',
            'notification_type',
            'notification_type_display',
            'title',
            'message',
            'is_read',
            'actor',
            'related_order',
            'order_id',
            'related_product',
            'product_id',
            'related_customer',
            'customer_id',
            'metadata',
            'created_at',
        ]
        read_only_fields = fields


class NotificationCreateSerializer(serializers.ModelSerializer):
    """
    Serializer for creating notifications manually by admins.
    """

    class Meta:
        model = Notification
        fields = [
            'notification_type',
            'title',
            'message',
            'actor',
            'related_order',
            'related_product',
            'related_customer',
            'metadata',
        ]

    def create(self, validated_data):
        return Notification.objects.create(**validated_data)


class NotificationMarkReadSerializer(serializers.Serializer):
    """
    Serializer for marking notifications as read/unread.
    """

    is_read = serializers.BooleanField(required=True)