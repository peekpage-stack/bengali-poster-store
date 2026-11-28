"""
Order and OrderItem Database Models (PostgreSQL)
-----------------------------------------------
Stores customer orders, fulfillment lifecycle statuses, delivery tracking,
and individual line items linked to the poster catalog[cite: 1].
"""

from django.db import models
from django.conf import settings
from apps.products.models import Poster


class Order(models.Model):
    """
    Main order record stored in PostgreSQL (`orders_order`)[cite: 1].
    Created upon successful customer checkout and subsequently updated
    by administrators to manage shipping and delivery tracking[cite: 1].
    """

    STATUS_CHOICES = [
        ('PENDING', 'Order Placed'),
        ('PROCESSING', 'Processing & Printing'),
        ('SHIPPED', 'Dispatched / In Transit'),
        ('OUT_FOR_DELIVERY', 'Out for Delivery'),
        ('DELIVERED', 'Delivered'),
        ('CANCELLED', 'Cancelled'),
    ]

    # Reference to the registered customer account[cite: 1]
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='orders',
        help_text="Customer account associated with this purchase[cite: 1]."
    )

    # Shipping and delivery contact information[cite: 1]
    full_name = models.CharField(
        max_length=200,
        help_text="Recipient's full name[cite: 1]."
    )
    phone = models.CharField(
        max_length=20,
        help_text="Delivery contact phone number[cite: 1]."
    )
    address = models.TextField(
        help_text="Complete street address, apartment, or landmark[cite: 1]."
    )
    city = models.CharField(
        max_length=100,
        help_text="Destination city or district[cite: 1]."
    )
    pincode = models.CharField(
        max_length=10,
        help_text="Postal PIN code[cite: 1]."
    )

    # Financial and lifecycle status tracking[cite: 1]
    total_amount = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        help_text="Total order amount in INR[cite: 1]."
    )
    shipping_charge = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    discount_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    coupon_code = models.CharField(max_length=32, blank=True)
    idempotency_key = models.CharField(max_length=128, null=True, blank=True)
    checkout_fingerprint = models.CharField(max_length=64, blank=True)
    status = models.CharField(
        max_length=30,
        choices=STATUS_CHOICES,
        default='PROCESSING',
        help_text="Current fulfillment lifecycle state[cite: 1]."
    )

    # Courier and tracking attributes managed via Admin Panel[cite: 1]
    courier_name = models.CharField(
        max_length=100,
        blank=True,
        null=True,
        help_text="Logistics provider (e.g., Blue Dart, Delhivery, India Post)[cite: 1]."
    )
    tracking_number = models.CharField(
        max_length=100,
        blank=True,
        null=True,
        help_text="Consignment / AWB tracking identifier[cite: 1]."
    )
    internal_notes = models.TextField(
        blank=True,
        default='',
        help_text="Private administrator fulfilment notes."
    )
    delivery_notes = models.TextField(
        blank=True,
        default='',
        help_text="Customer-visible delivery information."
    )
    cancellation_reason = models.CharField(max_length=1000, blank=True, default='')
    cancelled_at = models.DateTimeField(null=True, blank=True)
    inventory_deducted = models.BooleanField(
        default=False,
        help_text="True only when checkout recorded an inventory deduction for this order."
    )
    inventory_restored = models.BooleanField(
        default=False,
        help_text="Prevents restoring inventory more than once for an order."
    )

    # Timestamps[cite: 1]
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'orders_order'
        verbose_name = 'Customer Order'
        verbose_name_plural = 'Customer Orders'
        ordering = ['-created_at']
        constraints = [
            models.UniqueConstraint(
                fields=['user', 'idempotency_key'],
                name='unique_order_idempotency_key_per_user',
            ),
        ]
        indexes = [
            models.Index(fields=['created_at', 'status'], name='order_created_status_idx'),
        ]

    def __str__(self):
        return f"Order #{self.id} - {self.full_name} ({self.status})"


class OrderStatusHistory(models.Model):
    ACTOR_TYPES = [
        ('CUSTOMER', 'Customer'),
        ('ADMIN', 'Administrator'),
        ('SYSTEM', 'System'),
    ]

    order = models.ForeignKey(
        Order,
        on_delete=models.CASCADE,
        related_name='status_history',
    )
    previous_status = models.CharField(max_length=30, blank=True, default='')
    new_status = models.CharField(max_length=30, choices=Order.STATUS_CHOICES)
    changed_at = models.DateTimeField(auto_now_add=True)
    actor_type = models.CharField(max_length=16, choices=ACTOR_TYPES)
    changed_by = models.CharField(
        max_length=255,
        blank=True,
        default='',
        help_text="Stable actor label; administrator identity is not a PostgreSQL foreign key."
    )
    customer_visible_note = models.CharField(max_length=1000, blank=True, default='')

    class Meta:
        db_table = 'orders_orderstatushistory'
        ordering = ['changed_at', 'pk']
        indexes = [
            models.Index(fields=['order', 'changed_at']),
        ]

    def __str__(self):
        return f"Order #{self.order_id}: {self.previous_status or '—'} → {self.new_status}"


class OrderItem(models.Model):
    """
    Line items within an order stored in PostgreSQL (`orders_orderitem`)[cite: 1].
    Preserves historical product reference, dimension, frame style, and unit price[cite: 1].
    """

    order = models.ForeignKey(
        Order,
        on_delete=models.CASCADE,
        related_name='items',
        help_text="Parent order reference[cite: 1]."
    )
    poster = models.ForeignKey(
        Poster,
        on_delete=models.PROTECT,
        related_name='order_items',
        help_text="Catalog poster item purchased (protected from cascading deletion)[cite: 1]."
    )

    # Customization choices[cite: 1]
    size = models.CharField(
        max_length=10,
        default='A4',
        help_text="Print size (e.g., A4, A3, A2)[cite: 1]."
    )
    frame_type = models.CharField(
        max_length=50,
        default='None',
        help_text="Framing selection (e.g., None, Black Wood, Teak, Acrylic Glass)[cite: 1]."
    )

    # Unit price captured at the moment of checkout[cite: 1]
    price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        help_text="Unit price per item in INR at the time of purchase[cite: 1]."
    )
    quantity = models.PositiveIntegerField(
        default=1,
        help_text="Quantity ordered[cite: 1]."
    )
    poster_title = models.CharField(max_length=255, blank=True)

    class Meta:
        db_table = 'orders_orderitem'
        verbose_name = 'Order Line Item'
        verbose_name_plural = 'Order Line Items'

    def __str__(self):
        return f"{self.quantity}x {self.poster.title} ({self.size}) [Order #{self.order_id}]"