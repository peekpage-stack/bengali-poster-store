"""
Django Admin Configuration for Products
---------------------------------------
Registers the Poster model within the standard /django-admin/ panel[cite: 1]
for quick database debugging and manual inspection.
"""

from django.contrib import admin
from .models import Poster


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