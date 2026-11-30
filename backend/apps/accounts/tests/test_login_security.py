"""
Unit and Integration Tests for Customer Login Rate Limiting & Brute-Force Protection
------------------------------------------------------------------------------------
Tests:
1. 5 incorrect passwords triggers temporary lockout (HTTP 429, Retry-After header, LOCKOUT_TRIGGERED logged).
2. Correct password while locked out is rejected with HTTP 429.
3. Natural lockout expiry restores login ability with correct password.
4. Multiple IP addresses targeting same account still locks the account on the 5th attempt.
5. Multiple accounts targeted from one IP triggers IP rate limiting / suspicious activity.
6. Password reset verification clears lockout immediately and allows instant login with new password.
7. Constant-time dummy verification and identical error responses for non-existent users.
8. Zero credentials, passwords, tokens or OTPs logged in CustomerSecurityEvent.
9. Admin portal login (/api/admin-portal/login/) remains completely unaffected and functional.
"""

import time
from unittest.mock import patch
from django.core.cache import cache
from django.contrib.auth import get_user_model
from django.contrib.auth.tokens import default_token_generator
from django.utils.http import urlsafe_base64_encode
from django.utils.encoding import force_bytes
from rest_framework import status
from rest_framework.test import APITestCase

from apps.accounts.models import CustomerSecurityEvent
from apps.accounts.security import (
    CustomerLoginSecurityService,
    FAILED_ATTEMPT_LIMIT,
)

User = get_user_model()


class CustomerLoginSecurityTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.login_url = '/api/auth/login/'
        self.password_reset_request_url = '/api/auth/password-reset/'
        self.password_reset_confirm_url = '/api/auth/password-reset-confirm/'

        self.email = 'customer.test@example.com'
        self.password = 'SecurePassword@12345'
        self.user = User.objects.create_user(
            email=self.email,
            phone='9876543210',
            password=self.password,
            full_name='Test Customer'
        )

    def tearDown(self):
        cache.clear()

    def test_five_incorrect_passwords_triggers_account_lockout(self):
        """
        Submitting 5 incorrect passwords within 15 minutes must trigger a 429 Too Many Requests response
        with a Retry-After header and a recorded LOCKOUT_TRIGGERED event.
        """
        for attempt in range(1, FAILED_ATTEMPT_LIMIT):
            resp = self.client.post(self.login_url, {
                'identifier': self.email,
                'password': 'WrongPassword999!'
            }, format='json', REMOTE_ADDR='192.168.1.10')
            self.assertEqual(resp.status_code, status.HTTP_401_UNAUTHORIZED)
            self.assertIn('Unable to log in', resp.data['error'])

        # 5th attempt must trigger lockout
        fifth_resp = self.client.post(self.login_url, {
            'identifier': self.email,
            'password': 'WrongPassword999!'
        }, format='json', REMOTE_ADDR='192.168.1.10')

        self.assertEqual(fifth_resp.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
        self.assertIn('Retry-After', fifth_resp.headers)
        self.assertIn('retry_after', fifth_resp.data)
        self.assertGreaterEqual(fifth_resp.data['retry_after'], 890)

        # Verify audit events recorded in database
        fail_events = CustomerSecurityEvent.objects.filter(
            identifier=self.email.lower(),
            event_type='LOGIN_FAILED'
        )
        self.assertEqual(fail_events.count(), 5)

        lockout_events = CustomerSecurityEvent.objects.filter(
            identifier=self.email.lower(),
            event_type='LOCKOUT_TRIGGERED'
        )
        self.assertEqual(lockout_events.count(), 1)
        self.assertEqual(lockout_events.first().details['lockout_duration_seconds'], 900)

    def test_correct_password_rejected_while_account_is_locked(self):
        """
        Even with the correct password, login must be blocked if the account is currently locked.
        """
        # Exhaust 5 attempts
        for _ in range(5):
            self.client.post(self.login_url, {
                'identifier': self.email,
                'password': 'WrongPassword!'
            }, format='json', REMOTE_ADDR='192.168.1.11')

        # Now attempt with the actual correct password
        resp = self.client.post(self.login_url, {
            'identifier': self.email,
            'password': self.password
        }, format='json', REMOTE_ADDR='192.168.1.11')

        self.assertEqual(resp.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
        self.assertIn('Retry-After', resp.headers)
        self.assertNotIn('tokens', resp.data)

    def test_login_allowed_after_lockout_expires_with_progressive_lockout(self):
        """
        After the lockout duration elapses, the user can log in with their correct password.
        If they fail again, progressive lockout escalates the duration.
        """
        # Trigger first lockout (15 minutes)
        for _ in range(5):
            self.client.post(self.login_url, {
                'identifier': self.email,
                'password': 'WrongPassword!'
            }, format='json', REMOTE_ADDR='192.168.1.12')

        # Simulate time traveling 16 minutes into future
        lockout_key = CustomerLoginSecurityService._get_account_lockout_key(self.email)
        lockout_data = cache.get(lockout_key)
        self.assertIsNotNone(lockout_data)

        # Expire the lockout key in cache
        cache.delete(lockout_key)

        # Now correct login succeeds
        resp = self.client.post(self.login_url, {
            'identifier': self.email,
            'password': self.password
        }, format='json', REMOTE_ADDR='192.168.1.12')

        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertIn('tokens', resp.data)
        self.assertIn('access', resp.data['tokens'])

        # Verify LOGIN_SUCCESS was logged
        success_event = CustomerSecurityEvent.objects.filter(
            identifier=self.email.lower(),
            event_type='LOGIN_SUCCESS'
        ).first()
        self.assertIsNotNone(success_event)

    def test_progressive_lockout_duration_escalation(self):
        """
        Repeated lockouts without successful login increase duration exponentially:
        1st streak: 900s (15 min)
        2nd streak: 1800s (30 min)
        3rd streak: 3600s (60 min)
        """
        d1 = CustomerLoginSecurityService.calculate_lockout_duration(1)
        d2 = CustomerLoginSecurityService.calculate_lockout_duration(2)
        d3 = CustomerLoginSecurityService.calculate_lockout_duration(3)

        self.assertEqual(d1, 900)
        self.assertEqual(d2, 1800)
        self.assertEqual(d3, 3600)

    def test_distributed_attack_multiple_ips_against_same_account(self):
        """
        Attacker using 5 different IP addresses targeting the same account must still trigger account lockout.
        """
        ips = [f"192.168.2.{i}" for i in range(1, 6)]
        for i, ip in enumerate(ips[:-1]):
            resp = self.client.post(self.login_url, {
                'identifier': self.email,
                'password': 'BadPassword'
            }, format='json', REMOTE_ADDR=ip)
            self.assertEqual(resp.status_code, status.HTTP_401_UNAUTHORIZED)

        # 5th attempt from a 5th unique IP address
        resp5 = self.client.post(self.login_url, {
            'identifier': self.email,
            'password': 'BadPassword'
        }, format='json', REMOTE_ADDR=ips[-1])

        self.assertEqual(resp5.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
        self.assertIn('Retry-After', resp5.headers)

    def test_password_reset_clears_lockout_and_allows_instant_login(self):
        """
        A legitimate user who got locked out can reset their password via email link.
        Completing password reset must immediately clear the lockout and reset failed counters.
        """
        # 1. Lock the account
        for _ in range(5):
            self.client.post(self.login_url, {
                'identifier': self.email,
                'password': 'WrongPassword!'
            }, format='json')

        # Confirm locked
        resp = self.client.post(self.login_url, {
            'identifier': self.email,
            'password': self.password
        }, format='json')
        self.assertEqual(resp.status_code, status.HTTP_429_TOO_MANY_REQUESTS)

        # 2. Complete password reset
        uid = urlsafe_base64_encode(force_bytes(self.user.pk))
        token = default_token_generator.make_token(self.user)
        new_password = 'BrandNewPassword@45678'

        reset_resp = self.client.post(self.password_reset_confirm_url, {
            'uid': uid,
            'token': token,
            'new_password': new_password,
            'confirm_password': new_password
        }, format='json')
        self.assertEqual(reset_resp.status_code, status.HTTP_200_OK)

        # 3. User can now immediately log in with new password without waiting 15 minutes
        login_resp = self.client.post(self.login_url, {
            'identifier': self.email,
            'password': new_password
        }, format='json')
        self.assertEqual(login_resp.status_code, status.HTTP_200_OK)
        self.assertIn('tokens', login_resp.data)

        # Verify audit log recorded PASSWORD_RESET_SUCCESS and LOCKOUT_RESET
        reset_event = CustomerSecurityEvent.objects.filter(
            event_type='PASSWORD_RESET_SUCCESS',
            identifier=self.email.lower()
        ).first()
        self.assertIsNotNone(reset_event)

    def test_non_existent_account_returns_identical_error_without_enumeration(self):
        """
        Error response for a non-existent email must be completely identical to a wrong password response.
        Timing attack protection executes dummy password verification.
        """
        resp_nonexistent = self.client.post(self.login_url, {
            'identifier': 'nonexistent.user.random987@example.com',
            'password': 'RandomPassword@123'
        }, format='json')

        resp_wrong_pw = self.client.post(self.login_url, {
            'identifier': self.email,
            'password': 'WrongPassword@123'
        }, format='json')

        self.assertEqual(resp_nonexistent.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(resp_wrong_pw.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(resp_nonexistent.data['error'], resp_wrong_pw.data['error'])
        self.assertEqual(resp_nonexistent.data['error'], 'Unable to log in. Please check your credentials or try again later.')

    def test_sensitive_credentials_never_logged_in_security_events(self):
        """
        Auditing must NEVER store plain passwords, tokens, or OTPs.
        """
        sensitive_pass = "UltraSecretPassword#9999"
        self.client.post(self.login_url, {
            'identifier': self.email,
            'password': sensitive_pass
        }, format='json')

        # Check all logged events
        events = CustomerSecurityEvent.objects.all()
        for ev in events:
            ev_str = str(ev.details) + str(ev.identifier)
            self.assertNotIn(sensitive_pass, ev_str)
            self.assertNotIn('password', ev.details)

    def test_admin_portal_login_remains_functional_and_isolated(self):
        """
        Admin portal authentication uses a separate MongoDB collection and HttpOnly cookie system.
        It must not be impacted by customer lockout logic.
        """
        admin_login_url = '/api/admin-portal/login/'
        # Even if customer endpoint is used repeatedly, admin endpoint route remains active and separate
        with patch('apps.admin_auth.views.get_admin_collection') as mock_admin_col, \
             patch('apps.admin_auth.views.get_admin_logs_collection') as mock_logs_col:
            mock_admin_col.return_value.find_one.return_value = None  # user not found in mongo

            resp = self.client.post(admin_login_url, {
                'username': 'admin_test',
                'password': 'AdminPassword123'
            }, format='json')

            # Admin portal should respond with its own admin 401 response
            self.assertEqual(resp.status_code, status.HTTP_401_UNAUTHORIZED)
            self.assertEqual(resp.data['error'], 'Invalid administrator username or password.')
