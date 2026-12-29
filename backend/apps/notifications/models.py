"""
Notification Models (PostgreSQL)
--------------------------------
Records admin notifications and alerts.
"""

from django.db import models


class NotificationType(models.TextChoices):
    NEW_ORDER = 'NEW_ORDER', 'New Order'
    NEW_CUSTOMER = 'NEW_CUSTOMER', 'New Customer'
    ORDER_STATUS = 'ORDER_STATUS', 'Order Status Update'
    ORDER_CANCELLED = 'ORDER_CANCELLED', 'Order Cancelled'
    FAILED_DELIVERY = 'FAILED_DELIVERY', 'Failed Delivery'
    PAYMENT_SUCCESS = 'PAYMENT_SUCCESS', 'Payment Success'
    PAYMENT_FAILED = 'PAYMENT_FAILED', 'Payment Failed'
    LOW_STOCK = 'LOW_STOCK', 'Low Stock Alert'
    OUT_OF_STOCK = 'OUT_OF_STOCK', 'Out of Stock Alert'
    REFUND_REQUEST = 'REFUND_REQUEST', 'Refund Request'
    PAYMENT_REFUND = 'PAYMENT_REFUND', 'Payment Refund'
    PAYMENT_DISPUTE = 'PAYMENT_DISPUTE', 'Payment Dispute'
    GATEWAY_DOWNTIME = 'GATEWAY_DOWNTIME', 'Gateway Downtime'
    PAYMENT_SECURITY = 'PAYMENT_SECURITY', 'Payment Security Alert'
    CUSTOMER_BAN = 'CUSTOMER_BAN', 'Customer Ban'
    SYSTEM_ERROR = 'SYSTEM_ERROR', 'System Error'
    USER_ACTION = 'USER_ACTION', 'User Action'


class Notification(models.Model):
    """
    Admin notifications for various events.
    """
    notification_type = models.CharField(max_length=30, choices=NotificationType.choices)
    title = models.CharField(max_length=255)
    message = models.TextField()
    is_read = models.BooleanField(default=False)
    actor = models.CharField(max_length=255, help_text="Username of admin")
    related_order = models.ForeignKey(
        'orders.Order',
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='notifications'
    )
    related_product = models.ForeignKey(
        'products.Poster',
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='notifications'
    )
    related_customer = models.ForeignKey(
        'accounts.User',
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='notifications'
    )
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'notifications_notification'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['is_read', 'created_at']),
            models.Index(fields=['notification_type', 'created_at']),
        ]

    def __str__(self):
        return f"[{self.get_notification_type_display()}] {self.title}"