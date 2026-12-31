"""
Poster Product Database Models (PostgreSQL)
-------------------------------------------
Stores the catalog of vintage and classic Bengali posters.
Includes fields for English and Bengali titles, category classification,
single artwork image upload, manual base pricing, and real-time inventory count[cite: 1].
"""

import uuid

from django.db import models
from PIL import Image


def poster_image_upload_to(instance, _filename):
    uploaded_file = instance.image.file
    position = uploaded_file.tell() if hasattr(uploaded_file, 'tell') else 0
    try:
        uploaded_file.seek(0)
        with Image.open(uploaded_file) as image:
            image_format = image.format
    finally:
        if hasattr(uploaded_file, 'seek'):
            uploaded_file.seek(position)
    extension = {
        'JPEG': 'jpg',
        'PNG': 'png',
        'WEBP': 'webp',
    }.get(image_format, 'img')
    return f'posters/{uuid.uuid4().hex}.{extension}'


def poster_framed_image_upload_to(instance, _filename):
    uploaded_file = instance.framed_image.file
    position = uploaded_file.tell() if hasattr(uploaded_file, 'tell') else 0
    try:
        uploaded_file.seek(0)
        with Image.open(uploaded_file) as image:
            image_format = image.format
    finally:
        if hasattr(uploaded_file, 'seek'):
            uploaded_file.seek(position)
    extension = {
        'JPEG': 'jpg',
        'PNG': 'png',
        'WEBP': 'webp',
    }.get(image_format, 'img')
    return f'posters/framed/{uuid.uuid4().hex}.{extension}'


class Poster(models.Model):
    """
    Primary catalog table stored in PostgreSQL (`products_poster`)[cite: 1].
    Publicly visible to storefront visitors, while creation, updates,
    and stock adjustments are restricted to administrators[cite: 1].
    """

    CATEGORY_CHOICES = [
        ('Classic Cinema', 'Classic Cinema (সত্যজিৎ, ঋত্বিক, মৃণাল)'),
        ('Literature & Poetry', 'Literature & Poetry (রবীন্দ্রনাথ, নজরুল)'),
        ('Vintage Kolkata', 'Vintage Kolkata & Heritage (কলকাতা ট্রাম ও স্থাপত্য)'),
        ('Theatre & Culture', 'Theatre & Culture (নাট্য ও যাত্রা)'),
        ('Modern Bangla', 'Modern Bangla Art & Typography'),
    ]

    title = models.CharField(
        max_length=255,
        help_text="Primary display title in English (e.g., 'Apur Sansar - The World of Apu')."
    )
    bengali_title = models.CharField(
        max_length=255,
        blank=True,
        help_text="Bengali script title (e.g., 'অপুর সংসার')."
    )
    description = models.TextField(
        blank=True,
        help_text="Detailed story, historical context, paper texture, and artist notes."
    )
    description_bn = models.TextField(
        blank=True,
        help_text="Bengali description of the poster."
    )
    sku = models.CharField(
        max_length=100,
        blank=True,
        help_text="Stock Keeping Unit identifier (e.g., POSTER-001)."
    )
    tags = models.CharField(
        max_length=500,
        blank=True,
        help_text="Comma-separated tags for filtering (e.g., 'vintage, art, cinema')."
    )
    category = models.CharField(
        max_length=100,
        default='Classic Cinema',
        blank=True,
        help_text="Primary storefront category name (legacy sync field; dynamic categories supported without hardcoded choices)."
    )
    # Legacy category field - will be deprecated in favor of category_fk / categories M2M
    category_fk = models.ForeignKey(
        'products.Category',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='posters',
        help_text="Primary modern category classification (new admin interface)."
    )
    categories = models.ManyToManyField(
        'products.Category',
        blank=True,
        related_name='assigned_posters',
        help_text="One or more dynamic categories assigned to this poster."
    )

    # Single primary artwork image uploaded manually by the admin
    image = models.ImageField(
        upload_to=poster_image_upload_to,
        help_text="High-resolution poster image file stored in media/posters/."
    )
    # Optional single additional image showing the framed version of the poster
    framed_image = models.ImageField(
        upload_to=poster_framed_image_upload_to,
        null=True,
        blank=True,
        help_text="Optional framed poster preview image shown when customer selects With Frame."
    )
    image_alt = models.CharField(
        max_length=255,
        blank=True,
        help_text="Accessible alternative text for the poster image."
    )

    # Pricing fields
    base_price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        help_text="Regular/selling price in INR (the price customers pay)[cite: 1]."
    )
    mrp = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
        help_text="Maximum Retail Price (shown as crossed-out price for discount display)."
    )
    cost_price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
        help_text="Cost of goods (used for internal profit calculation, not shown to customers)."
    )

    # Inventory
    stock = models.PositiveIntegerField(
        default=0,
        help_text="Units physically in stock; decremented during customer checkout[cite: 1]."
    )
    low_stock_threshold = models.PositiveIntegerField(
        default=5,
        help_text="Alert threshold: products at or below this count are flagged as low stock."
    )

    # Dynamic pricing & purchase mode flags
    PRICING_MODE_STANDARD = 'STANDARD'
    PRICING_MODE_SPECIAL = 'SPECIAL'
    PRICING_MODE_CHOICES = [
        (PRICING_MODE_STANDARD, 'Standard Global Pricing'),
        (PRICING_MODE_SPECIAL, 'Special Admin-Controlled Pricing'),
    ]

    pricing_mode = models.CharField(
        max_length=16,
        choices=PRICING_MODE_CHOICES,
        default=PRICING_MODE_STANDARD,
        db_index=True,
        help_text="STANDARD uses global mixed-design bulk pricing; SPECIAL uses individual fixed size prices."
    )
    bulk_discount_enabled = models.BooleanField(
        default=True,
        help_text="Master toggle enabling quantity-based bulk discount tiers for this poster."
    )
    allow_individual_purchase = models.BooleanField(
        default=True,
        help_text="Allow customers to purchase single/small individual quantities."
    )
    allow_bulk_purchase = models.BooleanField(
        default=True,
        help_text="Allow customers to purchase bulk quantities and receive bulk discount tiers."
    )

    # Dynamic pricing profile & framing configuration
    pricing_profile = models.ForeignKey(
        'products.GlobalPricingProfile',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='posters',
        help_text="Assigned global pricing profile (optional; falls back to default active profile)."
    )
    allow_framed = models.BooleanField(
        default=True,
        help_text="Allow customers to purchase this poster with a frame."
    )
    allow_unframed = models.BooleanField(
        default=True,
        help_text="Allow customers to purchase this poster without a frame."
    )
    FRAME_MODE_OVERRIDE_CHOICES = [
        ('', 'Use Profile Default'),
        ('ADDITIONAL', 'Additional Frame Price'),
        ('TOTAL', 'Total Framed Price'),
    ]
    frame_pricing_mode = models.CharField(
        max_length=16,
        blank=True,
        default='',
        choices=FRAME_MODE_OVERRIDE_CHOICES,
        help_text="Optional per-product override for frame pricing mode."
    )

    # Dynamic materials relationship & notes
    materials = models.ManyToManyField(
        'products.ProductMaterial',
        blank=True,
        related_name='posters',
        help_text="Dynamic product materials assigned to this poster."
    )
    material_notes = models.TextField(
        blank=True,
        default='',
        help_text="Optional product-specific material description shown on the storefront."
    )

    # Status flags
    is_active = models.BooleanField(
        default=True,
        help_text="Controls storefront visibility. If unchecked, the item is hidden from customers."
    )
    is_archived = models.BooleanField(
        default=False,
        help_text="Archived products are hidden from both storefront and active admin lists."
    )
    is_featured = models.BooleanField(
        default=False,
        help_text="Marks the product as featured on the homepage."
    )
    is_new_arrival = models.BooleanField(
        default=False,
        help_text="Marks the product as a new arrival."
    )
    is_best_seller = models.BooleanField(
        default=False,
        help_text="Marks the product as a best seller."
    )
    is_trending = models.BooleanField(
        default=False,
        help_text="Marks the product with a Trending badge."
    )
    is_limited_edition = models.BooleanField(
        default=False,
        help_text="Marks the product with a Limited Edition badge."
    )
    is_on_sale = models.BooleanField(
        default=False,
        help_text="Marks the product with a Sale badge."
    )
    custom_badges = models.JSONField(
        default=list,
        blank=True,
        help_text="Optional list of custom admin badge labels shown on the storefront."
    )

    # Timestamps
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'products_poster'
        verbose_name = 'Poster'
        verbose_name_plural = 'Posters'
        ordering = ['-created_at']
        indexes = [
            models.Index(
                fields=['stock'],
                condition=models.Q(is_active=True),
                name='active_poster_stock_idx',
            ),
            models.Index(
                fields=['is_active', 'is_archived', 'created_at'],
                name='poster_active_arch_crt_idx',
            ),
            models.Index(
                fields=['is_active', 'is_archived', 'is_featured'],
                name='poster_active_arch_feat_idx',
            ),
        ]

    def __str__(self):
        if self.bengali_title:
            return f"{self.title} ({self.bengali_title})"
        return self.title


class Category(models.Model):
    """
    Product categories with English and Bengali names.
    Used by the new admin interface for flexible category management.
    """
    name_en = models.CharField(max_length=100, unique=True)
    name_bn = models.CharField(max_length=100, blank=True)
    slug = models.SlugField(unique=True)
    description = models.TextField(blank=True)
    thumbnail = models.ImageField(
        upload_to='categories/',
        null=True,
        blank=True,
        help_text="Optional category thumbnail image."
    )
    display_order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    product_count = models.PositiveIntegerField(default=0, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'products_category'
        verbose_name = 'Category'
        verbose_name_plural = 'Categories'
        ordering = ['display_order', 'name_en']
        indexes = [
            models.Index(fields=['slug'], name='category_slug_idx'),
            models.Index(fields=['is_active', 'display_order']),
        ]

    def __str__(self):
        return self.name_en


class Collection(models.Model):
    """
    Collections like 'Best Sellers', 'New Arrivals', 'Festival Special'.
    Supports manual or rule-based product assignment.
    """
    RULE_TYPE_CHOICES = [
        ('MANUAL', 'Manual Selection'),
        ('BEST_SELLERS', 'Best Sellers'),
        ('NEW_ARRIVALS', 'New Arrivals'),
        ('TRENDING', 'Trending'),
        ('FESTIVAL_SPECIAL', 'Festival Special'),
        ('LIMITED_EDITION', 'Limited Edition'),
        ('TAG_MATCH', 'Tag Match'),
    ]

    name_en = models.CharField(max_length=100)
    name_bn = models.CharField(max_length=100, blank=True)
    slug = models.SlugField(unique=True)
    rule_type = models.CharField(
        max_length=30,
        choices=RULE_TYPE_CHOICES,
        default='MANUAL',
        help_text="Assignment method: manual or automated rule."
    )
    rule_value = models.CharField(
        max_length=255,
        blank=True,
        default='',
        help_text="Optional rule value (e.g. specific tag name)."
    )
    display_order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    is_featured = models.BooleanField(
        default=False,
        db_index=True,
        help_text="Marks this collection to appear in the Featured Collections section on the Home Page."
    )
    show_on_home = models.BooleanField(
        default=True,
        db_index=True,
        help_text="Controls whether this collection is eligible to display on the Home Page."
    )
    description = models.TextField(blank=True)
    thumbnail = models.ImageField(
        upload_to='collections/',
        null=True,
        blank=True,
        help_text="Optional collection thumbnail image."
    )
    banner = models.ImageField(
        upload_to='collections/banners/',
        null=True,
        blank=True,
        help_text="Optional collection banner image."
    )
    discount_percent = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        null=True,
        blank=True,
        help_text="Optional collection-wide promotional discount percentage (0-100)."
    )
    # Independent purchasable bundle fields (never mutates individual product prices)
    is_bundle = models.BooleanField(
        default=True,
        help_text="When enabled, customers can purchase this collection as an independent bundle."
    )
    bundle_price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
        help_text="Independent fixed selling price for the entire collection bundle in INR."
    )
    bundle_size_prices = models.JSONField(
        default=dict,
        blank=True,
        help_text="Optional per-size independent bundle pricing configuration."
    )
    allow_framed = models.BooleanField(
        default=True,
        help_text="Allow purchasing this collection bundle with frames."
    )
    allow_unframed = models.BooleanField(
        default=True,
        help_text="Allow purchasing this collection bundle without frames."
    )
    bundle_materials = models.ManyToManyField(
        'products.ProductMaterial',
        blank=True,
        related_name='bundle_collections',
        help_text="Optional materials configured specifically for this collection bundle."
    )
    bundle_description = models.TextField(
        blank=True,
        default='',
        help_text="Optional bundle-specific purchase description shown on the collection detail page."
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'products_collection'
        verbose_name = 'Collection'
        verbose_name_plural = 'Collections'
        ordering = ['display_order', 'name_en']
        indexes = [
            models.Index(fields=['slug'], name='collection_slug_idx'),
        ]

    def __str__(self):
        return self.name_en


class CollectionItem(models.Model):
    """
    Many-to-many relationship: products in collections.
    """
    collection = models.ForeignKey(
        Collection,
        on_delete=models.CASCADE,
        related_name='items'
    )
    poster = models.ForeignKey(
        'products.Poster',
        on_delete=models.CASCADE,
        related_name='collection_items'
    )
    display_order = models.PositiveIntegerField(default=0)
    custom_price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
        help_text="Optional collection-specific base price override in INR."
    )
    custom_unframed_price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
        help_text="Optional collection-specific unframed price override."
    )
    custom_framed_price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
        help_text="Optional collection-specific framed price override."
    )
    custom_size_prices = models.JSONField(
        default=dict,
        blank=True,
        help_text="Optional per-size collection overrides, e.g. {'A4': {'unframed': '199.00', 'framed': '599.00'}}."
    )
    custom_options = models.JSONField(
        default=list,
        blank=True,
        help_text="Optional collection-specific purchasing options."
    )
    custom_description = models.TextField(
        blank=True,
        default='',
        help_text="Optional collection-specific product description shown when viewing through this collection."
    )
    custom_materials = models.ManyToManyField(
        'products.ProductMaterial',
        blank=True,
        related_name='collection_items',
        help_text="Optional collection-specific materials configured for this product inside this collection."
    )
    discount_percent = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        null=True,
        blank=True,
        help_text="Optional item-specific collection discount percentage."
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'products_collectionitem'
        unique_together = ['collection', 'poster']
        ordering = ['display_order']
        verbose_name = 'Collection Item'
        verbose_name_plural = 'Collection Items'

    def __str__(self):
        return f"{self.collection.name_en}: {self.poster.title}"


class PosterSizePricing(models.Model):
    """
    Stores per-product, per-size dynamic base pricing configuration.
    Supports A5, A4, and A3 with independent enablement and bulk-discount toggles.
    """

    SIZE_A5 = 'A5'
    SIZE_A4 = 'A4'
    SIZE_A3 = 'A3'
    SIZE_CHOICES = [
        (SIZE_A5, 'A5'),
        (SIZE_A4, 'A4'),
        (SIZE_A3, 'A3'),
    ]
    SIZE_ORDER = {SIZE_A5: 0, SIZE_A4: 1, SIZE_A3: 2}

    poster = models.ForeignKey(
        Poster,
        on_delete=models.CASCADE,
        related_name='size_pricings',
        help_text="Poster product this size pricing configuration belongs to.",
    )
    size = models.CharField(
        max_length=20,
        help_text="Poster print size (e.g., A5, A4, A3, or custom size).",
    )
    name = models.CharField(
        max_length=60,
        blank=True,
        default='',
        help_text="Optional display name override for this size.",
    )
    dimensions = models.CharField(
        max_length=100,
        blank=True,
        default='',
        help_text="Optional dimensions display label override.",
    )
    base_price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        help_text="Regular single-poster price in INR for this size.",
    )
    frame_price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
        help_text="Optional per-product custom frame price override in INR.",
    )
    allow_framed = models.BooleanField(
        null=True,
        blank=True,
        help_text="Optional size-level override for framed purchasing (null = inherit).",
    )
    allow_unframed = models.BooleanField(
        null=True,
        blank=True,
        help_text="Optional size-level override for unframed purchasing (null = inherit).",
    )
    is_enabled = models.BooleanField(
        default=True,
        help_text="Controls whether this size is available for purchase.",
    )
    bulk_discount_enabled = models.BooleanField(
        default=True,
        help_text="Controls whether bulk quantity tiers apply to this size.",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'products_postersizepricing'
        verbose_name = 'Poster Size Pricing'
        verbose_name_plural = 'Poster Size Pricings'
        ordering = ['poster', 'size']
        constraints = [
            models.UniqueConstraint(
                fields=['poster', 'size'],
                name='unique_poster_size_pricing',
            ),
            models.CheckConstraint(
                condition=models.Q(base_price__gt=0),
                name='poster_size_base_price_gt_0',
            ),
        ]
        indexes = [
            models.Index(fields=['poster', 'is_enabled'], name='size_pricing_poster_active_idx'),
        ]

    def __str__(self):
        return f"{self.poster.title} [{self.size}] — ₹{self.base_price}"


class PosterPricingTier(models.Model):
    """
    Stores arbitrary custom quantity-based pricing tiers for a poster size.
    max_quantity=None represents an open-ended tier (e.g., 7+ or 21+).
    """

    size_pricing = models.ForeignKey(
        PosterSizePricing,
        on_delete=models.CASCADE,
        related_name='tiers',
        help_text="Parent poster size pricing configuration.",
    )
    min_quantity = models.PositiveIntegerField(
        help_text="Minimum quantity (inclusive) for this tier. Must be at least 1.",
    )
    max_quantity = models.PositiveIntegerField(
        null=True,
        blank=True,
        help_text="Maximum quantity (inclusive), or blank for unlimited (N+).",
    )
    tier_price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        help_text="Per-poster price in INR when quantity falls in this tier.",
    )
    is_active = models.BooleanField(
        default=True,
        help_text="Controls whether this tier participates in pricing calculations.",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'products_posterpricingtier'
        verbose_name = 'Poster Pricing Tier'
        verbose_name_plural = 'Poster Pricing Tiers'
        ordering = ['min_quantity', 'id']
        constraints = [
            models.CheckConstraint(
                condition=models.Q(min_quantity__gte=1),
                name='pricing_tier_min_qty_gte_1',
            ),
            models.CheckConstraint(
                condition=models.Q(max_quantity__isnull=True) | models.Q(max_quantity__gte=models.F('min_quantity')),
                name='pricing_tier_max_gte_min',
            ),
            models.CheckConstraint(
                condition=models.Q(tier_price__gte=0),
                name='pricing_tier_price_gte_0',
            ),
        ]
        indexes = [
            models.Index(fields=['size_pricing', 'is_active', 'min_quantity'], name='tier_lookup_idx'),
        ]

    def __str__(self):
        range_label = f"{self.min_quantity}+" if self.max_quantity is None else f"{self.min_quantity}-{self.max_quantity}"
        return f"{self.size_pricing.poster.title} [{self.size_pricing.size}] {range_label}: ₹{self.tier_price}"


class GlobalPosterPricingTier(models.Model):
    """
    Shared global pricing table for all STANDARD-priced posters.
    Eligible standard posters of the same size are summed across different designs
    in a customer's cart to determine the applicable tier price.
    """

    size = models.CharField(
        max_length=10,
        choices=PosterSizePricing.SIZE_CHOICES,
        db_index=True,
        help_text="Poster print size (A5, A4, or A3).",
    )
    min_quantity = models.PositiveIntegerField(
        help_text="Minimum combined quantity (inclusive) of eligible standard posters of this size.",
    )
    max_quantity = models.PositiveIntegerField(
        null=True,
        blank=True,
        help_text="Maximum combined quantity (inclusive), or blank for unlimited (N+).",
    )
    price_per_poster = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        help_text="Global price per poster in INR when combined quantity falls in this tier.",
    )
    is_active = models.BooleanField(
        default=True,
        help_text="Controls whether this global tier participates in pricing calculations.",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'products_globalposterpricingtier'
        verbose_name = 'Global Poster Pricing Tier'
        verbose_name_plural = 'Global Poster Pricing Tiers'
        ordering = ['size', 'min_quantity', 'id']
        constraints = [
            models.CheckConstraint(
                condition=models.Q(min_quantity__gte=1),
                name='global_tier_min_qty_gte_1',
            ),
            models.CheckConstraint(
                condition=models.Q(max_quantity__isnull=True) | models.Q(max_quantity__gte=models.F('min_quantity')),
                name='global_tier_max_gte_min',
            ),
            models.CheckConstraint(
                condition=models.Q(price_per_poster__gte=0),
                name='global_tier_price_gte_0',
            ),
        ]
        indexes = [
            models.Index(fields=['size', 'is_active', 'min_quantity'], name='global_tier_lookup_idx'),
        ]

    def __str__(self):
        range_label = f"{self.min_quantity}+" if self.max_quantity is None else f"{self.min_quantity}-{self.max_quantity}"
        return f"Global [{self.size}] {range_label}: ₹{self.price_per_poster}"


class FrameType(models.Model):
    """
    Future-extensible frame type catalog.
    Currently only the default global frame type is active for storefront purchasing.
    """
    code = models.CharField(max_length=40, unique=True)
    name = models.CharField(max_length=100)
    description = models.TextField(blank=True, default='')
    is_default = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    display_order = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'products_frametype'
        ordering = ['display_order', 'id']
        verbose_name = 'Frame Type'
        verbose_name_plural = 'Frame Types'

    def __str__(self):
        return self.name


class GlobalPricingProfile(models.Model):
    """
    Independent global pricing profiles (e.g., Standard Pricing, Festival Pricing, Premium Pricing).
    Each profile stores its own sizes, bulk quantity tiers, and frame pricing settings.
    """
    FRAME_PRICING_MODE_ADDITIONAL = 'ADDITIONAL'
    FRAME_PRICING_MODE_TOTAL = 'TOTAL'
    FRAME_PRICING_MODE_CHOICES = [
        (FRAME_PRICING_MODE_ADDITIONAL, 'Additional Frame Price (Poster Base + Frame Price)'),
        (FRAME_PRICING_MODE_TOTAL, 'Total Framed Price (Frame Price is Complete Framed Price)'),
    ]

    name = models.CharField(max_length=120, unique=True)
    slug = models.SlugField(max_length=140, unique=True)
    description = models.TextField(blank=True, default='')
    is_default = models.BooleanField(default=False, db_index=True)
    is_active = models.BooleanField(default=True, db_index=True)
    allow_framed = models.BooleanField(default=True)
    allow_unframed = models.BooleanField(default=True)
    frame_pricing_mode = models.CharField(
        max_length=16,
        choices=FRAME_PRICING_MODE_CHOICES,
        default=FRAME_PRICING_MODE_ADDITIONAL,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'products_globalpricingprofile'
        ordering = ['-is_default', 'name', 'id']
        verbose_name = 'Global Pricing Profile'
        verbose_name_plural = 'Global Pricing Profiles'

    def __str__(self):
        return f"{self.name}{' (Default)' if self.is_default else ''}"


class GlobalPricingSize(models.Model):
    """
    Per-profile poster size & frame price configuration.
    Supports A5, A4, A3 and future custom sizes added by admins.
    """
    profile = models.ForeignKey(
        GlobalPricingProfile,
        on_delete=models.CASCADE,
        related_name='sizes',
    )
    size_code = models.CharField(max_length=20)
    name = models.CharField(max_length=60, blank=True, default='')
    dimensions = models.CharField(max_length=100, blank=True, default='')
    is_popular = models.BooleanField(default=False)
    base_price = models.DecimalField(max_digits=10, decimal_places=2)
    frame_price = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    allow_framed = models.BooleanField(default=True)
    allow_unframed = models.BooleanField(default=True)
    is_enabled = models.BooleanField(default=True)
    bulk_discount_enabled = models.BooleanField(default=True)
    display_order = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'products_globalpricingsize'
        ordering = ['display_order', 'id']
        constraints = [
            models.UniqueConstraint(
                fields=['profile', 'size_code'],
                name='unique_profile_size_code',
            ),
            models.CheckConstraint(
                condition=models.Q(base_price__gte=0),
                name='global_profile_size_base_gte_0',
            ),
            models.CheckConstraint(
                condition=models.Q(frame_price__gte=0),
                name='global_profile_size_frame_gte_0',
            ),
        ]
        indexes = [
            models.Index(fields=['profile', 'is_enabled'], name='gprof_size_active_idx'),
        ]

    def __str__(self):
        return f"{self.profile.name} [{self.size_code}] Base ₹{self.base_price} / Frame ₹{self.frame_price}"


class GlobalPricingProfileTier(models.Model):
    """
    Quantity-based bulk pricing tiers belonging to a specific GlobalPricingSize.
    """
    pricing_size = models.ForeignKey(
        GlobalPricingSize,
        on_delete=models.CASCADE,
        related_name='tiers',
    )
    min_quantity = models.PositiveIntegerField()
    max_quantity = models.PositiveIntegerField(null=True, blank=True)
    price_per_poster = models.DecimalField(max_digits=10, decimal_places=2)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'products_globalpricingprofiletier'
        ordering = ['min_quantity', 'id']
        constraints = [
            models.CheckConstraint(
                condition=models.Q(min_quantity__gte=1),
                name='gprof_tier_min_gte_1',
            ),
            models.CheckConstraint(
                condition=models.Q(max_quantity__isnull=True) | models.Q(max_quantity__gte=models.F('min_quantity')),
                name='gprof_tier_max_gte_min',
            ),
            models.CheckConstraint(
                condition=models.Q(price_per_poster__gte=0),
                name='gprof_tier_price_gte_0',
            ),
        ]

    def __str__(self):
        range_label = f"{self.min_quantity}+" if self.max_quantity is None else f"{self.min_quantity}-{self.max_quantity}"
        return f"{self.pricing_size} ({range_label}): ₹{self.price_per_poster}"


class ProductCustomPricingOption(models.Model):
    """
    Dynamic product-specific custom purchasing options (e.g., Standard / Premium / Framed combos).
    """
    poster = models.ForeignKey(
        Poster,
        on_delete=models.CASCADE,
        related_name='custom_pricing_options',
    )
    name = models.CharField(max_length=100)
    size = models.CharField(max_length=20)
    dimensions = models.CharField(max_length=100, blank=True, default='')
    is_framed = models.BooleanField(default=False)
    frame_type = models.CharField(max_length=60, blank=True, default='')
    price = models.DecimalField(max_digits=10, decimal_places=2)
    is_active = models.BooleanField(default=True)
    display_order = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'products_productcustompricingoption'
        ordering = ['display_order', 'id']
        constraints = [
            models.CheckConstraint(
                condition=models.Q(price__gt=0),
                name='custom_option_price_gt_0',
            ),
        ]
        indexes = [
            models.Index(fields=['poster', 'is_active'], name='custom_opt_poster_active_idx'),
        ]

    def __str__(self):
        frame_label = 'With Frame' if self.is_framed else 'Without Frame'
        return f"{self.poster.title} — {self.name} ({self.size}, {frame_label}): ₹{self.price}"


class ProductMaterial(models.Model):
    """
    Reusable dynamic product materials catalog managed through the backend.
    """
    name = models.CharField(max_length=120, unique=True)
    description = models.TextField(blank=True, default='')
    is_active = models.BooleanField(default=True)
    display_order = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'products_productmaterial'
        ordering = ['display_order', 'name']
        verbose_name = 'Product Material'
        verbose_name_plural = 'Product Materials'

    def __str__(self):
        return self.name