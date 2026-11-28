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
    category = models.CharField(
        max_length=100,
        choices=CATEGORY_CHOICES,
        default='Classic Cinema',
        help_text="Primary storefront category classification."
    )

    # Single primary artwork image uploaded manually by the admin[cite: 1]
    image = models.ImageField(
        upload_to=poster_image_upload_to,
        help_text="High-resolution poster image file stored in media/posters/[cite: 1]."
    )

    # Manual pricing and inventory tracking[cite: 1]
    base_price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        help_text="Base manual selling price in INR for the default size (e.g., A4)[cite: 1]."
    )
    stock = models.PositiveIntegerField(
        default=0,
        help_text="Units physically in stock; decremented during customer checkout[cite: 1]."
    )

    # Status & Audit timestamps
    is_active = models.BooleanField(
        default=True,
        help_text="Controls storefront visibility. If unchecked, the item is hidden from customers."
    )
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