import time
from contextlib import redirect_stdout
from io import StringIO

from django.contrib.auth.tokens import default_token_generator
from django.core.cache import cache
from django.core import mail
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
from rest_framework.exceptions import AuthenticationFailed
from rest_framework_simplejwt.exceptions import InvalidToken
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.accounts.token_security import (
    PasswordVersionJWTAuthentication,
    PasswordVersionTokenRefreshSerializer,
)
from apps.accounts.views import get_tokens_for_user


@override_settings(
    EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
    DEFAULT_FROM_EMAIL='no-reply@example.test',
    PASSWORD_RESET_TIMEOUT=1800,
    CUSTOMER_FRONTEND_URL='http://localhost:5173',
)
class PasswordResetTests(TestCase):
    def setUp(self):
        cache.clear()
        if hasattr(mail, 'outbox'):
            mail.outbox.clear()
        self.client = APIClient()
        self.user = User.objects.create_user(
            email='customer@example.com',
            password='old-pass-123',
            full_name='PeekPage Customer',
        )

    def wait_for_email(self, count=1):
        deadline = time.monotonic() + 2
        while len(getattr(mail, 'outbox', [])) < count and time.monotonic() < deadline:
            time.sleep(0.01)

    def test_request_response_does_not_disclose_account_existence(self):
        registered = self.client.post(
            reverse('customer_password_reset'),
            {'email': 'CUSTOMER@example.com'},
            format='json',
        )
        unknown = self.client.post(
            reverse('customer_password_reset'),
            {'email': 'nobody@example.com'},
            format='json',
        )

        self.assertEqual(registered.status_code, 200)
        self.assertEqual(registered.data, unknown.data)
        self.wait_for_email()
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn(
            '/reset-password/',
            mail.outbox[0].body,
        )
        self.assertIn('30 minutes', mail.outbox[0].body)

    def test_console_backend_prints_reset_email(self):
        output = StringIO()
        with override_settings(
            DEBUG=True,
            EMAIL_BACKEND='django.core.mail.backends.console.EmailBackend',
        ), redirect_stdout(output):
            response = self.client.post(
                reverse('customer_password_reset'),
                {'email': 'customer@example.com'},
                format='json',
            )

        self.assertEqual(response.status_code, 200)
        self.assertIn('Reset your PeekPage password', output.getvalue())
        self.assertIn('/reset-password/', output.getvalue())

    def test_smtp_mode_queues_delivery_outside_the_request(self):
        with override_settings(DEBUG=False):
            response = self.client.post(
                reverse('customer_password_reset'),
                {'email': 'customer@example.com'},
                format='json',
            )

        self.assertEqual(response.status_code, 200)
        self.wait_for_email()
        self.assertEqual(len(mail.outbox), 1)

    def test_password_reset_invalidates_link_and_existing_jwts(self):
        tokens = get_tokens_for_user(self.user)
        uid = urlsafe_base64_encode(force_bytes(self.user.pk))
        token = default_token_generator.make_token(self.user)

        response = self.client.post(
            reverse('customer_password_reset_confirm'),
            {
                'uid': uid,
                'token': token,
                'new_password': 'new-pass-456',
                'confirm_password': 'new-pass-456',
            },
            format='json',
        )

        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password('new-pass-456'))
        self.assertNotEqual(self.user.password, 'new-pass-456')
        old_login = self.client.post(
            reverse('customer_login'),
            {'identifier': self.user.email, 'password': 'old-pass-123'},
            format='json',
        )
        new_login = self.client.post(
            reverse('customer_login'),
            {'identifier': self.user.email, 'password': 'new-pass-456'},
            format='json',
        )
        self.assertEqual(old_login.status_code, 401)
        self.assertEqual(new_login.status_code, 200)

        authentication = PasswordVersionJWTAuthentication()
        old_access = authentication.get_validated_token(tokens['access'])
        with self.assertRaises(AuthenticationFailed):
            authentication.get_user(old_access)
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {tokens["access"]}')
        login_with_revoked_session = self.client.post(
            reverse('customer_login'),
            {'identifier': self.user.email, 'password': 'new-pass-456'},
            format='json',
        )
        self.assertEqual(login_with_revoked_session.status_code, 200)
        self.client.credentials()

        refresh_serializer = PasswordVersionTokenRefreshSerializer(
            data={'refresh': tokens['refresh']}
        )
        with self.assertRaises(InvalidToken):
            refresh_serializer.is_valid(raise_exception=True)

        replay = self.client.post(
            reverse('customer_password_reset_confirm'),
            {
                'uid': uid,
                'token': token,
                'new_password': 'another-pass-789',
                'confirm_password': 'another-pass-789',
            },
            format='json',
        )
        self.assertEqual(replay.status_code, 400)
        self.assertTrue(self.user.check_password('new-pass-456'))

    def test_malformed_user_identifier_is_rejected(self):
        response = self.client.post(
            reverse('customer_password_reset_confirm'),
            {
                'uid': urlsafe_base64_encode(b'not-a-database-id'),
                'token': 'invalid-token',
                'new_password': 'new-pass-456',
                'confirm_password': 'new-pass-456',
            },
            format='json',
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            response.data['detail'],
            'This password reset link is invalid or has expired.',
        )

    def test_expired_password_reset_token_is_rejected(self):
        uid = urlsafe_base64_encode(force_bytes(self.user.pk))
        token = default_token_generator.make_token(self.user)
        with override_settings(PASSWORD_RESET_TIMEOUT=-1):
            response = self.client.post(
                reverse('customer_password_reset_confirm'),
                {
                    'uid': uid,
                    'token': token,
                    'new_password': 'new-pass-456',
                    'confirm_password': 'new-pass-456',
                },
                format='json',
            )

        self.assertEqual(response.status_code, 400)
        self.assertTrue(self.user.check_password('old-pass-123'))
