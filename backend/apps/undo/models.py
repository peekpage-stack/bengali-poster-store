"""
Undo Action Models (PostgreSQL)
--------------------------------
Stores reversible actions for the 5-second undo system.
"""

from django.db import models


class UndoAction(models.Model):
    """
    Stores reversible actions for 5-second undo system.
    """
    ACTION_TYPES = [
        ('PRODUCT_DELETE', 'Product Deletion'),
        ('PRODUCT_ARCHIVE', 'Product Archive'),
        ('ORDER_CANCEL', 'Order Cancellation'),
        ('CUSTOMER_BAN', 'Customer Ban'),
        ('CUSTOMER_DELETE', 'Customer Deletion'),
        ('CATEGORY_DELETE', 'Category Deletion'),
        ('COLLECTION_DELETE', 'Collection Deletion'),
        ('COUPON_DELETE', 'Coupon Deletion'),
        ('COUPON_TOGGLE', 'Coupon Status Change'),
        ('STOCK_ADJUSTMENT', 'Stock Adjustment'),
        ('ADMIN_DELETE', 'Admin User Deletion'),
    ]

    action_id = models.CharField(max_length=128, unique=True, db_index=True)
    action_type = models.CharField(max_length=30, choices=ACTION_TYPES)
    admin_username = models.CharField(max_length=255)
    affected_record_id = models.CharField(max_length=100)
    affected_record_type = models.CharField(max_length=50, help_text="Model name (e.g., 'Poster', 'Order')")
    admin_id = models.CharField(max_length=100, blank=True, default='')
    previous_state = models.JSONField()
    restoration_data = models.JSONField()
    created_at = models.DateTimeField(auto_now_add=True)
    expiry_at = models.DateTimeField()
    executed = models.BooleanField(default=False)
    status = models.CharField(
        max_length=16,
        choices=[
            ('pending', 'Pending'),
            ('undone', 'Undone'),
            ('expired', 'Expired'),
            ('conflicted', 'Conflicted'),
        ],
        default='pending',
    )

    class Meta:
        db_table = 'undo_action'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['action_id', 'executed']),
            models.Index(fields=['admin_username', 'created_at']),
            models.Index(fields=['expiry_at'], name='undo_expiry_idx'),
        ]

    def __str__(self):
        return f"Undo: {self.action_type} #{self.action_id}"

    @property
    def is_valid(self):
        """Check if the undo action can still be executed."""
        from django.utils import timezone
        return (
            self.status == 'pending'
            and not self.executed
            and timezone.now() < self.expiry_at
        )