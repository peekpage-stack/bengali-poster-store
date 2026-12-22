"""
Order and OrderItem Database Models (PostgreSQL)
-----------------------------------------------
Stores customer orders, fulfillment lifecycle statuses, delivery tracking,
and individual line items linked to the poster catalog[cite: 1].
"""

from decimal import Decimal
import hashlib
from django.core.exceptions import ValidationError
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
        ('CONFIRMED', 'Confirmed'),
        ('PROCESSING', 'Processing & Printing'),
        ('PACKED', 'Packed'),
        ('SHIPPED', 'Dispatched / In Transit'),
        ('OUT_FOR_DELIVERY', 'Out for Delivery'),
        ('DELIVERED', 'Delivered'),
        ('CANCELLED', 'Cancelled'),
        ('FAILED_DELIVERY', 'Failed Delivery'),
        ('RETURNED', 'Returned'),
        ('REFUNDED', 'Refunded'),
    ]

    PAYMENT_STATUS_CHOICES = [
        ('PENDING', 'Payment Pending'),
        ('PAID', 'Paid'),
        ('FAILED', 'Failed'),
        ('REFUNDED', 'Refunded'),
        ('PARTIALLY_REFUNDED', 'Partially Refunded'),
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
    tax_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0, help_text="Tax / VAT component.")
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
    payment_status = models.CharField(
        max_length=30,
        choices=PAYMENT_STATUS_CHOICES,
        default='PENDING',
        help_text="Separate payment lifecycle status."
    )
    payment_method = models.CharField(
        max_length=30,
        default='COD',
        blank=True,
        help_text="Payment method (e.g. COD, bKash, Card, Net Banking)."
    )
    billing_address = models.TextField(
        blank=True,
        default='',
        help_text="Billing address if distinct from shipping address."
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
    tracking_url = models.URLField(
        max_length=500,
        blank=True,
        default='',
        help_text="Deep-link URL to the courier tracking page (optional)."
    )
    dispatch_date = models.DateField(
        null=True,
        blank=True,
        help_text="Manual dispatch date when shipment was handed to courier."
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

    # Soft deletion with 15-minute cancellation window
    is_deleted = models.BooleanField(
        default=False,
        db_index=True,
        help_text="True once the 15-minute scheduled deletion window expires and deletion is finalized."
    )
    deleted_at = models.DateTimeField(
        null=True,
        blank=True,
        help_text="Timestamp when order deletion was finalized."
    )
    deletion_requested_at = models.DateTimeField(
        null=True,
        blank=True,
        help_text="Timestamp when admin requested order deletion."
    )
    deletion_scheduled_for = models.DateTimeField(
        null=True,
        blank=True,
        db_index=True,
        help_text="Scheduled deletion timestamp (15 minutes after deletion_requested_at)."
    )
    deletion_requested_by = models.CharField(
        max_length=255,
        blank=True,
        default='',
        help_text="Admin identity who requested order deletion."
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
            models.Index(fields=['is_deleted', 'deletion_scheduled_for'], name='order_del_sched_idx'),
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
        help_text="Applied per-poster price in INR at the time of purchase[cite: 1]."
    )
    quantity = models.PositiveIntegerField(
        default=1,
        help_text="Quantity ordered[cite: 1]."
    )
    poster_title = models.CharField(max_length=255, blank=True)

    # Historical dynamic pricing snapshot (never recalculated after order creation)
    pricing_mode = models.CharField(
        max_length=16,
        blank=True,
        default='STANDARD',
        help_text="Pricing mode at checkout (STANDARD global or SPECIAL admin-controlled)."
    )
    regular_unit_price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
        help_text="Regular single-poster price in INR for the selected size at checkout."
    )
    applied_tier_label = models.CharField(
        max_length=100,
        blank=True,
        default='',
        help_text="Human-readable label of the applied quantity tier (e.g., '4–6 posters')."
    )
    applied_tier_min_qty = models.PositiveIntegerField(
        null=True,
        blank=True,
        help_text="Minimum quantity of the applied pricing tier at checkout."
    )
    applied_tier_max_qty = models.PositiveIntegerField(
        null=True,
        blank=True,
        help_text="Maximum quantity of the applied pricing tier at checkout (blank for N+)."
    )
    discount_amount = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal('0.00'),
        help_text="Total bulk pricing savings on this line item at checkout."
    )
    total_price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
        help_text="Snapshot total product price (applied unit price × quantity) at checkout."
    )

    class Meta:
        db_table = 'orders_orderitem'
        verbose_name = 'Order Line Item'
        verbose_name_plural = 'Order Line Items'

    def __str__(self):
        return f"{self.quantity}x {self.poster.title} ({self.size}) [Order #{self.order_id}]"


class ReturnRequest(models.Model):
    """
    Manages customer return requests and return lifecycle states.
    """
    STATUS_CHOICES = [
        ('PENDING', 'Pending Review'),
        ('APPROVED', 'Approved'),
        ('REJECTED', 'Rejected'),
        ('ITEMS_RECEIVED', 'Items Received'),
        ('COMPLETED', 'Completed & Refunded'),
    ]

    order = models.ForeignKey(
        Order,
        on_delete=models.CASCADE,
        related_name='return_requests',
        help_text="Parent order for this return."
    )
    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='return_requests',
        help_text="Customer requesting return."
    )
    reason = models.TextField(
        help_text="Customer's stated reason for requesting a return."
    )
    status = models.CharField(
        max_length=30,
        choices=STATUS_CHOICES,
        default='PENDING',
        help_text="Current review/processing state of the return request."
    )
    admin_notes = models.TextField(
        blank=True,
        default='',
        help_text="Internal notes added by administrators reviewing this return."
    )
    refund_amount = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=0,
        help_text="Amount to be refunded upon return completion."
    )
    reviewed_by = models.CharField(
        max_length=255,
        blank=True,
        default='',
        help_text="Username of administrator who reviewed or processed this return."
    )
    reviewed_at = models.DateTimeField(
        null=True,
        blank=True,
        help_text="Timestamp when the return was approved/rejected/completed."
    )
    requested_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'orders_returnrequest'
        ordering = ['-requested_at']
        indexes = [
            models.Index(fields=['order', 'status']),
            models.Index(fields=['customer', 'status']),
        ]

    def __str__(self):
        return f"Return #{self.id} for Order #{self.order_id} ({self.status})"


def get_current_terms_policy_snapshot():
    """
    Computes the authoritative server-side version identifier and SHA-256 hash
    for the currently published Terms & Conditions block.
    Never trusts client-submitted version identifiers or timestamps.
    """
    from apps.site_content.models import SiteContent

    block = SiteContent.objects.filter(key='terms_and_conditions', is_published=True).first()
    if block:
        effective_date = block.effective_date
        raw_text = f"{block.key}|{effective_date or ''}|{block.title_en}|{block.content_en}"
        rev_hash = hashlib.sha256(raw_text.encode('utf-8')).hexdigest()
        date_part = effective_date.isoformat() if effective_date else 'v1'
        policy_version = f"TC-{date_part}-{rev_hash[:8]}"
        return {
            'policy_version': policy_version,
            'policy_effective_date': effective_date,
            'policy_revision_hash': rev_hash,
        }

    fallback_hash = hashlib.sha256(b'terms_and_conditions|2026-12-22').hexdigest()
    return {
        'policy_version': f"TC-2026-12-22-{fallback_hash[:8]}",
        'policy_effective_date': None,
        'policy_revision_hash': fallback_hash,
    }


class OrderTermsAcceptance(models.Model):
    """
    Immutable, versioned record proving explicit customer acceptance of
    PeekPage Terms & Conditions at the moment an order was placed.
    """
    order = models.OneToOneField(
        Order,
        on_delete=models.CASCADE,
        related_name='terms_acceptance',
        help_text="Order associated with this Terms & Conditions acceptance.",
    )
    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='terms_acceptances',
        help_text="Authenticated customer who accepted the Terms & Conditions.",
    )
    accepted = models.BooleanField(default=True)
    policy_version = models.CharField(
        max_length=64,
        help_text="Server-generated identifier for the Terms & Conditions revision accepted.",
    )
    policy_effective_date = models.DateField(
        null=True,
        blank=True,
        help_text="Effective date of the Terms & Conditions at the time of acceptance.",
    )
    policy_revision_hash = models.CharField(
        max_length=64,
        blank=True,
        default='',
        help_text="SHA-256 fingerprint of the published Terms & Conditions content at acceptance.",
    )
    accepted_at = models.DateTimeField(
        auto_now_add=True,
        help_text="Server-generated timestamp of acceptance.",
    )
    ip_address = models.GenericIPAddressField(null=True, blank=True)

    class Meta:
        db_table = 'orders_ordertermsacceptance'
        verbose_name = 'Order Terms Acceptance'
        verbose_name_plural = 'Order Terms Acceptances'
        ordering = ['-accepted_at']

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValidationError('Order Terms & Conditions acceptance records are immutable and cannot be modified.')
        super().save(*args, **kwargs)

    def __str__(self):
        return f"Order #{self.order_id} Terms Accepted ({self.policy_version})"
