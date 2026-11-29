"""
Coupon and Discount Models (PostgreSQL)
---------------------------------------
Handles coupon creation, usage tracking, and discount application.
"""

from django.db import models


class Coupon(models.Model):
    """
    Discount coupons for orders.
    """
    DISCOUNT_TYPES = [
        ('PERCENTAGE', 'Percentage'),
        ('FIXED', 'Fixed Amount'),
        ('FREE_SHIPPING', 'Free Shipping'),
    ]

    code = models.CharField(max_length=32, unique=True, db_index=True)
    discount_type = models.CharField(max_length=15, choices=DISCOUNT_TYPES)
    discount_value = models.DecimalField(max_digits=10, decimal_places=2)
    min_order_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    max_discount_amount = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    start_date = models.DateTimeField()
    expiry_date = models.DateTimeField()
    usage_limit = models.PositiveIntegerField(null=True, blank=True)
    per_customer_limit = models.PositiveIntegerField(default=1)
    usage_count = models.PositiveIntegerField(default=0)
    applicable_products = models.ManyToManyField(
        'products.Poster',
        blank=True,
        related_name='coupons'
    )
    applicable_categories = models.ManyToManyField(
        'products.Category',
        blank=True
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'promotions_coupon'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['code'], name='coupon_code_idx'),
            models.Index(fields=['is_active', 'expiry_date']),
        ]

    def __str__(self):
        return f"Coupon: {self.code}"

    @property
    def is_expired(self):
        from django.utils import timezone
        return timezone.now() > self.expiry_date

    @property
    def is_usage_limit_reached(self):
        if self.usage_limit is None:
            return False
        return self.usage_count >= self.usage_limit

    def can_be_used(self, order_total=0, is_first_order=False, user_id=None):
        """Check if coupon can be applied to an order."""
        from django.utils import timezone

        if not self.is_active:
            return False, "Coupon is not active."
        if self.is_expired:
            return False, "Coupon has expired."
        if self.is_usage_limit_reached:
            return False, "Coupon usage limit reached."
        if order_total < self.min_order_amount:
            return False, f"Minimum order amount ₹{self.min_order_amount} required."

        return True, "Valid"


class CouponUsage(models.Model):
    """
    Tracks individual coupon redemptions for analytics.
    """
    coupon = models.ForeignKey(Coupon, on_delete=models.CASCADE, related_name='usages')
    order = models.ForeignKey('orders.Order', on_delete=models.CASCADE, related_name='coupon_usages')
    used_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'promotions_couponusage'
        ordering = ['-used_at']
        indexes = [
            models.Index(fields=['coupon', 'order']),
        ]

    def __str__(self):
        return f"{self.coupon.code} used in Order #{self.order.id}"