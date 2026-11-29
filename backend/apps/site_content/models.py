"""
Website Content Models
---------------------
Stores editable content for the public website including:
- Homepage banner text
- Contact information
- About page content
- Payment/return policies
"""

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
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'site_content'
        verbose_name = 'Site Content'
        verbose_name_plural = 'Site Content'

    def __str__(self):
        return self.key

    @property
    def is_active(self):
        """All site content is considered active once saved."""
        return True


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