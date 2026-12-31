"""
Website Content Models
---------------------
Stores editable content for the public website including:
- Homepage banner text
- Contact information
- About page content
- Payment/return policies
"""

from decimal import Decimal
from django.db import models


class SiteContent(models.Model):
    """
    Key-value store for editable website content.
    Used by admin to manage public-facing text without code changes.
    """
    key = models.CharField(
        max_length=100,
        unique=True,
        help_text="Unique identifier for the content block (e.g., 'homepage_banner', 'contact_email')"
    )
    title_en = models.CharField(max_length=200, help_text="English title for the content")
    title_bn = models.CharField(max_length=200, blank=True, help_text="Bengali title (optional)")
    content_en = models.TextField(help_text="Main content in English")
    content_bn = models.TextField(blank=True, help_text="Main content in Bengali (optional)")
    is_published = models.BooleanField(
        default=True,
        help_text="Only published content blocks are exposed to customers publicly.",
    )
    effective_date = models.DateField(
        null=True,
        blank=True,
        help_text="Official effective date displayed on policy pages.",
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'site_content'
        verbose_name = 'Site Content'
        verbose_name_plural = 'Site Content'

    def __str__(self):
        return self.key

    @property
    def is_active(self):
        """Returns whether this content block is published publicly."""
        return bool(self.is_published)


class SiteSetting(models.Model):
    """
    Global website settings managed by admin.
    """
    name = models.CharField(max_length=100, unique=True)
    value = models.TextField()
    description = models.TextField(blank=True)

    class Meta:
        db_table = 'site_settings'
        verbose_name = 'Site Setting'
        verbose_name_plural = 'Site Settings'

    def __str__(self):
        return f"{self.name}: {self.value[:50]}..."


class SocialMediaLink(models.Model):
    """
    Social media links displayed in the footer.
    """
    platform = models.CharField(max_length=50, unique=True)  # facebook, instagram, twitter, etc.
    url = models.URLField()
    display_order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = 'social_media_links'
        ordering = ['display_order']

    def __str__(self):
        return f"{self.platform}: {self.url}"


class StoreSettings(models.Model):
    """
    Singleton database-backed store configuration for commerce, regional,
    tax/GST, shipping, COD, invoice, and non-secret email metadata.
    """
    # Store Information
    store_name = models.CharField(max_length=150, default='PeekPage — Bengali Poster Store')
    store_tagline = models.CharField(max_length=200, blank=True, default='Curated Bengali Art & Cinema Prints')
    store_description = models.TextField(blank=True, default='Independent Bengali art prints and cinema posters curated in Kolkata.')
    logo_url = models.CharField(max_length=500, blank=True, default='')

    # Contact & Address
    contact_email = models.EmailField(default='support@peekpage.in')
    contact_phone = models.CharField(max_length=30, default='+91 98300 00000')
    whatsapp_number = models.CharField(max_length=30, blank=True, default='')
    store_address = models.TextField(default='College Street, Kolkata, West Bengal 700073, India')
    business_hours = models.CharField(max_length=150, blank=True, default='Mon–Sat, 10:00 AM – 7:00 PM IST')

    # Regional
    currency_code = models.CharField(max_length=10, default='INR')
    currency_symbol = models.CharField(max_length=5, default='₹')
    timezone_name = models.CharField(max_length=64, default='Asia/Kolkata')
    date_format = models.CharField(max_length=32, default='DD MMM YYYY')

    # Tax / GST & Invoice
    gst_enabled = models.BooleanField(default=False)
    gst_number = models.CharField(max_length=32, blank=True, default='')
    tax_percentage = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal('0.00'))
    tax_inclusive = models.BooleanField(default=True)
    invoice_prefix = models.CharField(max_length=20, default='INV-')
    invoice_footer_note = models.CharField(
        max_length=255,
        blank=True,
        default='Thank you for supporting independent Bengali art.',
    )

    # Shipping & Delivery (single authoritative configuration)
    default_shipping_charge = models.DecimalField(max_digits=8, decimal_places=2, default=Decimal('49.00'))
    free_shipping_threshold = models.DecimalField(max_digits=8, decimal_places=2, default=Decimal('299.00'))
    free_shipping_enabled = models.BooleanField(default=True)
    shipping_is_active = models.BooleanField(default=True)
    estimated_delivery_days = models.CharField(max_length=60, default='3–5 business days')

    # Order & COD Configuration
    order_id_prefix = models.CharField(max_length=20, default='ORD-')
    minimum_order_amount = models.DecimalField(max_digits=8, decimal_places=2, default=Decimal('0.00'))
    cod_enabled = models.BooleanField(default=True)
    cod_max_order_amount = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('5000.00'))
    cancellation_window_hours = models.PositiveIntegerField(default=24)

    # Safe Email Metadata (never stores/exposes SMTP passwords or API secrets)
    email_sender_name = models.CharField(max_length=120, default='PeekPage Studio')
    email_sender_address = models.EmailField(default='noreply@peekpage.in')
    email_notifications_enabled = models.BooleanField(default=True)

    # Audit
    updated_by = models.CharField(max_length=255, blank=True, default='')
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'store_settings'
        verbose_name = 'Store Settings'
        verbose_name_plural = 'Store Settings'

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)
        try:
            from .shipping import invalidate_shipping_cache
            invalidate_shipping_cache(self.updated_at)
        except Exception:
            pass

    @classmethod
    def get_solo(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj

    def __str__(self):
        return f"StoreSettings ({self.store_name})"


class ContactInquiry(models.Model):
    """
    Stores customer enquiries submitted from the Contact Us page so nothing is lost.
    """
    STATUS_CHOICES = [
        ('NEW', 'New'),
        ('IN_PROGRESS', 'In Progress'),
        ('RESOLVED', 'Resolved'),
    ]

    full_name = models.CharField(max_length=150)
    email = models.EmailField(max_length=254)
    order_id = models.CharField(max_length=50, blank=True, default='')
    subject = models.CharField(max_length=200, blank=True, default='General Enquiry')
    message = models.TextField(max_length=4000)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='NEW')
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'contact_inquiries'
        verbose_name = 'Contact Inquiry'
        verbose_name_plural = 'Contact Inquiries'
        ordering = ['-created_at']

    def __str__(self):
        return f"Inquiry #{self.id} - {self.full_name} ({self.subject})"


class Announcement(models.Model):
    """
    Dynamic customer-facing announcements & maintenance notices managed in Admin Panel.
    Coexists with legacy SiteSetting snippets (both exposed on public announcements API).
    """
    TYPE_CHOICES = [
        ('GENERAL', 'General Announcement'),
        ('IMPORTANT', 'Important Notice'),
        ('MAINTENANCE', 'Maintenance Notice'),
        ('PROMOTIONAL', 'Promotional Announcement'),
        ('SHIPPING', 'Shipping or Delivery Notice'),
        ('CUSTOM', 'Custom Announcement'),
    ]
    LOCATION_CHOICES = [
        ('TOP_BAR', 'Top Notification Bar'),
        ('HOME_SECTION', 'Homepage Announcement Section'),
        ('MAINTENANCE_BANNER', 'Prominent Maintenance Banner'),
        ('ALL_PAGES', 'All Customer Pages'),
    ]

    title = models.CharField(max_length=200)
    content = models.TextField()
    icon = models.CharField(max_length=40, blank=True, default='')
    image = models.ImageField(upload_to='announcements/', null=True, blank=True)
    announcement_type = models.CharField(max_length=24, choices=TYPE_CHOICES, default='GENERAL')
    display_location = models.CharField(max_length=32, choices=LOCATION_CHOICES, default='TOP_BAR')
    is_active = models.BooleanField(default=True, db_index=True)
    start_at = models.DateTimeField(null=True, blank=True)
    end_at = models.DateTimeField(null=True, blank=True)
    scheduled_window_text = models.CharField(
        max_length=200,
        blank=True,
        default='',
        help_text="Optional human-readable maintenance/schedule date & time text."
    )
    priority = models.IntegerField(default=0, help_text="Higher numbers display first.")
    link_url = models.CharField(max_length=500, blank=True, default='')
    link_text = models.CharField(max_length=80, blank=True, default='')
    is_dismissible = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'site_announcements'
        ordering = ['-priority', '-updated_at', '-id']
        indexes = [
            models.Index(fields=['is_active', 'display_location', '-priority'], name='ann_active_loc_idx'),
        ]

    def __str__(self):
        return f"[{self.announcement_type}] {self.title}"


class PromotionalBanner(models.Model):
    """
    Dynamic offer panels & promotional ribbons with optional real-timestamp countdown timer.
    """
    LOCATION_CHOICES = [
        ('TOP_BAR', 'Top Announcement Bar'),
        ('HOME_BANNER', 'Homepage Promotional Banner'),
        ('PRODUCT_RIBBON', 'Product Page Promotional Ribbon'),
        ('COLLECTION_BANNER', 'Collection Page Promotional Banner'),
    ]
    STYLE_CHOICES = [
        ('PRIMARY', 'Terracotta (Brand Primary)'),
        ('CRIMSON', 'Heritage Crimson'),
        ('GOLD', 'Atelier Gold'),
        ('CHARCOAL', 'Warm Charcoal'),
    ]

    title = models.CharField(max_length=150, blank=True, default='')
    promo_text = models.CharField(max_length=300)
    link_url = models.CharField(max_length=500, blank=True, default='')
    link_text = models.CharField(max_length=80, blank=True, default='')
    display_location = models.CharField(max_length=32, choices=LOCATION_CHOICES, default='TOP_BAR')
    bg_style = models.CharField(max_length=20, choices=STYLE_CHOICES, default='PRIMARY')
    is_active = models.BooleanField(default=True, db_index=True)
    priority = models.IntegerField(default=0, help_text="Higher numbers display first.")
    start_at = models.DateTimeField(null=True, blank=True)
    end_at = models.DateTimeField(null=True, blank=True)
    timer_enabled = models.BooleanField(default=False)
    expires_at = models.DateTimeField(
        null=True,
        blank=True,
        help_text="Authoritative expiration timestamp for the countdown timer."
    )
    hide_when_expired = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'site_promotional_banners'
        ordering = ['-priority', '-updated_at', '-id']
        indexes = [
            models.Index(fields=['is_active', 'display_location', '-priority'], name='promo_active_loc_idx'),
        ]

    def __str__(self):
        return f"[{self.display_location}] {self.promo_text[:60]}"
