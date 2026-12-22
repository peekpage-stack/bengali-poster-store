"""
Customer Authentication & Profile Views
---------------------------------------
Exposes REST API endpoints for:
1. RegisterView: Registers new customers & immediately logs them in with JWTs[cite: 1].
2. LoginView: Authenticates existing customers via Email OR Phone + Password[cite: 1].
3. MeView: Returns the currently logged-in customer's profile details[cite: 1].
"""

import logging
from concurrent.futures import ThreadPoolExecutor
from threading import BoundedSemaphore

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.mail import EmailMultiAlternatives
from django.db import transaction
from django.db.models import Q
from django.template.loader import render_to_string
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode
from django.contrib.auth.tokens import default_token_generator
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.settings import api_settings
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenRefreshView

from .models import User
from .serializers import (
    CustomerRegisterSerializer,
    CustomerLoginSerializer,
    CustomerProfileSerializer,
    PasswordResetRequestSerializer,
    PasswordResetConfirmSerializer,
    CustomerLogoutSerializer,
)
from .token_security import (
    PASSWORD_VERSION_CLAIM,
    PasswordVersionTokenRefreshSerializer,
    password_version,
    password_version_matches,
)
from .security import CustomerLoginSecurityService
from utils.rate_limiting import TokenBucketThrottle, BotProtectionService
from .throttles import (
    PasswordResetConfirmThrottle,
    PasswordResetEmailThrottle,
    PasswordResetIPThrottle,
    CustomerLoginIPThrottle,
    CustomerLogoutThrottle,
    CustomerRegistrationIPThrottle,
    CustomerTokenRefreshThrottle,
)


logger = logging.getLogger(__name__)
PASSWORD_RESET_EMAIL_WORKERS = ThreadPoolExecutor(
    max_workers=2,
    thread_name_prefix='password-reset-email',
)
PASSWORD_RESET_EMAIL_SLOTS = BoundedSemaphore(20)
PASSWORD_RESET_RESPONSE = {
    'detail': 'If an account exists with this email address, a password reset link will be sent.',
}


def _deliver_password_reset_email(user):
    try:
        uid = urlsafe_base64_encode(force_bytes(user.pk))
        token = default_token_generator.make_token(user)
        reset_timeout = settings.PASSWORD_RESET_TIMEOUT
        expiration_period = (
            f'{reset_timeout // 60} minutes'
            if reset_timeout % 60 == 0
            else f'{reset_timeout} seconds'
        )
        context = {
            'customer_name': user.full_name,
            'reset_url': (
                f'{settings.CUSTOMER_FRONTEND_URL}/reset-password/{uid}/{token}'
            ),
            'expiration_period': expiration_period,
        }
        message = EmailMultiAlternatives(
            subject='Reset your PeekPage password',
            body=render_to_string('accounts/password_reset_email.txt', context),
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=[user.email],
        )
        message.attach_alternative(
            render_to_string('accounts/password_reset_email.html', context),
            'text/html',
        )
        message.send(fail_silently=False)
    except Exception:
        logger.error('Password reset email delivery failed.')


def _queue_password_reset_email(user):
    if (
        settings.DEBUG
        and settings.EMAIL_BACKEND == 'django.core.mail.backends.console.EmailBackend'
    ):
        _deliver_password_reset_email(user)
        return

    if not PASSWORD_RESET_EMAIL_SLOTS.acquire(blocking=False):
        logger.error('Password reset email queue is full.')
        return

    try:
        future = PASSWORD_RESET_EMAIL_WORKERS.submit(
            _deliver_password_reset_email,
            user,
        )
        future.add_done_callback(lambda _: PASSWORD_RESET_EMAIL_SLOTS.release())
    except RuntimeError:
        PASSWORD_RESET_EMAIL_SLOTS.release()
        logger.error('Password reset email delivery could not be queued.')


def get_tokens_for_user(user):
    """
    Helper function to generate SimpleJWT access and refresh tokens for a customer[cite: 1].
    """
    refresh = RefreshToken.for_user(user)
    refresh[PASSWORD_VERSION_CLAIM] = password_version(user)
    return {
        'refresh': str(refresh),
        'access': str(refresh.access_token),
    }


class RegisterView(APIView):
    """
    POST /api/auth/register/[cite: 1]
    Creates a new customer account in PostgreSQL and returns JWT tokens so the customer
    can proceed directly to checkout after clicking "Buy Now".
    """
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [CustomerRegistrationIPThrottle, TokenBucketThrottle]
    token_bucket_scope = 'auth_register'

    def throttled(self, request, wait):
        import math
        from rest_framework.exceptions import Throttled

        if wait and wait >= 60:
            minutes = max(1, math.ceil(wait / 60))
            unit = 'minute' if minutes == 1 else 'minutes'
            message = f'Too many registration attempts. Please try again in about {minutes} {unit}.'
        elif wait:
            seconds = max(1, math.ceil(wait))
            unit = 'second' if seconds == 1 else 'seconds'
            message = f'Too many registration attempts. Please try again in {seconds} {unit}.'
        else:
            message = 'Too many registration attempts. Please try again later.'

        exc = Throttled(wait=None, detail=message)
        if wait is not None:
            exc.wait = math.ceil(wait)
        raise exc

    def post(self, request):
        # Honeypot bot protection
        is_clean, bot_error = BotProtectionService.inspect_request(request, request.data)
        if not is_clean:
            return Response({'error': bot_error, 'code': 'bot_detected'}, status=status.HTTP_400_BAD_REQUEST)

        serializer = CustomerRegisterSerializer(data=request.data, context={'request': request})
        if serializer.is_valid():
            user = serializer.save()
            tokens = get_tokens_for_user(user)
            try:
                from apps.notifications.models import NotificationType
                from apps.notifications.services import create_admin_notification
                create_admin_notification(
                    NotificationType.NEW_CUSTOMER,
                    f"New customer registered: {user.full_name}",
                    f"Customer {user.full_name} ({user.email}) created an account.",
                    actor='SYSTEM',
                    related_customer=user,
                    metadata={'email': user.email},
                )
            except Exception:
                pass

            return Response({
                'message': 'Registration successful.',
                'user': CustomerProfileSerializer(user).data,
                'tokens': tokens
            }, status=status.HTTP_201_CREATED)

        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class LoginView(APIView):
    """
    POST /api/auth/login/[cite: 1]
    Authenticates a customer using either Email ID or Phone Number and Password.
    Protected with rate limiting, brute-force protection, progressive lockout,
    timing attack mitigation, and security event logging.
    """
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [CustomerLoginIPThrottle]

    def post(self, request):
        serializer = CustomerLoginSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        raw_identifier = serializer.validated_data['identifier']
        password = serializer.validated_data['password']
        client_ip = CustomerLoginSecurityService.get_client_ip(request)
        user_agent = request.META.get('HTTP_USER_AGENT', '')

        # 1. Pre-authentication check: lockout and rate-limiting
        is_allowed, block_reason, retry_after = CustomerLoginSecurityService.check_login_permitted(
            raw_identifier, client_ip
        )
        if not is_allowed:
            resp_data = {
                'error': 'Too many failed login attempts. Please try again later.',
                'detail': 'Account temporarily locked due to multiple failed login attempts.',
                'retry_after': retry_after,
            }
            response = Response(resp_data, status=status.HTTP_429_TOO_MANY_REQUESTS)
            response['Retry-After'] = str(retry_after)
            return response

        # 2. Look up user by matching either Email (case-insensitive) or Phone Number
        user = User.objects.filter(
            Q(email__iexact=raw_identifier.strip()) | Q(phone=raw_identifier.strip())
        ).first()

        # 3. Verify user exists and credentials are correct
        # Use constant-time comparison to prevent user enumeration via timing
        if not user:
            CustomerLoginSecurityService.execute_constant_time_dummy_check(password)
            is_locked, lockout_duration, attempts_left = CustomerLoginSecurityService.record_failed_attempt(
                raw_identifier, client_ip, user_agent=user_agent, user=None
            )
            if is_locked:
                resp_data = {
                    'error': 'Too many failed login attempts. Please try again later.',
                    'detail': 'Account temporarily locked due to multiple failed login attempts.',
                    'retry_after': lockout_duration,
                }
                response = Response(resp_data, status=status.HTTP_429_TOO_MANY_REQUESTS)
                response['Retry-After'] = str(lockout_duration)
                return response

            return Response(
                {'error': 'Unable to log in. Please check your credentials or try again later.'},
                status=status.HTTP_401_UNAUTHORIZED
            )

        if not user.check_password(password):
            is_locked, lockout_duration, attempts_left = CustomerLoginSecurityService.record_failed_attempt(
                raw_identifier, client_ip, user_agent=user_agent, user=user
            )
            if is_locked:
                resp_data = {
                    'error': 'Too many failed login attempts. Please try again later.',
                    'detail': 'Account temporarily locked due to multiple failed login attempts.',
                    'retry_after': lockout_duration,
                }
                response = Response(resp_data, status=status.HTTP_429_TOO_MANY_REQUESTS)
                response['Retry-After'] = str(lockout_duration)
                return response

            return Response(
                {'error': 'Unable to log in. Please check your credentials or try again later.'},
                status=status.HTTP_401_UNAUTHORIZED
            )

        # 4. Check account status (inactive or deleted)
        if not user.is_active or user.is_deleted:
            return Response(
                {'error': 'This customer account is inactive or has been closed.', 'code': 'inactive_account'},
                status=status.HTTP_403_FORBIDDEN
            )

        # 5. Check for active temporary or permanent ban
        active_ban = user.get_active_ban()
        if active_ban:
            is_temp = active_ban.ban_type == 'TEMPORARY'
            msg = f"Your account has been suspended ({active_ban.get_ban_type_display()}). Reason: {active_ban.reason}"
            if is_temp and active_ban.expires_at:
                msg += f" (Expires: {active_ban.expires_at.strftime('%d %b %Y, %H:%M')})"
            return Response(
                {
                    'error': msg,
                    'code': 'account_banned',
                    'ban_type': active_ban.ban_type,
                    'reason': active_ban.reason,
                    'expires_at': active_ban.expires_at,
                },
                status=status.HTTP_403_FORBIDDEN
            )

        # 6. Login successful: clear lockout & failed attempts, log security event
        CustomerLoginSecurityService.record_login_success(
            raw_identifier, client_ip, user_agent=user_agent, user=user
        )

        # Issue SimpleJWT tokens
        tokens = get_tokens_for_user(user)

        return Response({
            'message': 'Login successful.',
            'user': CustomerProfileSerializer(user).data,
            'tokens': tokens
        }, status=status.HTTP_200_OK)


class MeView(APIView):
    """
    GET /api/auth/me/[cite: 1]
    Returns the profile of the currently authenticated customer.
    Requires Header: 'Authorization: Bearer <access_token>'
    Strictly scoped to request.user - prevents IDOR.
    """
    permission_classes = [IsAuthenticated]

    def get(self, request):
        serializer = CustomerProfileSerializer(request.user)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def patch(self, request):
        """
        PATCH /api/auth/me/
        Allows authenticated customers to update their own profile (full_name, phone).
        Prevents IDOR by strictly binding update to request.user.
        """
        user = request.user
        serializer = CustomerProfileSerializer(user, data=request.data, partial=True, context={'request': request})
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data, status=status.HTTP_200_OK)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class PasswordResetRequestView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [PasswordResetIPThrottle, PasswordResetEmailThrottle, TokenBucketThrottle]
    token_bucket_scope = 'auth_password_reset'

    def post(self, request):
        is_clean, bot_error = BotProtectionService.inspect_request(request, request.data)
        if not is_clean:
            return Response({'error': bot_error, 'code': 'bot_detected'}, status=status.HTTP_400_BAD_REQUEST)

        serializer = PasswordResetRequestSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        email_address = serializer.validated_data['email']
        client_ip = CustomerLoginSecurityService.get_client_ip(request)
        user_agent = request.META.get('HTTP_USER_AGENT', '')

        user = User.objects.filter(
            email__iexact=email_address,
            is_active=True,
        ).first()

        CustomerLoginSecurityService.log_security_event(
            event_type='PASSWORD_RESET_REQUEST',
            identifier=email_address,
            ip_address=client_ip,
            user_agent=user_agent,
            user=user,
            details={'account_found': bool(user)}
        )

        if user:
            _queue_password_reset_email(user)

        return Response(PASSWORD_RESET_RESPONSE, status=status.HTTP_200_OK)


class PasswordResetConfirmView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [PasswordResetConfirmThrottle]

    def post(self, request):
        serializer = PasswordResetConfirmSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        client_ip = CustomerLoginSecurityService.get_client_ip(request)
        user_agent = request.META.get('HTTP_USER_AGENT', '')

        try:
            user_id = get_user_model()._meta.pk.to_python(
                force_str(urlsafe_base64_decode(serializer.validated_data['uid']))
            )
        except (DjangoValidationError, TypeError, ValueError, OverflowError):
            return self.invalid_link_response()

        with transaction.atomic():
            user = get_user_model()._default_manager.select_for_update().filter(
                pk=user_id,
                is_active=True,
            ).first()
            if not user or not default_token_generator.check_token(
                user,
                serializer.validated_data['token'],
            ):
                return self.invalid_link_response()

            new_password = serializer.validated_data['new_password']
            try:
                validate_password(new_password, user=user)
            except DjangoValidationError as error:
                return Response(
                    {'new_password': error.messages},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            user.set_password(new_password)
            user.save(update_fields=['password'])

            # Automatically clear lockout and reset failed attempts for this user upon verified reset
            if user.email:
                CustomerLoginSecurityService.reset_account_lockout(
                    user.email, reason="Password reset completed"
                )
            if user.phone:
                CustomerLoginSecurityService.reset_account_lockout(
                    user.phone, reason="Password reset completed"
                )

            CustomerLoginSecurityService.log_security_event(
                event_type='PASSWORD_RESET_SUCCESS',
                identifier=user.email or user.phone or str(user.pk),
                ip_address=client_ip,
                user_agent=user_agent,
                user=user,
                details={'message': 'Password reset confirmed and lockout cleared'}
            )

        return Response(
            {'detail': 'Your password has been changed successfully.'},
            status=status.HTTP_200_OK,
        )

    @staticmethod
    def invalid_link_response():
        return Response(
            {'detail': 'This password reset link is invalid or has expired.'},
            status=status.HTTP_400_BAD_REQUEST,
        )


class PasswordAwareTokenRefreshView(TokenRefreshView):
    permission_classes = [AllowAny]
    serializer_class = PasswordVersionTokenRefreshSerializer
    throttle_classes = [CustomerTokenRefreshThrottle]


class CustomerLogoutView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [CustomerLogoutThrottle]

    def post(self, request):
        serializer = CustomerLogoutSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        try:
            refresh = RefreshToken(serializer.validated_data['refresh'])
            user_id = refresh[api_settings.USER_ID_CLAIM]
            user = get_user_model()._default_manager.filter(
                **{api_settings.USER_ID_FIELD: user_id},
                is_active=True,
            ).first()
        except (KeyError, TokenError, TypeError, ValueError):
            return Response(status=status.HTTP_204_NO_CONTENT)

        if user and password_version_matches(refresh, user):
            refresh.blacklist()
        return Response(status=status.HTTP_204_NO_CONTENT)
