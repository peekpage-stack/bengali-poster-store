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
    position = uploaded_file.tell()
    try:
        uploaded_file.seek(0)
        with Image.open(uploaded_file) as image:
            image_format = image.format
    finally:
        uploaded_file.seek(position)
    extension = {
        'JPEG': 'jpg',
        'PNG': 'png',
        'WEBP': 'webp',
    }.get(image_format, 'img')
    return f'posters/{uuid.uuid4().hex}.{extension}'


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
        choices=CATEGORY_CHOICES,
        default='Classic Cinema',
        help_text="Primary storefront category classification (legacy enum)."
    )
    # Legacy category field - will be deprecated in favor of category_fk
    category_fk = models.ForeignKey(
        'products.Category',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='posters',
        help_text="Modern category classification (new admin interface)."
    )

    # Single primary artwork image uploaded manually by the admin[cite: 1]
    image = models.ImageField(
        upload_to=poster_image_upload_to,
        help_text="High-resolution poster image file stored in media/posters/[cite: 1]."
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
    description = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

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
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'products_collectionitem'
        unique_together = ['collection', 'poster']
        ordering = ['display_order']
        verbose_name = 'Collection Item'
        verbose_name_plural = 'Collection Items'

    def __str__(self):
        return f"{self.collection.name_en}: {self.poster.title}"