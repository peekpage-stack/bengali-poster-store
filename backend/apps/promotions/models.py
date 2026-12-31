"""
Coupon and Discount Models (PostgreSQL)
---------------------------------------
Handles coupon creation, usage tracking, merchandise + poster eligibility,
and discount application.
"""

from django.db import models


class Coupon(models.Model):
    """
    Discount coupons for orders (supports Posters, Merchandise, or Both).
    """
    DISCOUNT_TYPES = [
        ('PERCENTAGE', 'Percentage'),
        ('FIXED', 'Fixed Amount'),
        ('FREE_SHIPPING', 'Free Shipping'),
    ]

    PRODUCT_TYPE_SCOPES = [
        ('ALL', 'All Products (Posters & Merchandise)'),
        ('POSTER', 'Posters Only'),
        ('MERCHANDISE', 'Merchandise Only'),
    ]

    code = models.CharField(max_length=32, unique=True, db_index=True)
    description = models.CharField(max_length=255, blank=True, default='')
    discount_type = models.CharField(max_length=15, choices=DISCOUNT_TYPES)
    discount_value = models.DecimalField(max_digits=10, decimal_places=2)
    min_order_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    min_quantity = models.PositiveIntegerField(default=0)
    max_discount_amount = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    first_order_only = models.BooleanField(default=False)
    product_type_scope = models.CharField(
        max_length=16,
        choices=PRODUCT_TYPE_SCOPES,
        default='ALL',
    )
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
    applicable_merchandise = models.ManyToManyField(
        'merchandise.MerchandiseProduct',
        blank=True,
        related_name='coupons'
    )
    applicable_merchandise_categories = models.ManyToManyField(
        'merchandise.MerchandiseCategory',
        blank=True,
        related_name='coupons'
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

        now = timezone.now()
        if not self.is_active:
            return False, "Coupon is not active."
        if now < self.start_date:
            return False, "Coupon promotion has not started yet."
        if self.is_expired:
            return False, "Coupon has expired."
        if self.is_usage_limit_reached:
            return False, "Coupon usage limit reached."
        if self.first_order_only and not is_first_order:
            return False, "This coupon is valid on your first order only."
        if order_total < self.min_order_amount:
            return False, f"Minimum order amount ₹{self.min_order_amount} required."

        return True, "Valid"


class CouponUsage(models.Model):
    """
    Tracks individual coupon redemptions for analytics and per-customer limit checks.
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
