"""
Django Admin Configuration for Products
---------------------------------------
Registers the Poster model within the standard /django-admin/ panel[cite: 1]
for quick database debugging and manual inspection.
"""

from django.contrib import admin
from .models import GlobalPosterPricingTier, Poster, PosterSizePricing, PosterPricingTier


@admin.register(GlobalPosterPricingTier)
class GlobalPosterPricingTierAdmin(admin.ModelAdmin):
    list_display = ('id', 'size', 'min_quantity', 'max_quantity', 'price_per_poster', 'is_active', 'updated_at')
    list_filter = ('size', 'is_active')
    list_editable = ('price_per_poster', 'is_active')
    ordering = ('size', 'min_quantity')
    readonly_fields = ('created_at', 'updated_at')


class PosterPricingTierInline(admin.TabularInline):
    model = PosterPricingTier
    extra = 1
    fields = ('min_quantity', 'max_quantity', 'tier_price', 'is_active')


@admin.register(PosterSizePricing)
class PosterSizePricingAdmin(admin.ModelAdmin):
    list_display = ('id', 'poster', 'size', 'base_price', 'is_enabled', 'bulk_discount_enabled', 'updated_at')
    list_filter = ('size', 'is_enabled', 'bulk_discount_enabled')
    search_fields = ('poster__title', 'poster__sku')
    inlines = [PosterPricingTierInline]
    readonly_fields = ('created_at', 'updated_at')


@admin.register(Poster)
class PosterAdmin(admin.ModelAdmin):
    # Columns displayed in the poster table
    list_display = (
        'id',
        'title',
        'bengali_title',
        'category',
        'base_price',
        'stock',
        'is_active',
        'created_at',
    )

    # Filter sidebar options
    list_filter = ('category', 'is_active', 'created_at')

    # Fields searched via the search bar
    search_fields = ('title', 'bengali_title', 'description', 'category')

    # Allows quick price and stock updates directly in the list view
    list_editable = ('base_price', 'stock', 'is_active')

    # Group fields into logical sections on the edit form
    fieldsets = (
        ('Title & Category', {
            'fields': ('title', 'bengali_title', 'category', 'description')
        }),
        ('Artwork & Media', {
            'fields': ('image',)
        }),
        ('Pricing & Stock Inventory', {
            'fields': ('base_price', 'stock', 'is_active')
        }),
        ('Timestamps', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',),
        }),
    )

    readonly_fields = ('created_at', 'updated_at')