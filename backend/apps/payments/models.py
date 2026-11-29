"""
Payment Transaction Models (PostgreSQL)
---------------------------------------
Records payment transactions and refund requests.
"""

from django.db import models


class PaymentMethod(models.TextChoices):
    UPI = 'UPI', 'UPI'
    DEBIT_CARD = 'DEBIT_CARD', 'Debit Card'
    CREDIT_CARD = 'CREDIT_CARD', 'Credit Card'
    NET_BANKING = 'NET_BANKING', 'Net Banking'
    COD = 'COD', 'Cash on Delivery'


class PaymentTransaction(models.Model):
    """
    Records payment transactions. Separate from Order to allow
    multiple payments per order and refund records.
    """
    order = models.ForeignKey(
        'orders.Order',
        on_delete=models.CASCADE,
        related_name='payments'
    )
    transaction_id = models.CharField(max_length=100, unique=True)
    payment_method = models.CharField(max_length=20, choices=PaymentMethod.choices)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    status = models.CharField(max_length=20, choices=[
        ('PENDING', 'Pending'),
        ('SUCCESS', 'Successful'),
        ('FAILED', 'Failed'),
        ('REFUNDED', 'Refunded'),
        ('PARTIALLY_REFUNDED', 'Partially Refunded'),
    ])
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
    ], default='PENDING')
    requested_by = models.CharField(max_length=255)
    approved_by = models.CharField(max_length=255, blank=True)
    rejection_reason = models.TextField(blank=True, default='')
    requested_at = models.DateTimeField(auto_now_add=True)
    processed_at = models.DateTimeField(null=True, blank=True)
    refund_transaction_id = models.CharField(max_length=100, blank=True)

    class Meta:
        db_table = 'payments_refundrequest'
        ordering = ['-requested_at']

    def __str__(self):
        return f"Refund #{self.id} for {self.payment} - {self.get_status_display()}"