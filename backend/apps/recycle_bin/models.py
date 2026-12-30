"""
Centralized Recycle Bin Models (PostgreSQL)
-------------------------------------------
Single authoritative store for soft-deleted / archived admin items across:
Products, Collections, Categories, Customers, Orders, Coupons,
Announcements, Promotional Banners, and Inventory records.
No countdown or auto-delete timers — items stay until restored or permanently deleted.
"""

from django.db import models


class RecycleBinEntry(models.Model):
    ITEM_TYPE_CHOICES = [
        ('PRODUCT', 'Product'),
        ('COLLECTION', 'Collection'),
        ('CATEGORY', 'Category'),
        ('CUSTOMER', 'Customer'),
        ('ORDER', 'Order'),
        ('COUPON', 'Coupon'),
        ('ANNOUNCEMENT', 'Announcement'),
        ('BANNER', 'Promotional Banner'),
        ('INVENTORY', 'Inventory Record'),
        ('MERCHANDISE_CATEGORY', 'Merchandise Category'),
        ('MERCHANDISE_PRODUCT', 'Merchandise Product'),
    ]

    item_type = models.CharField(max_length=30, choices=ITEM_TYPE_CHOICES, db_index=True)
    original_id = models.CharField(max_length=64, db_index=True)
    item_name = models.CharField(max_length=255)
    original_section = models.CharField(max_length=100)
    deleted_by = models.CharField(max_length=150, default='admin')
    deleted_at = models.DateTimeField(auto_now_add=True, db_index=True)
    metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        db_table = 'recycle_bin_entry'
        ordering = ['-deleted_at', '-id']
        constraints = [
            models.UniqueConstraint(
                fields=['item_type', 'original_id'],
                name='unique_recycle_entry_type_id',
            ),
        ]
        indexes = [
            models.Index(fields=['item_type', '-deleted_at'], name='rb_type_del_idx'),
        ]

    def __str__(self):
        return f"[{self.item_type}] {self.item_name} (#{self.original_id})"
