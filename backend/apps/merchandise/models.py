"""
Merchandise Marketplace Database Models (PostgreSQL)
-----------------------------------------------------
Completely independent from poster-specific pricing models.
Supports:
- Hierarchical MerchandiseCategory (parent/child, unlimited custom categories, SEO, recycle-bin soft delete)
- MerchandiseProduct (multi-image gallery, SKU, fixed selling/MRP/admin-only cost price, stock, badges, SEO)
- MerchandiseProductVariant (flexible per-product option schemas like Size/Colour/Capacity, variant price & stock)
- MerchandiseStockMovement (audit trail for inventory changes)
"""

import uuid
from decimal import Decimal

from django.db import models
from django.db.models import Q
from PIL import Image


def _detect_image_ext(file_obj):
    if not file_obj:
        return 'img'
    position = file_obj.tell() if hasattr(file_obj, 'tell') else 0
    try:
        file_obj.seek(0)
        with Image.open(file_obj) as image:
            image_format = image.format
    except Exception:
        image_format = None
    finally:
        if hasattr(file_obj, 'seek'):
            file_obj.seek(position)
    return {
        'JPEG': 'jpg',
        'PNG': 'png',
        'WEBP': 'webp',
    }.get(image_format, 'img')


def merchandise_category_image_upload_to(instance, _filename):
    ext = _detect_image_ext(getattr(instance.image, 'file', None))
    return f'merchandise/categories/{uuid.uuid4().hex}.{ext}'


def merchandise_product_image_upload_to(instance, _filename):
    ext = _detect_image_ext(getattr(instance.image, 'file', None))
    return f'merchandise/products/{uuid.uuid4().hex}.{ext}'


def merchandise_variant_image_upload_to(instance, _filename):
    ext = _detect_image_ext(getattr(instance.image, 'file', None))
    return f'merchandise/variants/{uuid.uuid4().hex}.{ext}'


class MerchandiseCategory(models.Model):
    """
    Dynamic merchandise categories (T-Shirts, Mugs, Tote Bags, Hoodies, Stationery, etc.).
    Supports parent/child hierarchy, SEO metadata, display ordering, and soft deletion.
    """
    name = models.CharField(max_length=120)
    slug = models.SlugField(max_length=140, unique=True)
    parent = models.ForeignKey(
        'self',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='children',
        help_text='Optional parent category for hierarchical organization.',
    )
    description = models.TextField(blank=True, default='')
    image = models.ImageField(
        upload_to=merchandise_category_image_upload_to,
        null=True,
        blank=True,
    )
    display_order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True, db_index=True)
    is_archived = models.BooleanField(default=False, db_index=True)
    is_featured = models.BooleanField(default=False, db_index=True)
    seo_title = models.CharField(max_length=200, blank=True, default='')
    seo_description = models.CharField(max_length=500, blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'merchandise_category'
        ordering = ['display_order', 'name', 'id']
        verbose_name = 'Merchandise Category'
        verbose_name_plural = 'Merchandise Categories'
        indexes = [
            models.Index(fields=['slug'], name='merch_cat_slug_idx'),
            models.Index(fields=['is_active', 'is_archived', 'display_order'], name='merch_cat_active_ord_idx'),
        ]

    def __str__(self):
        return self.name


class MerchandiseProduct(models.Model):
    """
    Merchandise catalog items with independent fixed pricing, optional variants,
    stock management, badges, homepage visibility flags, and SEO metadata.
    """
    title = models.CharField(max_length=255)
    slug = models.SlugField(max_length=255, unique=True)
    description = models.TextField(blank=True, default='')
    sku = models.CharField(max_length=100, unique=True)

    category = models.ForeignKey(
        MerchandiseCategory,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='primary_products',
        help_text='Primary merchandise category.',
    )
    categories = models.ManyToManyField(
        MerchandiseCategory,
        blank=True,
        related_name='products',
        help_text='All assigned merchandise categories.',
    )

    # Independent merchandise pricing (NEVER uses poster global pricing profiles)
    selling_price = models.DecimalField(max_digits=10, decimal_places=2)
    original_price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
        help_text='Optional MRP / original price shown crossed out when greater than selling_price.',
    )
    cost_price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
        help_text='Admin-only cost price. Never exposed in customer APIs.',
    )

    # Inventory (used directly when has_variants=False; variants track their own stock when enabled)
    stock_quantity = models.PositiveIntegerField(default=0)
    low_stock_threshold = models.PositiveIntegerField(default=5)

    # Flexible variation schema e.g. ["Size", "Colour"] or ["Capacity", "Colour"] or []
    has_variants = models.BooleanField(default=False)
    variant_options_schema = models.JSONField(
        default=list,
        blank=True,
        help_text='Ordered list of option names used by this product variants, e.g. ["Size", "Colour"].',
    )

    # Visibility & merchandising flags
    is_active = models.BooleanField(default=True, db_index=True)
    is_archived = models.BooleanField(default=False, db_index=True)
    is_featured = models.BooleanField(default=False, db_index=True)
    is_new_arrival = models.BooleanField(default=False, db_index=True)
    is_best_seller = models.BooleanField(default=False, db_index=True)
    is_promotional = models.BooleanField(default=False, db_index=True)
    display_order = models.PositiveIntegerField(default=0)
    badges = models.JSONField(default=list, blank=True)

    # SEO metadata
    seo_title = models.CharField(max_length=200, blank=True, default='')
    seo_description = models.CharField(max_length=500, blank=True, default='')

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'merchandise_product'
        ordering = ['display_order', '-created_at', 'id']
        verbose_name = 'Merchandise Product'
        verbose_name_plural = 'Merchandise Products'
        constraints = [
            models.CheckConstraint(
                condition=Q(selling_price__gt=0),
                name='merch_prod_selling_price_gt_0',
            ),
            models.CheckConstraint(
                condition=Q(original_price__isnull=True) | Q(original_price__gt=0),
                name='merch_prod_orig_price_gt_0',
            ),
        ]
        indexes = [
            models.Index(fields=['is_active', 'is_archived', '-created_at'], name='merch_prod_pub_idx'),
            models.Index(fields=['is_featured', 'is_active', 'is_archived'], name='merch_prod_feat_idx'),
            models.Index(fields=['selling_price'], name='merch_prod_price_idx'),
        ]

    @property
    def total_available_stock(self) -> int:
        if self.has_variants:
            active_variants = [v for v in self.variants.all() if v.is_active]
            return sum(v.stock_quantity for v in active_variants)
        return self.stock_quantity

    def __str__(self):
        return f"{self.title} ({self.sku})"


class MerchandiseProductImage(models.Model):
    """Multi-image gallery for merchandise products."""
    product = models.ForeignKey(
        MerchandiseProduct,
        on_delete=models.CASCADE,
        related_name='images',
    )
    image = models.ImageField(upload_to=merchandise_product_image_upload_to)
    alt_text = models.CharField(max_length=255, blank=True, default='')
    is_primary = models.BooleanField(default=False)
    display_order = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'merchandise_product_image'
        ordering = ['-is_primary', 'display_order', 'id']
        verbose_name = 'Merchandise Product Image'
        verbose_name_plural = 'Merchandise Product Images'

    def __str__(self):
        return f"Image #{self.id} for {self.product.title}"


class MerchandiseProductVariant(models.Model):
    """
    Flexible merchandise variation (e.g. Size=L & Colour=Black, or Capacity=350ml & Colour=White).
    Price overrides product.selling_price only when explicitly set (> 0).
    """
    product = models.ForeignKey(
        MerchandiseProduct,
        on_delete=models.CASCADE,
        related_name='variants',
    )
    sku = models.CharField(max_length=120, unique=True, null=True, blank=True)
    options = models.JSONField(
        default=dict,
        help_text='Key/value variation attributes, e.g. {"Size": "L", "Colour": "Black"}.',
    )
    price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
        help_text='Optional variant-specific selling price. Falls back to product.selling_price when blank.',
    )
    original_price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
    )
    cost_price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
        help_text='Admin-only cost price.',
    )
    stock_quantity = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True, db_index=True)
    image = models.ImageField(
        upload_to=merchandise_variant_image_upload_to,
        null=True,
        blank=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'merchandise_product_variant'
        ordering = ['id']
        verbose_name = 'Merchandise Product Variant'
        verbose_name_plural = 'Merchandise Product Variants'
        constraints = [
            models.CheckConstraint(
                condition=Q(price__isnull=True) | Q(price__gt=0),
                name='merch_var_price_gt_0',
            ),
        ]
        indexes = [
            models.Index(fields=['product', 'is_active'], name='merch_var_prod_act_idx'),
        ]

    @property
    def effective_price(self) -> Decimal:
        if self.price is not None and self.price > Decimal('0.00'):
            return self.price
        return self.product.selling_price

    @property
    def effective_original_price(self):
        if self.original_price is not None and self.original_price > Decimal('0.00'):
            return self.original_price
        return self.product.original_price

    def format_options_label(self) -> str:
        if not isinstance(self.options, dict) or not self.options:
            return ''
        return ' / '.join(f"{k}: {v}" for k, v in self.options.items() if str(v).strip())

    def __str__(self):
        label = self.format_options_label() or f"Variant #{self.id}"
        return f"{self.product.title} — {label}"


class MerchandiseStockMovement(models.Model):
    """Audit trail for all merchandise inventory adjustments, sales, cancellations, and returns."""
    MOVEMENT_TYPES = [
        ('SALE', 'Order Sale'),
        ('RESTOCK', 'Restock'),
        ('ADJUSTMENT', 'Manual Adjustment'),
        ('RETURN', 'Return'),
        ('CANCEL_RESTORE', 'Order Cancel Restore'),
    ]

    product = models.ForeignKey(
        MerchandiseProduct,
        on_delete=models.CASCADE,
        related_name='stock_movements',
    )
    variant = models.ForeignKey(
        MerchandiseProductVariant,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='stock_movements',
    )
    movement_type = models.CharField(max_length=24, choices=MOVEMENT_TYPES)
    quantity_change = models.IntegerField()
    running_balance = models.PositiveIntegerField()
    reason = models.CharField(max_length=255, blank=True, default='')
    admin = models.CharField(max_length=150, blank=True, default='SYSTEM')
    order = models.ForeignKey(
        'orders.Order',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='merchandise_stock_movements',
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'merchandise_stock_movement'
        ordering = ['-created_at', '-id']
        indexes = [
            models.Index(fields=['product', '-created_at'], name='merch_sm_prod_idx'),
        ]

    def __str__(self):
        return f"{self.movement_type} {self.quantity_change:+d} {self.product.sku}"
