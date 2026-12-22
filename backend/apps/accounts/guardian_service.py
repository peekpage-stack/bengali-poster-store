"""
Guardian Notification Service
-----------------------------
Handles optional transactional order notifications for under-18 customers
who have parent/guardian details recorded and have not withdrawn consent.

NOTE: Guardian OTP / token verification has been intentionally removed.
Never log guardian email addresses, phone numbers, or other PII.
"""

import logging

logger = logging.getLogger(__name__)

DPDP_CONSENT_VERSION = "DPDP-2023-V1"


class GuardianNotificationService:
    @staticmethod
    def _get_active_guardian(user):
        if not getattr(user, 'is_under_18', False):
            return None
        try:
            guardian = user.guardian
        except Exception:
            return None
        if not guardian or guardian.withdrawn_at is not None:
            return None
        return guardian

    @staticmethod
    def send_order_placed_notification(order):
        """
        Records intent to send an order confirmation notification to the
        guardian of an under-18 customer when enabled.
        """
        guardian = GuardianNotificationService._get_active_guardian(order.user)
        if not guardian or not guardian.notify_order_placed:
            return

        logger.info(
            "[GUARDIAN ORDER NOTIFICATION] Order #%s placed by minor user #%s (guardian #%s).",
            order.id,
            order.user_id,
            guardian.id,
        )

    @staticmethod
    def send_order_status_notification(order, new_status):
        """
        Records intent to send an order status update notification to the
        guardian of an under-18 customer when enabled.
        """
        guardian = GuardianNotificationService._get_active_guardian(order.user)
        if not guardian or not guardian.notify_order_status:
            return

        logger.info(
            "[GUARDIAN STATUS UPDATE] Order #%s updated to '%s' for user #%s (guardian #%s).",
            order.id,
            new_status,
            order.user_id,
            guardian.id,
        )
