"""
Order and OrderItem Database Models (PostgreSQL)
-----------------------------------------------
Stores customer orders, fulfillment lifecycle statuses, delivery tracking,
and individual line items linked to the poster catalog[cite: 1].
"""

from decimal import Decimal
import hashlib
from django.core.exceptions import ValidationError
from django.db import IntegrityError, models, transaction
from django.conf import settings
from django.utils import timezone
from apps.products.models import Poster

EXACT_PURCHASE_CONSENT_TEXT = (
    "I have reviewed the current server-calculated prices, discount and shipping charge.\n"
    "Please review our Terms & Conditions before confirming your purchase."
)


class OrderSequence(models.Model):
    """
    Concurrency-safe yearly sequence table for public Order IDs (e.g. PP-2026-000001).
    Uses row-level locking (select_for_update) inside checkout transactions.
    """
    year = models.PositiveIntegerField(primary_key=True)
    last_value = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = 'orders_ordersequence'
        verbose_name = 'Order Sequence'
        verbose_name_plural = 'Order Sequences'

    def __str__(self):
        return f"PP-{self.year}-{self.last_value:06d}"


def allocate_next_order_number(year=None):
    """Allocates a strictly unique, human-readable Order ID safely under concurrency."""
    target_year = int(year or timezone.now().year)
    with transaction.atomic():
        seq, created = OrderSequence.objects.select_for_update().get_or_create(
            year=target_year,
            defaults={'last_value': 0},
        )
        if created:
            # Ensure sequence starts above any pre-existing orders for this year
            prefix = f"PP-{target_year}-"
            existing = (
                Order.objects.filter(order_number__startswith=prefix)
                .values_list('order_number', flat=True)
            )
            max_existing = 0
            for code in existing:
                tail = str(code)[len(prefix):]
                if tail.isdigit():
                    max_existing = max(max_existing, int(tail))
            if max_existing > seq.last_value:
                seq.last_value = max_existing
        seq.last_value += 1
        seq.save(update_fields=['last_value'])
        return f"PP-{target_year}-{seq.last_value:06d}"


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
        ('AUTHORIZED', 'Authorized'),
        ('CAPTURED', 'Captured'),
        ('PAID', 'Paid'),
        ('COLLECTED', 'Collected'),
        ('FAILED', 'Failed'),
        ('CANCELLED', 'Cancelled'),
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

    # Public human-readable Order ID (immutable once assigned, e.g. PP-2026-000001)
    order_number = models.CharField(
        max_length=32,
        unique=True,
        null=True,
        blank=True,
        db_index=True,
        help_text="Unique human-readable public order identifier (e.g. PP-2026-000001)."
    )
    invoice_number = models.CharField(
        max_length=40,
        unique=True,
        null=True,
        blank=True,
        db_index=True,
        help_text="Immutable invoice number allocated on first generation."
    )
    invoice_generated_at = models.DateTimeField(
        null=True,
        blank=True,
        help_text="Timestamp when the invoice number was first generated."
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
    alternate_phone = models.CharField(max_length=20, blank=True, default='')
    house_flat = models.CharField(max_length=200, blank=True, default='')
    landmark = models.CharField(max_length=200, blank=True, default='')
    district = models.CharField(max_length=100, blank=True, default='')
    state = models.CharField(max_length=100, blank=True, default='')
    country = models.CharField(max_length=60, default='India')
    address_type = models.CharField(max_length=20, blank=True, default='')
    source_address_id = models.PositiveIntegerField(
        null=True,
        blank=True,
        help_text="Informational ID of saved address selected at checkout (not a live FK)."
    )

    # Financial and lifecycle status tracking[cite: 1]
    total_amount = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        help_text="Total order amount in INR[cite: 1]."
    )
    tax_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0, help_text="Tax / VAT component.")
    shipping_charge = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    shipping_rule = models.CharField(max_length=40, blank=True, default='', help_text="Immutable shipping rule snapshot applied at order creation (e.g. FLAT_RATE, FREE_SHIPPING_THRESHOLD).")
    discount_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    total_mrp = models.DecimalField(max_digits=10, decimal_places=2, default=0, help_text="Snapshot total MRP across all line items.")
    product_discount_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0, help_text="Snapshot product-level savings (Total MRP - Selling Subtotal).")
    total_savings = models.DecimalField(max_digits=10, decimal_places=2, default=0, help_text="Snapshot total savings (Product Discount + Coupon Discount).")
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
# Razorpay Payment Fields
    razorpay_order_id = models.CharField(
        max_length=100,
        blank=True,
        null=True,
        unique=True,
        help_text="Razorpay order_id returned by Orders API",
    )
    razorpay_payment_id = models.CharField(
        max_length=100,
        blank=True,
        null=True,
        help_text="Razorpay payment_id after successful payment",
    )
    razorpay_signature = models.CharField(
        max_length=255,
        blank=True,
        null=True,
        help_text="HMAC-SHA256 signature returned by Checkout",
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
            models.Index(fields=['user', 'created_at'], name='order_user_created_idx'),
            models.Index(fields=['payment_status', 'created_at'], name='order_paystatus_crt_idx'),
            models.Index(fields=['razorpay_order_id'], name='order_rzp_order_id_idx'),
        ]

    def save(self, *args, **kwargs):
        if not self._state.adding and self.pk:
            # Keep order_number and invoice_number strictly immutable once set
            prev = (
                Order.objects.filter(pk=self.pk)
                .values('order_number', 'invoice_number')
                .first()
            )
            if prev:
                if prev['order_number'] and self.order_number != prev['order_number']:
                    self.order_number = prev['order_number']
                if prev['invoice_number'] and self.invoice_number != prev['invoice_number']:
                    self.invoice_number = prev['invoice_number']
        if not self.order_number:
            self.order_number = allocate_next_order_number()
        super().save(*args, **kwargs)

    def ensure_invoice_metadata(self):
        """Allocates and persists an immutable invoice_number & timestamp once."""
        if self.invoice_number and self.invoice_generated_at:
            return self.invoice_number, self.invoice_generated_at
        with transaction.atomic():
            locked = Order.objects.select_for_update().get(pk=self.pk)
            if not locked.invoice_number:
                ref = locked.order_number or allocate_next_order_number()
                candidate = f"INV-{ref}"
                if Order.objects.filter(invoice_number=candidate).exclude(pk=locked.pk).exists():
                    candidate = f"INV-{ref}-{locked.pk}"
                locked.invoice_number = candidate
                locked.invoice_generated_at = timezone.now()
                locked.save(update_fields=['invoice_number', 'invoice_generated_at', 'updated_at'])
            self.invoice_number = locked.invoice_number
            self.invoice_generated_at = locked.invoice_generated_at
            return self.invoice_number, self.invoice_generated_at

    def __str__(self):
        return f"Order {self.order_number or f'#{self.id}'} - {self.full_name} ({self.status})"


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
    PRODUCT_TYPE_POSTER = 'POSTER'
    PRODUCT_TYPE_MERCHANDISE = 'MERCHANDISE'
    PRODUCT_TYPE_COLLECTION = 'COLLECTION'
    PRODUCT_TYPE_CHOICES = [
        (PRODUCT_TYPE_POSTER, 'Poster'),
        (PRODUCT_TYPE_MERCHANDISE, 'Merchandise'),
        (PRODUCT_TYPE_COLLECTION, 'Collection Bundle'),
    ]
    product_type = models.CharField(
        max_length=20,
        choices=PRODUCT_TYPE_CHOICES,
        default=PRODUCT_TYPE_POSTER,
        db_index=True,
        help_text="Distinguishes poster, merchandise, and collection bundle line items."
    )
    poster = models.ForeignKey(
        Poster,
        on_delete=models.PROTECT,
        related_name='order_items',
        null=True,
        blank=True,
        help_text="Catalog poster item purchased (nullable for merchandise line items)."
    )
    merchandise_product = models.ForeignKey(
        'merchandise.MerchandiseProduct',
        on_delete=models.PROTECT,
        related_name='order_items',
        null=True,
        blank=True,
        help_text="Merchandise product purchased when product_type=MERCHANDISE."
    )
    merchandise_variant = models.ForeignKey(
        'merchandise.MerchandiseProductVariant',
        on_delete=models.SET_NULL,
        related_name='order_items',
        null=True,
        blank=True,
        help_text="Selected merchandise variation when applicable."
    )
    merchandise_variant_snapshot = models.JSONField(
        default=dict,
        blank=True,
        help_text="Immutable snapshot of selected merchandise variation attributes (e.g. Size, Colour)."
    )
    merchandise_sku = models.CharField(
        max_length=120,
        blank=True,
        default='',
        help_text="Immutable SKU snapshot for merchandise items."
    )

    # Customization choices[cite: 1]
    size = models.CharField(
        max_length=20,
        default='A4',
        help_text="Print size (e.g., A5, A4, A3)."
    )
    dimensions = models.CharField(
        max_length=100,
        blank=True,
        default='',
        help_text="Poster dimensions snapshot at checkout."
    )
    is_framed = models.BooleanField(
        default=False,
        help_text="True if purchased with a frame."
    )
    frame_type = models.CharField(
        max_length=60,
        default='None',
        help_text="Framing selection (e.g., None, Standard Frame)."
    )
    frame_price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal('0.00'),
        help_text="Frame price component snapshot at checkout."
    )
    custom_option_name = models.CharField(
        max_length=100,
        blank=True,
        default='',
        help_text="Custom pricing option name snapshot if selected."
    )
    pricing_source = models.CharField(
        max_length=64,
        blank=True,
        default='',
        help_text="Resolved pricing source (COLLECTION, CUSTOM_OPTION, PRODUCT_OVERRIDE, GLOBAL_PROFILE)."
    )
    pricing_profile_id = models.PositiveIntegerField(null=True, blank=True)
    pricing_profile_name = models.CharField(max_length=120, blank=True, default='')
    collection_id = models.PositiveIntegerField(null=True, blank=True)
    collection_name = models.CharField(max_length=120, blank=True, default='')
    materials_snapshot = models.CharField(
        max_length=500,
        blank=True,
        default='',
        help_text="Comma-separated material names snapshot at checkout."
    )
    selected_image_url = models.CharField(
        max_length=500,
        blank=True,
        default='',
        help_text="Snapshot URL of the image corresponding to the customer's framed/unframed selection."
    )
    collection_description_snapshot = models.TextField(
        blank=True,
        default='',
        help_text="Snapshot of collection-specific product description if purchased within a collection."
    )
    # Independent collection bundle snapshot (single logical cart/order item)
    is_bundle = models.BooleanField(
        default=False,
        help_text="True when this line item represents an independent purchasable collection bundle."
    )
    bundle_collection_id = models.PositiveIntegerField(
        null=True,
        blank=True,
        help_text="Collection ID when purchased as an independent bundle."
    )
    bundle_item_count = models.PositiveIntegerField(
        default=0,
        help_text="Count of included posters inside this bundle snapshot."
    )
    bundle_products_snapshot = models.JSONField(
        default=list,
        blank=True,
        help_text="Immutable snapshot of posters included in this bundle [{poster_id, title, bengali_title, image_url}]."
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
    mrp_unit_price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
        help_text="Configured unit MRP in INR at checkout (never artificially inflated)."
    )
    mrp_subtotal = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
        help_text="Total MRP for this line item (mrp_unit_price * quantity) at checkout."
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
        if self.product_type == self.PRODUCT_TYPE_MERCHANDISE:
            title = self.poster_title or (self.merchandise_product.title if self.merchandise_product_id else 'Merchandise')
            return f"{self.quantity}x {title} [MERCH, Order #{self.order_id}]"
        title = self.poster_title or (self.poster.title if self.poster_id else 'Poster')
        return f"{self.quantity}x {title} ({self.size}) [Order #{self.order_id}]"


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
    purchase_consent_accepted = models.BooleanField(
        default=True,
        help_text="Explicit purchase confirmation checkbox accepted at checkout.",
    )
    consent_text = models.TextField(
        blank=True,
        default='',
        help_text="Immutable exact snapshot of the purchase consent wording accepted by the customer.",
    )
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


class OrderShippingAddressSnapshot(models.Model):
    """
    Independent shipping address snapshot captured when an order is placed.
    Never linked via FK to CustomerAddress so editing or deleting saved addresses
    never alters historical orders. Only authorized admins can update via audit-logged endpoint.
    """
    order = models.OneToOneField(
        Order,
        on_delete=models.CASCADE,
        related_name='shipping_snapshot',
    )
    source_address_id = models.PositiveIntegerField(null=True, blank=True)
    full_name = models.CharField(max_length=200)
    phone = models.CharField(max_length=20)
    alternate_phone = models.CharField(max_length=20, blank=True, default='')
    house_flat = models.CharField(max_length=200, blank=True, default='')
    street_area = models.TextField()
    landmark = models.CharField(max_length=200, blank=True, default='')
    city = models.CharField(max_length=100)
    district = models.CharField(max_length=100, blank=True, default='')
    state = models.CharField(max_length=100, blank=True, default='')
    pincode = models.CharField(max_length=10)
    country = models.CharField(max_length=60, default='India')
    address_type = models.CharField(max_length=20, blank=True, default='')
    formatted_address = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'orders_ordershippingaddresssnapshot'
        verbose_name = 'Order Shipping Address Snapshot'
        verbose_name_plural = 'Order Shipping Address Snapshots'

    def to_dict(self):
        return {
            'full_name': self.full_name,
            'phone': self.phone,
            'alternate_phone': self.alternate_phone,
            'house_flat': self.house_flat,
            'street_area': self.street_area,
            'landmark': self.landmark,
            'city': self.city,
            'district': self.district,
            'state': self.state,
            'pincode': self.pincode,
            'country': self.country,
            'address_type': self.address_type,
            'formatted_address': self.formatted_address,
        }

    def save(self, *args, **kwargs):
        allow_admin_update = kwargs.pop('allow_admin_update', False)
        if not self._state.adding and not allow_admin_update:
            raise ValidationError(
                'Order shipping address snapshots are immutable for customers and may only be updated by authorized administrators.'
            )
        super().save(*args, **kwargs)

    def __str__(self):
        return f"Order #{self.order_id} Shipping Snapshot ({self.city} {self.pincode})"


class OrderAddressChangeHistory(models.Model):
    """
    Immutable audit trail recording every admin modification to an order's shipping address.
    """
    order = models.ForeignKey(
        Order,
        on_delete=models.CASCADE,
        related_name='address_change_history',
    )
    changed_by = models.CharField(max_length=255)
    reason = models.CharField(max_length=500, blank=True, default='')
    previous_address = models.JSONField(default=dict)
    new_address = models.JSONField(default=dict)
    changed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'orders_orderaddresschangehistory'
        ordering = ['-changed_at', '-id']
        indexes = [
            models.Index(fields=['order', 'changed_at'], name='order_addr_hist_idx'),
        ]

    def __str__(self):
        return f"Order #{self.order_id} address changed by {self.changed_by} at {self.changed_at}"
