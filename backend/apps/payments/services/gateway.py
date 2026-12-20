"""
Payment Gateway and Refund Verification Service
------------------------------------------------
Provides the payment-provider boundary. Financial verification and refund execution
remain unavailable until an approved provider integration is configured.
"""

import logging
from decimal import Decimal
from django.db import transaction
from django.utils import timezone

from apps.payments.models import PaymentTransaction, RefundRequest

logger = logging.getLogger(__name__)


class PaymentGatewayError(Exception):
    def __init__(self, detail, *, code='gateway_error', status_code=400):
        super().__init__(detail)
        self.detail = detail
        self.code = code
        self.status_code = status_code


class RefundError(Exception):
    def __init__(self, detail, *, code='refund_error', status_code=400):
        super().__init__(detail)
        self.detail = detail
        self.code = code
        self.status_code = status_code


def verify_gateway_payment(payment, actor_username='admin'):
    logger.warning(
        'Payment verification requested without an approved provider.',
        extra={'event': 'payment_provider_unavailable', 'payment_id': payment.pk},
    )
    raise PaymentGatewayError(
        'Payment verification is unavailable until an approved provider is configured.',
        code='provider_unavailable',
        status_code=503,
    )


@transaction.atomic
def execute_gateway_refund(refund_request, actor_username='admin'):
    """
    Executes a refund through provider verification.
    STRICT RULE:
    1. Never mark refund successful without verified backend processing.
    2. Completed refunds MUST NOT be automatically undone.
    """
    refund_request = RefundRequest.objects.select_for_update().get(pk=refund_request.pk)
    payment = PaymentTransaction.objects.select_for_update().get(pk=refund_request.payment_id)
    if refund_request.status == 'COMPLETED':
        raise RefundError('This refund request has already been completed.', code='already_completed')

    if refund_request.status == 'REJECTED':
        raise RefundError('This refund request has been rejected.', code='already_rejected')
    if refund_request.status != 'PENDING':
        raise RefundError(
            'Only pending refund requests can be processed.',
            code='invalid_refund_status',
        )

    if payment.status not in ['SUCCESS', 'PARTIALLY_REFUNDED']:
        raise RefundError(
            f"Cannot refund transaction in status '{payment.status}'. Only successful payments can be refunded.",
            code='invalid_payment_status',
        )

    remaining_refundable = payment.amount - payment.refunded_amount
    if refund_request.amount <= Decimal('0.00'):
        raise RefundError('Refund amount must be greater than zero.', code='invalid_amount')

    if refund_request.amount > remaining_refundable:
        raise RefundError(
            f"Refund amount (₹{refund_request.amount}) exceeds remaining refundable balance of ₹{remaining_refundable}.",
            code='amount_exceeds_balance',
        )

    logger.warning(
        'Refund processing requested without an approved provider.',
        extra={'event': 'refund_provider_unavailable', 'refund_id': refund_request.pk},
    )
    raise PaymentGatewayError(
        'Refund processing is unavailable until an approved provider is configured.',
        code='provider_unavailable',
        status_code=503,
    )


def reject_gateway_refund(refund_request, actor_username='admin', rejection_reason=''):
    """
    Rejects a pending refund request with recorded reason.
    """
    if refund_request.status == 'COMPLETED':
        raise RefundError('Completed refunds cannot be rejected.', code='already_completed')
    if refund_request.status == 'REJECTED':
        raise RefundError('This refund request has already been rejected.', code='already_rejected')
    if refund_request.status != 'PENDING':
        raise RefundError(
            'Only pending refund requests can be rejected.',
            code='invalid_refund_status',
        )

    now = timezone.now()
    refund_request.status = 'REJECTED'
    refund_request.approved_by = actor_username
    refund_request.rejection_reason = rejection_reason or 'Rejected by administrator.'
    refund_request.processed_at = now
    refund_request.save(update_fields=['status', 'approved_by', 'rejection_reason', 'processed_at'])

    try:
        from apps.admin_auth.mongo import get_admin_logs_collection
        get_admin_logs_collection().insert_one({
            'admin': actor_username,
            'action': 'REFUND_REQUEST_REJECTED',
            'refund_id': refund_request.id,
            'payment_id': refund_request.payment_id,
            'reason': refund_request.rejection_reason,
            'timestamp': now,
        })
    except Exception:
        logger.error(
            'Refund rejection audit write failed.',
            extra={'event': 'refund_audit_write_failed', 'refund_id': refund_request.pk},
        )

    return {
        'success': True,
        'message': 'Refund request has been rejected.',
        'refund_id': refund_request.id,
        'status': 'REJECTED',
        'rejection_reason': refund_request.rejection_reason,
    }
