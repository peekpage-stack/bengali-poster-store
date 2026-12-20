import json
from types import SimpleNamespace
from unittest.mock import Mock, patch

from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from apps.accounts.captcha import (
    CaptchaVerificationError,
    verify_customer_captcha,
)


class CustomerCaptchaVerificationTests(TestCase):
    def setUp(self):
        self.client = APIClient()

    def request(self, data):
        return SimpleNamespace(data=data)

    @override_settings(APP_ENV='development', RECAPTCHA_SECRET_KEY='')
    def test_local_development_without_provider_secret_is_explicitly_skipped(self):
        verify_customer_captcha(self.request({}))

    @override_settings(
        APP_ENV='production',
        RECAPTCHA_SECRET_KEY='test-secret',
        CUSTOMER_FRONTEND_URL='https://shop.example.test',
    )
    @patch('apps.accounts.captcha.urlopen')
    def test_valid_v2_response_requires_success_and_expected_hostname(self, urlopen):
        provider_response = Mock()
        provider_response.read.return_value = json.dumps({
            'success': True,
            'hostname': 'shop.example.test',
        }).encode()
        urlopen.return_value.__enter__.return_value = provider_response

        verify_customer_captcha(self.request({'captcha': 'provider-token'}))

        request = urlopen.call_args.args[0]
        self.assertEqual(request.full_url, 'https://www.google.com/recaptcha/api/siteverify')
        self.assertIn(b'secret=test-secret', request.data)
        self.assertIn(b'response=provider-token', request.data)

    @override_settings(
        APP_ENV='production',
        RECAPTCHA_SECRET_KEY='test-secret',
        CUSTOMER_FRONTEND_URL='https://shop.example.test',
    )
    @patch('apps.accounts.captcha.urlopen')
    def test_expired_or_replayed_token_is_rejected(self, urlopen):
        provider_response = Mock()
        provider_response.read.return_value = json.dumps({
            'success': False,
            'error-codes': ['timeout-or-duplicate'],
        }).encode()
        urlopen.return_value.__enter__.return_value = provider_response

        with self.assertRaises(CaptchaVerificationError) as error:
            verify_customer_captcha(self.request({'captcha': 'replayed-token'}))

        self.assertEqual(error.exception.code, 'captcha_invalid')

    @override_settings(
        APP_ENV='production',
        RECAPTCHA_SECRET_KEY='test-secret',
        CUSTOMER_FRONTEND_URL='https://shop.example.test',
    )
    @patch('apps.accounts.captcha.urlopen')
    def test_valid_token_for_another_hostname_is_rejected(self, urlopen):
        provider_response = Mock()
        provider_response.read.return_value = json.dumps({
            'success': True,
            'hostname': 'attacker.example.test',
        }).encode()
        urlopen.return_value.__enter__.return_value = provider_response

        with self.assertRaises(CaptchaVerificationError) as error:
            verify_customer_captcha(self.request({'captcha': 'token'}))

        self.assertEqual(error.exception.code, 'captcha_invalid')

    @override_settings(APP_ENV='production', RECAPTCHA_SECRET_KEY='')
    def test_missing_token_and_missing_secret_fail_closed(self):
        with self.assertRaises(CaptchaVerificationError) as missing_token:
            verify_customer_captcha(self.request({}))
        self.assertEqual(missing_token.exception.code, 'captcha_required')

        with self.assertRaises(CaptchaVerificationError) as missing_secret:
            verify_customer_captcha(self.request({'captcha': 'token'}))
        self.assertEqual(missing_secret.exception.code, 'captcha_unavailable')
        self.assertNotIn('test-secret', missing_secret.exception.detail)

    @override_settings(
        APP_ENV='production',
        RECAPTCHA_SECRET_KEY='test-secret',
        CUSTOMER_FRONTEND_URL='https://shop.example.test',
    )
    @patch('apps.accounts.captcha.urlopen', side_effect=TimeoutError)
    def test_provider_timeout_fails_closed(self, _urlopen):
        with self.assertRaises(CaptchaVerificationError) as error:
            verify_customer_captcha(self.request({'captcha': 'token'}))
        self.assertEqual(error.exception.code, 'captcha_unavailable')
        self.assertEqual(error.exception.status_code, 503)


class CustomerCaptchaEndpointTests(TestCase):
    @override_settings(APP_ENV='production', RECAPTCHA_SECRET_KEY='')
    def test_login_registration_and_password_reset_reject_missing_captcha(self):
        client = APIClient()
        requests = (
            ('/api/auth/login/', {'identifier': 'customer@example.test', 'password': 'password'}),
            ('/api/auth/register/', {
                'full_name': 'Customer',
                'email': 'new-customer@example.test',
                'password': 'StrongPassword@123',
            }),
            ('/api/auth/password-reset/', {'email': 'customer@example.test'}),
            ('/api/auth/password-reset-confirm/', {
                'uid': '1',
                'token': 'invalid',
                'new_password': 'StrongPassword@123',
                'confirm_password': 'StrongPassword@123',
            }),
        )

        for path, payload in requests:
            with self.subTest(path=path):
                response = client.post(path, payload, format='json')
                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.data['code'], 'captcha_required')
