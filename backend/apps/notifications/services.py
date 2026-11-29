"""
Notifications Service Helpers
-----------------------------
1. Admin Notification Center triggers (safe creation for orders, customers,
   payments, stock alerts, refunds, cancellations, and failed deliveries).
2. Verified Customer Email Notification dispatcher (never pretends an email,
   SMS, or WhatsApp message was sent if the provider did not confirm it).
"""

import logging
from django.conf import settings
from django.core.mail import EmailMultiAlternatives

from .models import Notification, NotificationType

logger = logging.getLogger(__name__)


class CustomerNotificationError(Exception):
    def __init__(self, detail, *, code='notification_failed', status_code=400):
        super().__init__(detail)
        self.detail = detail
        self.code = code
        self.status_code = status_code


def create_admin_notification(
    notification_type,
    title,
    message,
    *,
    actor='system',
    related_order=None,
    related_product=None,
    related_customer=None,
    metadata=None,
):
    """Safely create an admin notification record."""
    try:
        return Notification.objects.create(
            notification_type=notification_type,
            title=str(title)[:255],
            message=str(message),
            actor=str(actor or 'system')[:255],
            related_order=related_order,
            related_product=related_product,
            related_customer=related_customer,
            metadata=metadata or {},
        )
    except Exception as exc:
        logger.warning("Could not persist admin notification (%s): %s", notification_type, exc)
        return None


def notify_stock_level(poster, *, actor='system'):
    """Create LOW_STOCK or OUT_OF_STOCK admin notification when stock crosses threshold."""
    if not poster:
        return None
    threshold = getattr(poster, 'low_stock_threshold', None)
    if threshold is None:
        threshold = getattr(settings, 'LOW_STOCK_THRESHOLD', 5)

    stock = getattr(poster, 'stock', 0) or 0
    if stock <= 0:
        return create_admin_notification(
            NotificationType.OUT_OF_STOCK,
            f"Out of stock: {poster.title}",
            f"Poster '{poster.title}' (SKU: {getattr(poster, 'sku', '') or poster.id}) has 0 units remaining.",
            actor=actor,
            related_product=poster,
            metadata={'stock': stock, 'threshold': threshold},
        )
    if stock <= threshold:
        return create_admin_notification(
            NotificationType.LOW_STOCK,
            f"Low stock alert: {poster.title}",
            f"Poster '{poster.title}' has {stock} units left (threshold: {threshold}).",
            actor=actor,
            related_product=poster,
            metadata={'stock': stock, 'threshold': threshold},
        )
    return None


def send_customer_email(*, to_email, subject, text_body, html_body=None, channel='email'):
    """
    Dispatch a customer notification via the configured email backend.
    SMS / WhatsApp channels are explicitly rejected because no SMS/WhatsApp provider
    is configured — never pretends a message was sent.
    """
    normalized_channel = (channel or 'email').strip().lower()
    if normalized_channel in ('sms', 'whatsapp'):
        raise CustomerNotificationError(
            f"{normalized_channel.upper()} provider is not configured. Use email or configure an SMS/WhatsApp gateway.",
            code='provider_not_configured',
            status_code=400,
        )

    if not to_email or '@' not in str(to_email):
        raise CustomerNotificationError(
            'A valid customer email address is required.',
            code='invalid_recipient_email',
            status_code=400,
        )

    email_backend = getattr(settings, 'EMAIL_BACKEND', '')
    if 'dummy' in email_backend.lower():
        raise CustomerNotificationError(
            'Email provider is configured as a dummy no-op backend and cannot confirm delivery.',
            code='provider_not_configured',
            status_code=503,
        )

    from_email = getattr(settings, 'DEFAULT_FROM_EMAIL', 'noreply@peekpage.in')
    msg = EmailMultiAlternatives(subject, text_body, from_email, [to_email])
    if html_body:
        msg.attach_alternative(html_body, 'text/html')

    try:
        sent_count = msg.send(fail_silently=False)
    except Exception as exc:
        logger.error("Customer email dispatch failed for %s: %s", to_email, exc)
        raise CustomerNotificationError(
            f"Email provider rejected or failed to deliver message: {exc}",
            code='email_dispatch_error',
            status_code=502,
        )

    if isinstance(sent_count, int) and sent_count < 1:
        raise CustomerNotificationError(
            'Email provider did not confirm message delivery (0 messages sent).',
            code='email_not_confirmed',
            status_code=502,
        )

    return {
        'success': True,
        'channel': 'email',
        'recipient': to_email,
        'confirmed': True,
    }
