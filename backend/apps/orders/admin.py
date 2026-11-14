"""
Django Admin Configuration for Orders & Line Items
--------------------------------------------------
Provides an administrative interface with inline line-item tables[cite: 1]
for inspecting PostgreSQL order data during development and debugging.
"""

from django.contrib import admin
from .models import Order, OrderItem


class OrderItemInline(admin.TabularInline):
    """
    Displays items ordered directly within the parent Order details page[cite: 1].
    """
    model = OrderItem
    extra = 0
    readonly_fields = ('poster', 'size', 'frame_type', 'price', 'quantity')
    can_delete = False


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    """
    Admin control table for PostgreSQL order management[cite: 1].
    """
    list_display = (
        'id',
        'full_name',
        'phone',
        'total_amount',
        'status',
        'courier_name',
        'tracking_number',
        'created_at',
    )
    list_filter = ('status', 'created_at')
    search_fields = ('id', 'full_name', 'phone', 'tracking_number', 'city', 'pincode')
    list_editable = ('status', 'courier_name', 'tracking_number')
    inlines = [OrderItemInline]

    fieldsets = (
        ('Customer & Shipping Details', {
            'fields': ('user', 'full_name', 'phone', 'address', 'city', 'pincode')
        }),
        ('Payment & Status', {
            'fields': ('total_amount', 'status')
        }),
        ('Fulfillment & Delivery Tracking', {
            'fields': ('courier_name', 'tracking_number', 'delivery_notes')
        }),
        ('Timestamps', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',),
        }),
    )

    readonly_fields = ('created_at', 'updated_at')


@admin.register(OrderItem)
class OrderItemAdmin(admin.ModelAdmin):
    list_display = ('id', 'order', 'poster', 'size', 'frame_type', 'price', 'quantity')
    list_filter = ('size', 'frame_type')
    search_fields = ('order__id', 'poster__title')