"""
Inventory Management Models (PostgreSQL)
-----------------------------------------
Tracks stock movements, adjustments, and inventory history for products.
"""

from django.db import models


class StockMovement(models.Model):
    """
    Tracks inventory adjustments: stock addition, deductions,
    damages, returns, and manual adjustments.
    """
    MOVEMENT_TYPES = [
        ('ADJUSTMENT', 'Manual Adjustment'),
        ('PURCHASE', 'Purchase Receipt'),
        ('SALE', 'Sale Deduction'),
        ('RETURN', 'Customer Return'),
        ('DAMAGED', 'Damaged Goods'),
        ('CORRECTION', 'Correction'),
    ]

    poster = models.ForeignKey(
        'products.Poster',
        on_delete=models.CASCADE,
        related_name='stock_movements'
    )
    movement_type = models.CharField(max_length=16, choices=MOVEMENT_TYPES)
    quantity_change = models.IntegerField(help_text="Positive for additions, negative for deductions")
    running_balance = models.PositiveIntegerField()
    reason = models.CharField(max_length=255, blank=True)
    admin = models.CharField(max_length=255, help_text="Username of admin making the adjustment")
    note = models.TextField(blank=True)
    order = models.ForeignKey(
        'orders.Order',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='stock_movements'
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'inventory_stockmovement'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['poster', 'created_at']),
            models.Index(fields=['movement_type', 'created_at']),
        ]

    def __str__(self):
        return f"{self.movement_type} #{self.id} - {self.poster.title}"