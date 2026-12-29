"""
Payment Models (PostgreSQL)
---------------------------
Stores persistent payment configuration (COD / Prepaid toggles), payment
transactions, refund requests, and idempotent Razorpay webhook event logs.
Never stores card numbers, CVV, UPI PINs, or API secrets.
"""

from django.db import models


class PaymentMethod(models.TextChoices):
    RAZORPAY = 'RAZORPAY', 'Razorpay (Prepaid)'
    UPI = 'UPI', 'UPI'
    DEBIT_CARD = 'DEBIT_CARD', 'Debit Card'
    CREDIT_CARD = 'CREDIT_CARD', 'Credit Card'
    NET_BANKING = 'NET_BANKING', 'Net Banking'
    COD = 'COD', 'Cash on Delivery'


class PaymentSettings(models.Model):
    """
    Singleton persistent payment method configuration managed by admins.
    Always validated server-side during checkout and Razorpay order creation.
    """
    cod_enabled = models.BooleanField(default=True)
    prepaid_enabled = models.BooleanField(default=True)
    max_failed_attempts_alert = models.PositiveIntegerField(default=3)
    updated_by = models.CharField(max_length=150, blank=True, default='')
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'payments_paymentsettings'
        verbose_name = 'Payment Settings'
        verbose_name_plural = 'Payment Settings'

    def __str__(self):
        return f"PaymentSettings(COD={self.cod_enabled}, Prepaid={self.prepaid_enabled})"

    @classmethod
    def get_settings(cls):
        obj, _ = cls.objects.get_or_create(
            pk=1,
            defaults={'cod_enabled': True, 'prepaid_enabled': True},
        )
        return obj


class RazorpayWebhookEvent(models.Model):
    """
    Stores processed Razorpay webhook event IDs for strict idempotency.
    Prevents duplicate processing when Razorpay retries or delays deliveries.
    """
    STATUS_CHOICES = [
        ('PROCESSING', 'Processing'),
        ('PROCESSED', 'Processed'),
        ('IGNORED', 'Ignored'),
        ('FAILED', 'Failed'),
    ]

    event_id = models.CharField(max_length=120, unique=True, db_index=True)
    event_type = models.CharField(max_length=80, db_index=True)
    razorpay_order_id = models.CharField(max_length=100, blank=True, default='', db_index=True)
    razorpay_payment_id = models.CharField(max_length=100, blank=True, default='', db_index=True)
    gateway_entity_id = models.CharField(max_length=120, blank=True, default='', db_index=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='PROCESSED', db_index=True)
    retry_count = models.PositiveIntegerField(default=0)
    error_message = models.TextField(blank=True, default='')
    payload_snapshot = models.JSONField(default=dict, blank=True)
    received_at = models.DateTimeField(auto_now_add=True, db_index=True)
    processed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'payments_razorpaywebhookevent'
        ordering = ['-received_at']
        indexes = [
            models.Index(fields=['event_type', 'received_at']),
            models.Index(fields=['status', 'received_at']),
            models.Index(fields=['razorpay_payment_id', 'received_at']),
            models.Index(fields=['razorpay_order_id', 'received_at']),
        ]

    def __str__(self):
        return f"{self.event_type} ({self.event_id})"


class PaymentTransaction(models.Model):
    """
    Records payment transactions. Separate from Order to keep payment status
    strictly decoupled from order fulfillment status and support retries/refunds.
    """
    STATUS_CHOICES = [
        ('PENDING', 'Pending'),
        ('CREATED', 'Created'),
        ('AUTHORIZED', 'Authorized'),
        ('CAPTURED', 'Captured'),
        ('SUCCESS', 'Successful'),
        ('FAILED', 'Failed'),
        ('CANCELLED', 'Cancelled'),
        ('COLLECTED', 'Collected'),
        ('REFUNDED', 'Refunded'),
        ('PARTIALLY_REFUNDED', 'Partially Refunded'),
    ]
    VERIFICATION_CHOICES = [
        ('UNVERIFIED', 'Unverified'),
        ('VERIFIED', 'Verified'),
        ('FAILED', 'Verification Failed'),
    ]

    order = models.ForeignKey(
        'orders.Order',
        on_delete=models.CASCADE,
        related_name='payments'
    )
    transaction_id = models.CharField(max_length=100, unique=True)
    payment_method = models.CharField(max_length=20, choices=PaymentMethod.choices)
    payment_gateway = models.CharField(max_length=40, blank=True, default='')
    razorpay_order_id = models.CharField(max_length=100, blank=True, default='', db_index=True)
    razorpay_payment_id = models.CharField(max_length=100, blank=True, default='', db_index=True)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    currency = models.CharField(max_length=10, default='INR')
    status = models.CharField(max_length=24, choices=STATUS_CHOICES, default='PENDING')
    gateway_status = models.CharField(max_length=40, blank=True, default='')
    verification_status = models.CharField(
        max_length=20,
        choices=VERIFICATION_CHOICES,
        default='UNVERIFIED',
    )
    failure_reason = models.TextField(blank=True, default='')
    cod_collected_by = models.CharField(max_length=150, blank=True, default='')
    cod_collected_at = models.DateTimeField(null=True, blank=True)
    paid_at = models.DateTimeField(null=True, blank=True)
    refunded_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    refund_reason = models.TextField(blank=True)
    gateway_response = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'payments_paymenttransaction'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['order', 'status']),
            models.Index(fields=['payment_method', 'status']),
            models.Index(fields=['verification_status', 'status']),
        ]

    def __str__(self):
        return f"Payment #{self.id} - {self.order} ({self.payment_method})"


class RefundRequest(models.Model):
    """
    Records refund requests with status tracking.
    """
    payment = models.ForeignKey(
        PaymentTransaction,
        on_delete=models.CASCADE,
        related_name='refund_requests'
    )
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    reason = models.TextField()
    status = models.CharField(max_length=20, choices=[
        ('PENDING', 'Pending Approval'),
        ('APPROVED', 'Approved'),
        ('REJECTED', 'Rejected'),
        ('PROCESSING', 'Processing'),
        ('COMPLETED', 'Completed'),
        ('FAILED', 'Failed'),
    ], default='PENDING')
    requested_by = models.CharField(max_length=255)
    approved_by = models.CharField(max_length=255, blank=True)
    rejection_reason = models.TextField(blank=True, default='')
    requested_at = models.DateTimeField(auto_now_add=True)
    processed_at = models.DateTimeField(null=True, blank=True)
    refund_transaction_id = models.CharField(max_length=100, blank=True)
    refund_speed = models.CharField(max_length=32, blank=True, default='')

    class Meta:
        db_table = 'payments_refundrequest'
        ordering = ['-requested_at']

    def __str__(self):
        return f"Refund #{self.id} for {self.payment} - {self.get_status_display()}"


class PaymentDispute(models.Model):
    """
    Tracks Razorpay chargeback / payment dispute lifecycle from webhook events.
    Never automatically submits evidence or marks a dispute won without Razorpay confirmation.
    """
    STATUS_CHOICES = [
        ('CREATED', 'Created'),
        ('UNDER_REVIEW', 'Under Review'),
        ('ACTION_REQUIRED', 'Action Required'),
        ('WON', 'Won'),
        ('LOST', 'Lost'),
        ('CLOSED', 'Closed'),
    ]

    dispute_id = models.CharField(max_length=120, unique=True, db_index=True)
    payment = models.ForeignKey(
        PaymentTransaction,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='disputes',
    )
    order = models.ForeignKey(
        'orders.Order',
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='payment_disputes',
    )
    razorpay_payment_id = models.CharField(max_length=100, blank=True, default='', db_index=True)
    razorpay_order_id = models.CharField(max_length=100, blank=True, default='', db_index=True)
    amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    currency = models.CharField(max_length=10, default='INR')
    status = models.CharField(max_length=24, choices=STATUS_CHOICES, default='CREATED', db_index=True)
    reason_code = models.CharField(max_length=120, blank=True, default='')
    latest_event = models.CharField(max_length=80, blank=True, default='')
    action_required = models.BooleanField(default=False, db_index=True)
    respond_by = models.DateTimeField(null=True, blank=True)
    admin_notes = models.TextField(blank=True, default='')
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'payments_dispute'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['status', 'action_required']),
        ]

    def __str__(self):
        return f"Dispute {self.dispute_id} ({self.status})"


class PaymentGatewayEvent(models.Model):
    """
    Stores Razorpay gateway downtime incidents and payment health decline alerts
    derived strictly from received Razorpay webhooks (never fabricated).
    """
    CATEGORY_CHOICES = [
        ('DOWNTIME', 'Gateway Downtime'),
        ('HEALTH_SUCCESS_RATE', 'Success Rate Decline'),
        ('HEALTH_VOLUME', 'Volume Decline'),
    ]
    STATUS_CHOICES = [
        ('ACTIVE', 'Active'),
        ('SCHEDULED', 'Scheduled'),
        ('RESOLVED', 'Resolved'),
        ('CANCELLED', 'Cancelled'),
    ]
    SEVERITY_CHOICES = [
        ('INFO', 'Info'),
        ('WARNING', 'Warning'),
        ('CRITICAL', 'Critical'),
    ]

    incident_id = models.CharField(max_length=120, unique=True, db_index=True)
    category = models.CharField(max_length=30, choices=CATEGORY_CHOICES, db_index=True)
    event_type = models.CharField(max_length=80, db_index=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='ACTIVE', db_index=True)
    severity = models.CharField(max_length=16, choices=SEVERITY_CHOICES, default='WARNING')
    method = models.CharField(max_length=80, blank=True, default='')
    message = models.TextField(blank=True, default='')
    started_at = models.DateTimeField(null=True, blank=True)
    resolved_at = models.DateTimeField(null=True, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'payments_gatewayevent'
        ordering = ['-updated_at']
        indexes = [
            models.Index(fields=['category', 'status']),
        ]

    def __str__(self):
        return f"{self.category} {self.incident_id} ({self.status})"


class PaymentSecurityAlert(models.Model):
    """
    Logs payment fraud/security anomalies for admin investigation.
    Never automatically bans customers or cancels legitimate orders.
    """
    ALERT_TYPE_CHOICES = [
        ('MULTIPLE_FAILED_ATTEMPTS', 'Multiple Failed Attempts'),
        ('DUPLICATE_PAYMENT_ATTEMPT', 'Duplicate Payment Attempt'),
        ('AMOUNT_MISMATCH', 'Amount Mismatch'),
        ('CURRENCY_MISMATCH', 'Currency Mismatch'),
        ('INVALID_WEBHOOK_SIGNATURE', 'Invalid Webhook Signature'),
        ('UNMATCHED_ORDER_ID', 'Unmatched Razorpay Order ID'),
        ('DUPLICATE_PAYMENT_ID', 'Duplicate Payment ID'),
        ('UNEXPECTED_STATUS_TRANSITION', 'Unexpected Status Transition'),
    ]
    SEVERITY_CHOICES = [
        ('LOW', 'Low'),
        ('MEDIUM', 'Medium'),
        ('HIGH', 'High'),
        ('CRITICAL', 'Critical'),
    ]
    STATUS_CHOICES = [
        ('OPEN', 'Open'),
        ('INVESTIGATING', 'Investigating'),
        ('RESOLVED', 'Resolved'),
    ]

    alert_type = models.CharField(max_length=40, choices=ALERT_TYPE_CHOICES, db_index=True)
    severity = models.CharField(max_length=16, choices=SEVERITY_CHOICES, default='HIGH', db_index=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='OPEN', db_index=True)
    order = models.ForeignKey(
        'orders.Order',
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='security_alerts',
    )
    payment = models.ForeignKey(
        PaymentTransaction,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='security_alerts',
    )
    customer = models.ForeignKey(
        'accounts.User',
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='payment_security_alerts',
    )
    razorpay_order_id = models.CharField(max_length=100, blank=True, default='', db_index=True)
    razorpay_payment_id = models.CharField(max_length=100, blank=True, default='', db_index=True)
    event_id = models.CharField(max_length=120, blank=True, default='', db_index=True)
    summary = models.CharField(max_length=255)
    details = models.JSONField(default=dict, blank=True)
    admin_notes = models.TextField(blank=True, default='')
    resolved_by = models.CharField(max_length=150, blank=True, default='')
    resolved_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'payments_securityalert'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['status', 'severity']),
            models.Index(fields=['alert_type', 'created_at']),
        ]

    def __str__(self):
        return f"[{self.severity}] {self.alert_type} ({self.status})"
