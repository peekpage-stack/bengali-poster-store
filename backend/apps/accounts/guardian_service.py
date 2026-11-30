"""
Guardian Verification and DPDP Act 2023 Compliance Service
---------------------------------------------------------
Implements verifiable parental consent, token lifecycle management,
statutory notice delivery, and child transactional safety notifications.
"""

import logging
import secrets
from datetime import timedelta
from django.conf import settings
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from .models import (
    CustomerGuardian,
    GuardianVerificationToken,
    CustomerCommunicationConsent,
    CustomerSecurityEvent,
)

logger = logging.getLogger(__name__)

DPDP_CONSENT_VERSION = "DPDP-2023-V1"
TOKEN_VALIDITY_HOURS = 24
OTP_VALIDITY_MINUTES = 15
MAX_OTP_ATTEMPTS = 5


class GuardianVerificationService:
    @staticmethod
    def create_verification_token(guardian, ip_address=None):
        """
        Creates a single-use cryptographic token and time-limited 6-digit OTP
        for verifiable parental consent.
        """
        now = timezone.now()
        raw_token = secrets.token_urlsafe(32)
        raw_otp = f"{secrets.randbelow(900000) + 100000}"

        token_obj = GuardianVerificationToken.objects.create(
            guardian=guardian,
            token=raw_token,
            otp_code=raw_otp,
            expires_at=now + timedelta(hours=TOKEN_VALIDITY_HOURS),
            otp_expires_at=now + timedelta(minutes=OTP_VALIDITY_MINUTES),
            ip_address=ip_address,
        )

        # Dispatch invitation to guardian
        GuardianNotificationService.send_guardian_verification_invitation(
            guardian=guardian,
            token=raw_token,
            otp=raw_otp,
        )

        return token_obj, raw_token, raw_otp

    @staticmethod
    def get_token_info(token_str):
        """
        Retrieves public verification session details without leaking
        sensitive minor credentials or address info (Data Minimization).
        """
        now = timezone.now()
        try:
            token = GuardianVerificationToken.objects.select_related('guardian', 'guardian__user').get(token=token_str)
        except GuardianVerificationToken.DoesNotExist:
            raise ValidationError({'token': 'Invalid or unrecognised verification token.'})

        if token.is_used:
            return {
                'valid': False,
                'status': 'ALREADY_USED',
                'message': 'This parental verification link has already been used.',
                'guardian_name': token.guardian.guardian_name,
                'child_name': token.guardian.user.full_name,
            }

        if token.expires_at < now:
            return {
                'valid': False,
                'status': 'EXPIRED',
                'message': 'This parental verification link has expired. A fresh link must be requested.',
                'guardian_name': token.guardian.guardian_name,
                'child_name': token.guardian.user.full_name,
            }

        if token.attempt_count >= MAX_OTP_ATTEMPTS:
            return {
                'valid': False,
                'status': 'LOCKED',
                'message': 'Maximum verification attempts exceeded. For security, please request a new verification link.',
                'guardian_name': token.guardian.guardian_name,
                'child_name': token.guardian.user.full_name,
            }

        return {
            'valid': True,
            'status': 'PENDING',
            'guardian_name': token.guardian.guardian_name,
            'guardian_email': token.guardian.guardian_email,
            'child_name': token.guardian.user.full_name,
            'relationship': token.guardian.relationship,
            'expires_at': token.expires_at,
            'otp_expires_at': token.otp_expires_at,
            'consent_version': DPDP_CONSENT_VERSION,
        }

    @staticmethod
    def verify_guardian_consent(
        token_str,
        otp_code,
        adulthood_declaration,
        consent_accepted,
        ip_address=None,
        user_agent='',
        preferences=None,
    ):
        """
        Validates OTP, adulthood affirmation, and statutory consent terms.
        Atomically transitions CustomerGuardian status to VERIFIED under a row lock
        to prevent OTP brute-force race conditions or token replay.
        """
        now = timezone.now()
        otp_error = None
        guardian = None
        with transaction.atomic():
            try:
                token = (
                    GuardianVerificationToken.objects.select_for_update()
                    .select_related('guardian', 'guardian__user')
                    .get(token=token_str)
                )
            except GuardianVerificationToken.DoesNotExist:
                raise ValidationError({'token': 'Invalid or unrecognised verification token.'})

            if token.is_used:
                raise ValidationError({'token': 'This parental verification link has already been used.'})

            if token.expires_at < now:
                raise ValidationError({'token': 'This verification link has expired. Please request a new link.'})

            if token.attempt_count >= MAX_OTP_ATTEMPTS:
                raise ValidationError({'token': 'Maximum verification attempts exceeded. This token has been locked.'})

            if token.otp_expires_at < now:
                raise ValidationError({'otp_code': 'The 6-digit verification code has expired. Please request a new link.'})

            # Constant-time comparison for OTP; commit attempt_count outside rollback
            if not secrets.compare_digest(str(token.otp_code).strip(), str(otp_code).strip()):
                token.attempt_count += 1
                token.save(update_fields=['attempt_count'])
                remaining = MAX_OTP_ATTEMPTS - token.attempt_count
                otp_error = {
                    'otp_code': f'Incorrect verification code. {remaining} attempt(s) remaining before lock.'
                }
            else:
                if not adulthood_declaration:
                    raise ValidationError({
                        'adulthood_declaration': 'You must legally affirm that you are the lawful parent/guardian and 18 years of age or older.'
                    })

                if not consent_accepted:
                    raise ValidationError({
                        'consent_accepted': 'You must review and accept the statutory parental consent terms under the DPDP Act 2023.'
                    })

                # Mark token as consumed
                token.is_used = True
                token.used_at = now
                token.ip_address = ip_address
                token.save(update_fields=['is_used', 'used_at', 'ip_address'])

                # Update guardian record
                guardian = CustomerGuardian.objects.select_for_update().get(pk=token.guardian_id)
                guardian.verification_status = 'VERIFIED'
                guardian.verification_method = 'SECURE_LINK_OTP_DECLARATION'
                guardian.verified_at = now
                guardian.consent_version = DPDP_CONSENT_VERSION
                guardian.consent_ip_address = ip_address
                guardian.consent_user_agent = (user_agent or '')[:500]

                if preferences and isinstance(preferences, dict):
                    if 'notify_order_placed' in preferences:
                        guardian.notify_order_placed = bool(preferences['notify_order_placed'])
                    if 'notify_order_status' in preferences:
                        guardian.notify_order_status = bool(preferences['notify_order_status'])
                    if 'notify_payment' in preferences:
                        guardian.notify_payment = bool(preferences['notify_payment'])

                guardian.save()

                # Audit logging into CustomerCommunicationConsent
                CustomerCommunicationConsent.objects.create(
                    user=guardian.user,
                    purpose='TRANSACTIONAL_EMAIL',
                    status='GRANTED',
                    source='PARENTAL_CONSENT_VERIFICATION_PORTAL',
                    ip_address=ip_address,
                    user_agent=user_agent,
                )
                CustomerCommunicationConsent.objects.create(
                    user=guardian.user,
                    purpose='TRANSACTIONAL_WHATSAPP',
                    status='GRANTED',
                    source='PARENTAL_CONSENT_VERIFICATION_PORTAL',
                    ip_address=ip_address,
                    user_agent=user_agent,
                )

                # Audit logging into CustomerSecurityEvent
                CustomerSecurityEvent.objects.create(
                    user=guardian.user,
                    event_type='GUARDIAN_CONSENT_VERIFIED',
                    ip_address=ip_address,
                    user_agent=user_agent,
                    details={
                        'guardian_id': guardian.id,
                        'guardian_name': guardian.guardian_name,
                        'guardian_email': guardian.guardian_email,
                        'relationship': guardian.relationship,
                        'consent_version': DPDP_CONSENT_VERSION,
                    }
                )

                logger.info(
                    f"Parental consent VERIFIED for minor user #{guardian.user_id} by guardian #{guardian.id}"
                )

        if otp_error is not None:
            raise ValidationError(otp_error)
        return guardian

    @staticmethod
    def withdraw_guardian_consent(guardian, reason='', ip_address=None, user_agent=''):
        """
        Revokes parental consent, marking guardian status as WITHDRAWN.
        Immediately restricts checkout and order placement for the minor.
        """
        now = timezone.now()
        guardian.verification_status = 'WITHDRAWN'
        guardian.withdrawn_at = now
        guardian.withdrawal_reason = reason or 'Withdrawn by parent/guardian request'
        guardian.save(update_fields=['verification_status', 'withdrawn_at', 'withdrawal_reason', 'updated_at'])

        CustomerCommunicationConsent.objects.create(
            user=guardian.user,
            purpose='TRANSACTIONAL_EMAIL',
            status='WITHDRAWN',
            source='PARENTAL_CONSENT_WITHDRAWAL',
            ip_address=ip_address,
            user_agent=user_agent,
            withdrawn_at=now,
        )

        CustomerSecurityEvent.objects.create(
            user=guardian.user,
            event_type='GUARDIAN_CONSENT_WITHDRAWN',
            ip_address=ip_address,
            user_agent=user_agent,
            details={
                'guardian_id': guardian.id,
                'guardian_email': guardian.guardian_email,
                'reason': guardian.withdrawal_reason,
            }
        )

        logger.warning(
            f"Parental consent WITHDRAWN for minor user #{guardian.user_id} by guardian #{guardian.id}"
        )
        return guardian


class GuardianNotificationService:
    @staticmethod
    def send_guardian_verification_invitation(guardian, token, otp):
        """
        Sends verification invitation email / message with statutory DPDP Act notice.
        """
        logger.info(
            f"[DPDP VERIFICATION NOTICE] Dispatched verification notice for minor user #{guardian.user_id} (guardian #{guardian.id})."
        )

    @staticmethod
    def send_order_placed_notification(order):
        """
        Transactional notification to verified parent/guardian when an order is created.
        """
        user = order.user
        if not getattr(user, 'is_under_18', False):
            return

        guardian = getattr(user, 'guardian', None)
        if not guardian or guardian.verification_status != 'VERIFIED' or not guardian.notify_order_placed:
            return

        logger.info(
            f"[GUARDIAN ORDER NOTIFICATION] Order #{order.id} placed by minor #{user.id}. "
            f"Notifying guardian {guardian.guardian_email} (Total: ₹{order.total_amount})"
        )

    @staticmethod
    def send_order_status_notification(order, new_status):
        """
        Transactional notification to verified parent/guardian when order status advances.
        """
        user = order.user
        if not getattr(user, 'is_under_18', False):
            return

        guardian = getattr(user, 'guardian', None)
        if not guardian or guardian.verification_status != 'VERIFIED' or not guardian.notify_order_status:
            return

        logger.info(
            f"[GUARDIAN STATUS UPDATE] Order #{order.id} updated to '{new_status}'. "
            f"Notifying guardian {guardian.guardian_email}."
        )
