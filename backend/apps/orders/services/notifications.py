"""
Customer Shipping Notification Service
---------------------------------------
Sends manual shipping, dispatch, and AWB notifications to customers via email
and in-app logs. Ensures strict confirmation before returning success.
"""

import logging
from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.utils import timezone

logger = logging.getLogger(__name__)


class NotificationError(Exception):
    def __init__(self, detail, *, code='notification_failed', status_code=400):
        super().__init__(detail)
        self.detail = detail
        self.code = code
        self.status_code = status_code


def send_shipping_notification(order, *, actor_username='admin', custom_note=None):
    """
    Delivers a shipment/AWB update notification to the customer.
    Requires courier_name and tracking_number (AWB).
    Returns a structured confirmation payload on success.
    """
    courier_name = order.courier_name
    awb_number = order.tracking_number

    if not courier_name or not awb_number:
        raise NotificationError(
            'Courier company name and AWB number are required before sending a shipping notification.',
            code='missing_courier_details',
            status_code=400,
        )

    customer_name = order.full_name or (order.user.full_name if getattr(order, 'user', None) else 'Valued Customer')
    customer_email = getattr(order.user, 'email', None) if getattr(order, 'user', None) else None
    customer_phone = order.phone or (getattr(order.user, 'phone', '') if getattr(order, 'user', None) else '')

    recipient = customer_email or customer_phone
    if not recipient:
        raise NotificationError(
            'The order does not have a customer email address or phone number on record.',
            code='no_recipient_contact',
            status_code=400,
        )

    status_display = order.get_status_display()
    tracking_url = order.tracking_url or ''
    dispatch_date_str = str(order.dispatch_date) if getattr(order, 'dispatch_date', None) else timezone.now().strftime('%Y-%m-%d')
    note_to_include = custom_note or order.delivery_notes or ''

    # Build plain text email body
    text_content = f"""Dear {customer_name},

Your order #{order.id} from PeekPage Atelier has a shipping update!

Current Status: {status_display}
Courier Company: {courier_name}
AWB / Tracking Number: {awb_number}
Dispatch Date: {dispatch_date_str}
"""
    if tracking_url:
        text_content += f"Track your package: {tracking_url}\n"
    if note_to_include:
        text_content += f"Delivery Notes: {note_to_include}\n"

    text_content += """
Thank you for shopping with PeekPage Atelier.
If you have any questions, feel free to reply to this email.
"""

    # Build rich HTML email body with PeekPage Atelier aesthetic
    tracking_button_html = f'''
        <div style="margin: 24px 0;">
            <a href="{tracking_url}" target="_blank" rel="noopener noreferrer" style="background-color: #C3522C; color: #FAF7F2; padding: 12px 24px; text-decoration: none; border-radius: 4px; font-weight: bold; display: inline-block;">
                Track Consignment ({awb_number})
            </a>
        </div>
    ''' if tracking_url else ''

    html_content = f"""
    <!DOCTYPE html>
    <html>
    <head><meta charset="utf-8"></head>
    <body style="font-family: 'Georgia', serif; background-color: #FAF7F2; color: #1B1817; margin: 0; padding: 24px;">
        <div style="max-width: 600px; margin: 0 auto; background: #FFFFFF; border: 1px solid #E6DED5; border-radius: 8px; padding: 32px;">
            <div style="border-bottom: 2px solid #C3522C; padding-bottom: 16px; margin-bottom: 24px;">
                <h1 style="color: #1B1817; margin: 0; font-size: 24px;">PeekPage Atelier</h1>
                <p style="color: #C3522C; margin: 4px 0 0 0; font-size: 13px;">পিকপেজ অটেলিয়ে — ডেলিভারি ও শিপিং আপডেট</p>
            </div>
            
            <p style="font-size: 16px; line-height: 1.5;">Dear <strong>{customer_name}</strong>,</p>
            <p style="font-size: 15px; line-height: 1.5; color: #4A4644;">
                We are pleased to inform you that your order <strong>#{order.id}</strong> has been updated with shipment and courier details.
            </p>

            <div style="background-color: #FAF7F2; border-left: 4px solid #C3522C; padding: 16px; margin: 20px 0; border-radius: 0 4px 4px 0;">
                <table style="width: 100%; border-collapse: collapse; font-size: 14px;">
                    <tr>
                        <td style="padding: 6px 0; color: #76706B; width: 40%;">Order ID:</td>
                        <td style="padding: 6px 0; font-weight: bold; color: #1B1817;">#{order.id}</td>
                    </tr>
                    <tr>
                        <td style="padding: 6px 0; color: #76706B;">Order Status:</td>
                        <td style="padding: 6px 0; font-weight: bold; color: #2B5E3B;">{status_display}</td>
                    </tr>
                    <tr>
                        <td style="padding: 6px 0; color: #76706B;">Courier Company:</td>
                        <td style="padding: 6px 0; font-weight: bold; color: #1B1817;">{courier_name}</td>
                    </tr>
                    <tr>
                        <td style="padding: 6px 0; color: #76706B;">AWB / Tracking No:</td>
                        <td style="padding: 6px 0; font-weight: bold; font-family: monospace; font-size: 15px; color: #1B1817;">{awb_number}</td>
                    </tr>
                    <tr>
                        <td style="padding: 6px 0; color: #76706B;">Dispatch Date:</td>
                        <td style="padding: 6px 0; color: #1B1817;">{dispatch_date_str}</td>
                    </tr>
                    {f'<tr><td style="padding: 6px 0; color: #76706B;">Notes:</td><td style="padding: 6px 0; color: #1B1817;">{note_to_include}</td></tr>' if note_to_include else ''}
                </table>
            </div>

            {tracking_button_html}

            <p style="font-size: 13px; color: #76706B; line-height: 1.5; margin-top: 32px; border-top: 1px solid #E6DED5; padding-top: 16px;">
                Handcrafted Bengali fine art prints & framed posters. Thank you for supporting Bengali arts & culture.
            </p>
        </div>
    </body>
    </html>
    """

    # Deliver via Email (SMS/WhatsApp providers are not configured)
    if not customer_email:
        raise NotificationError(
            'Customer email address is required. SMS and WhatsApp providers are not configured.',
            code='provider_not_configured',
            status_code=400,
        )

    email_delivered = False
    try:
        subject = f"Shipping Update: Order #{order.id} is {status_display} via {courier_name}"
        from_email = getattr(settings, 'DEFAULT_FROM_EMAIL', 'noreply@peekpage.in')
        msg = EmailMultiAlternatives(subject, text_content, from_email, [customer_email])
        msg.attach_alternative(html_content, "text/html")
        sent_count = msg.send(fail_silently=False)
        if isinstance(sent_count, int) and sent_count < 1:
            raise NotificationError(
                'Email provider did not confirm delivery.',
                code='email_not_confirmed',
                status_code=502,
            )
        email_delivered = True
    except NotificationError:
        raise
    except Exception as e:
        logger.error("Failed to send customer shipping email for order #%s: %s", order.id, e)
        raise NotificationError(
            f"Notification delivery failed via email service: {str(e)}",
            code='email_dispatch_error',
            status_code=502,
        )

    # Persist in internal notifications table as record of dispatch
    try:
        from apps.notifications.models import Notification, NotificationType
        Notification.objects.create(
            notification_type=NotificationType.ORDER_STATUS,
            title=f"Shipping notification sent for Order #{order.id}",
            message=f"AWB {awb_number} ({courier_name}) notified to {recipient}.",
            actor=actor_username,
            related_order=order,
            metadata={
                'recipient': recipient,
                'email_delivered': email_delivered,
                'courier_name': courier_name,
                'awb_number': awb_number,
                'tracking_url': tracking_url,
                'status': order.status,
            }
        )
    except Exception:
        pass

    # Audit logging in MongoDB
    try:
        from apps.admin_auth.mongo import get_admin_logs_collection
        get_admin_logs_collection().insert_one({
            'admin': actor_username,
            'action': 'CUSTOMER_SHIPPING_NOTIFICATION_SENT',
            'order_id': order.id,
            'recipient': recipient,
            'courier_name': courier_name,
            'awb_number': awb_number,
            'status': order.status,
            'timestamp': timezone.now(),
        })
    except Exception:
        pass

    return {
        'success': True,
        'message': f"Customer notification successfully delivered to {recipient}.",
        'recipient': recipient,
        'email_delivered': email_delivered,
        'order_id': order.pk,
        'courier_name': courier_name,
        'awb_number': awb_number,
        'tracking_url': tracking_url,
        'current_status': status_display,
        'sent_at': timezone.now().isoformat(),
    }
