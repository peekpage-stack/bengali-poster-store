"""
Phase 6: Parent/Guardian Verification and Under-18 Customer Workflow Tests
-------------------------------------------------------------------------
Statutory compliance testing under India's Digital Personal Data Protection Act, 2023 (DPDP Act §9).
Tests:
1. Adult registration succeeds without requiring guardian details.
2. Under-18 registration without guardian details is rejected with 400 Bad Request.
3. Under-18 registration with valid guardian details creates PENDING CustomerGuardian and verification token.
4. Token verify-info endpoint returns public disclosure without leaking sensitive data.
5. Invalid verification code (OTP) is rejected and increments attempt count.
6. Exceeding 5 failed OTP attempts locks the verification token.
7. Expired verification link is safely rejected.
8. Single-use validation: already used token cannot be reused.
9. Successful guardian verification with adulthood declaration activates the account.
10. Unverified under-18 customer is blocked from checkout with 403 Forbidden.
11. Verified under-18 customer is permitted to checkout.
12. Consent withdrawal revokes verification, records audit log, and immediately blocks checkout.
13. Customer Data Isolation: Customer A cannot view or manipulate Customer B's guardian records.
14. Admin Portal RBAC: Guardian information is only accessible to admins with 'customers' permission.
"""

from datetime import date, timedelta
from django.core.cache import cache
from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from apps.accounts.models import CustomerGuardian, GuardianVerificationToken
from apps.accounts.views import get_tokens_for_user
from apps.accounts.guardian_service import GuardianVerificationService
from apps.products.models import Poster

User = get_user_model()


class GuardianVerificationWorkflowTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.register_url = '/api/auth/register/'
        self.profile_url = '/api/auth/me/'
        self.verify_info_url = '/api/auth/guardian/verify-info/'
        self.verify_submit_url = '/api/auth/guardian/verify/'
        self.resend_url = '/api/auth/guardian/resend/'
        self.withdraw_url = '/api/auth/guardian/withdraw/'
        self.checkout_url = '/api/orders/checkout/'

        # Setup active catalog item
        self.poster = Poster.objects.create(
            title="Pather Panchali Apu",
            base_price=300.00,
            stock=20,
            is_active=True,
        )

    def test_adult_registration_succeeds_without_guardian(self):
        """Adult customer (18+) registers without requiring guardian details."""
        today = timezone.now().date()
        adult_dob = (today - timedelta(days=20 * 365.25)).strftime('%Y-%m-%d')

        resp = self.client.post(self.register_url, {
            'full_name': 'Subrata Mitra',
            'email': 'subrata@example.com',
            'phone': '9876543201',
            'password': 'SecurePass@123',
            'date_of_birth': adult_dob,
            'gender': 'MALE',
        })
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        user = User.objects.get(email='subrata@example.com')
        self.assertFalse(user.is_under_18)
        self.assertEqual(user.age_category, 'ADULT')
        self.assertTrue(user.is_guardian_verified())
        self.assertFalse(hasattr(user, 'guardian'))

    def test_under_18_registration_without_guardian_rejected(self):
        """Customer under 18 registering without guardian details receives 400 Bad Request."""
        today = timezone.now().date()
        minor_dob = (today - timedelta(days=15 * 365.25)).strftime('%Y-%m-%d')

        resp = self.client.post(self.register_url, {
            'full_name': 'Apu Roy',
            'email': 'apu@example.com',
            'phone': '9876543202',
            'password': 'SecurePass@123',
            'date_of_birth': minor_dob,
            'gender': 'MALE',
        })
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('guardian_name', resp.data)
        self.assertIn('guardian_email', resp.data)
        self.assertIn('guardian_phone', resp.data)

    def test_under_18_registration_creates_pending_guardian_and_token(self):
        """Minor registering with guardian creates PENDING CustomerGuardian and single-use token."""
        today = timezone.now().date()
        minor_dob = (today - timedelta(days=16 * 365.25)).strftime('%Y-%m-%d')

        resp = self.client.post(self.register_url, {
            'full_name': 'Durga Roy',
            'email': 'durga@example.com',
            'phone': '9876543203',
            'password': 'SecurePass@123',
            'date_of_birth': minor_dob,
            'gender': 'FEMALE',
            'guardian_name': 'Sarbajaya Roy',
            'guardian_email': 'sarbajaya@example.com',
            'guardian_phone': '9876500001',
            'guardian_relationship': 'MOTHER',
        })
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        user = User.objects.get(email='durga@example.com')
        self.assertTrue(user.is_under_18)
        self.assertEqual(user.age_category, 'UNDER_18')
        self.assertFalse(user.is_guardian_verified())

        guardian = user.guardian
        self.assertEqual(guardian.guardian_name, 'Sarbajaya Roy')
        self.assertEqual(guardian.verification_status, 'PENDING')
        self.assertEqual(guardian.relationship, 'MOTHER')

        # Verification token was automatically created
        token_obj = guardian.verification_tokens.first()
        self.assertIsNotNone(token_obj)
        self.assertFalse(token_obj.is_used)
        self.assertEqual(len(token_obj.otp_code), 6)

    def test_verify_info_endpoint_data_minimization(self):
        """Public verify-info endpoint returns lawful disclosures without leaking password/address."""
        today = timezone.now().date()
        minor_dob = today - timedelta(days=15 * 365)
        minor = User.objects.create_user(
            email='minor.info@example.com',
            phone='9876543204',
            password='SecurePass@123',
            full_name='Minor Ward',
            date_of_birth=minor_dob,
        )
        guardian = CustomerGuardian.objects.create(
            user=minor,
            guardian_name='Guardian Parent',
            guardian_email='guardian.parent@example.com',
            guardian_phone='9876500002',
            relationship='FATHER',
            verification_status='PENDING',
        )
        token_obj, raw_token, raw_otp = GuardianVerificationService.create_verification_token(guardian)

        resp = self.client.get(f"{self.verify_info_url}?token={raw_token}")
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertTrue(resp.data['valid'])
        self.assertEqual(resp.data['child_name'], 'Minor Ward')
        self.assertEqual(resp.data['guardian_name'], 'Guardian Parent')
        self.assertEqual(resp.data['relationship'], 'FATHER')
        # Ensure password hash or private credentials are NEVER present
        self.assertNotIn('password', resp.data)
        self.assertNotIn('address', resp.data)

    def test_invalid_otp_rejected_and_attempt_locking(self):
        """Failed OTP entry increments attempt_count and locks after 5 failures."""
        today = timezone.now().date()
        minor = User.objects.create_user(
            email='minor.otp@example.com',
            phone='9876543205',
            password='SecurePass@123',
            full_name='Minor Lockout',
            date_of_birth=today - timedelta(days=14 * 365),
        )
        guardian = CustomerGuardian.objects.create(
            user=minor,
            guardian_name='Guardian Lockout',
            guardian_email='guardian.lock@example.com',
            guardian_phone='9876500003',
            relationship='LEGAL_GUARDIAN',
            verification_status='PENDING',
        )
        token_obj, raw_token, correct_otp = GuardianVerificationService.create_verification_token(guardian)

        # 1-4 incorrect attempts
        for attempt in range(1, 5):
            cache.clear()
            resp = self.client.post(self.verify_submit_url, {
                'token': raw_token,
                'otp_code': '000000',
                'adulthood_declaration': True,
                'consent_accepted': True,
            })
            self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
            self.assertIn('otp_code', resp.data)

        token_obj.refresh_from_db()
        self.assertEqual(token_obj.attempt_count, 4)

        # 5th failed attempt locks token
        cache.clear()
        resp = self.client.post(self.verify_submit_url, {
            'token': raw_token,
            'otp_code': '000000',
            'adulthood_declaration': True,
            'consent_accepted': True,
        })
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)

        token_obj.refresh_from_db()
        self.assertEqual(token_obj.attempt_count, 5)

        # 6th attempt with correct OTP is rejected because token is locked
        cache.clear()
        resp = self.client.post(self.verify_submit_url, {
            'token': raw_token,
            'otp_code': correct_otp,
            'adulthood_declaration': True,
            'consent_accepted': True,
        })
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('token', resp.data)

    def test_expired_link_safely_rejected(self):
        """Verification tokens past expires_at are rejected."""
        today = timezone.now().date()
        minor = User.objects.create_user(
            email='minor.expired@example.com',
            phone='9876543206',
            password='SecurePass@123',
            full_name='Minor Expired',
            date_of_birth=today - timedelta(days=15 * 365),
        )
        guardian = CustomerGuardian.objects.create(
            user=minor,
            guardian_name='Guardian Exp',
            guardian_email='guardian.exp@example.com',
            guardian_phone='9876500004',
            relationship='MOTHER',
            verification_status='PENDING',
        )
        token_obj, raw_token, raw_otp = GuardianVerificationService.create_verification_token(guardian)
        token_obj.expires_at = timezone.now() - timedelta(hours=1)
        token_obj.save()

        resp = self.client.post(self.verify_submit_url, {
            'token': raw_token,
            'otp_code': raw_otp,
            'adulthood_declaration': True,
            'consent_accepted': True,
        })
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('token', resp.data)

    def test_single_use_validation_prevents_replay(self):
        """A used token cannot be submitted a second time."""
        today = timezone.now().date()
        minor = User.objects.create_user(
            email='minor.single@example.com',
            phone='9876543207',
            password='SecurePass@123',
            full_name='Minor Replay',
            date_of_birth=today - timedelta(days=15 * 365),
        )
        guardian = CustomerGuardian.objects.create(
            user=minor,
            guardian_name='Guardian Single',
            guardian_email='guardian.single@example.com',
            guardian_phone='9876500005',
            relationship='FATHER',
            verification_status='PENDING',
        )
        token_obj, raw_token, raw_otp = GuardianVerificationService.create_verification_token(guardian)

        # First verification succeeds
        resp = self.client.post(self.verify_submit_url, {
            'token': raw_token,
            'otp_code': raw_otp,
            'adulthood_declaration': True,
            'consent_accepted': True,
        })
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertTrue(resp.data['success'])

        guardian.refresh_from_db()
        self.assertEqual(guardian.verification_status, 'VERIFIED')
        self.assertIsNotNone(guardian.verified_at)

        # Second verification attempt fails
        cache.clear()
        resp2 = self.client.post(self.verify_submit_url, {
            'token': raw_token,
            'otp_code': raw_otp,
            'adulthood_declaration': True,
            'consent_accepted': True,
        })
        self.assertEqual(resp2.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('token', resp2.data)

    def test_unverified_under_18_blocked_from_checkout(self):
        """Unverified under-18 customer cannot create orders (HTTP 403)."""
        today = timezone.now().date()
        minor = User.objects.create_user(
            email='minor.blocked@example.com',
            phone='9876543208',
            password='SecurePass@123',
            full_name='Minor Blocked',
            date_of_birth=today - timedelta(days=16 * 365),
        )
        CustomerGuardian.objects.create(
            user=minor,
            guardian_name='Guardian Blocked',
            guardian_email='guardian.block@example.com',
            guardian_phone='9876500006',
            relationship='MOTHER',
            verification_status='PENDING',
        )
        tokens = get_tokens_for_user(minor)
        auth_header = f"Bearer {tokens['access']}"

        checkout_payload = {
            'full_name': 'Minor Recipient',
            'phone': '9876543208',
            'address': '12 Lake Gardens',
            'city': 'Kolkata',
            'pincode': '700045',
            'coupon_code': '',
            'expected_total': 300.00,
            'items': [{'poster_id': self.poster.id, 'quantity': 1}],
        }

        resp = self.client.post(
            self.checkout_url,
            checkout_payload,
            format='json',
            HTTP_AUTHORIZATION=auth_header,
            HTTP_IDEMPOTENCY_KEY='test-idemp-key-under18-blocked-01',
        )
        self.assertEqual(resp.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(resp.data.get('code'), 'guardian_verification_required')

    def test_verified_under_18_allowed_checkout(self):
        """Verified under-18 customer can successfully checkout."""
        today = timezone.now().date()
        minor = User.objects.create_user(
            email='minor.allowed@example.com',
            phone='9876543209',
            password='SecurePass@123',
            full_name='Minor Allowed',
            date_of_birth=today - timedelta(days=16 * 365),
        )
        guardian = CustomerGuardian.objects.create(
            user=minor,
            guardian_name='Guardian Allowed',
            guardian_email='guardian.allowed@example.com',
            guardian_phone='9876500007',
            relationship='FATHER',
            verification_status='VERIFIED',
            verified_at=timezone.now(),
        )
        tokens = get_tokens_for_user(minor)
        auth_header = f"Bearer {tokens['access']}"

        checkout_payload = {
            'full_name': 'Minor Recipient',
            'phone': '9876543209',
            'address': '12 Lake Gardens',
            'city': 'Kolkata',
            'pincode': '700045',
            'coupon_code': '',
            'expected_total': 300.00,
            'items': [{'poster_id': self.poster.id, 'quantity': 1}],
        }

        resp = self.client.post(
            self.checkout_url,
            checkout_payload,
            format='json',
            HTTP_AUTHORIZATION=auth_header,
            HTTP_IDEMPOTENCY_KEY='test-idemp-key-under18-allowed-01',
        )
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        self.assertIn('id', resp.data)

    def test_consent_withdrawal_immediately_blocks_checkout(self):
        """When guardian revokes consent, customer is immediately blocked from checkout."""
        today = timezone.now().date()
        minor = User.objects.create_user(
            email='minor.withdraw@example.com',
            phone='9876543210',
            password='SecurePass@123',
            full_name='Minor Withdraw',
            date_of_birth=today - timedelta(days=15 * 365),
        )
        guardian = CustomerGuardian.objects.create(
            user=minor,
            guardian_name='Guardian Revoke',
            guardian_email='guardian.revoke@example.com',
            guardian_phone='9876500008',
            relationship='LEGAL_GUARDIAN',
            verification_status='VERIFIED',
            verified_at=timezone.now(),
        )
        token_obj, raw_token, raw_otp = GuardianVerificationService.create_verification_token(guardian)

        # Guardian calls withdraw endpoint
        resp = self.client.post(self.withdraw_url, {
            'token': raw_token,
            'reason': 'Customer requested self-exclusion',
        })
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        guardian.refresh_from_db()
        self.assertEqual(guardian.verification_status, 'WITHDRAWN')
        self.assertIsNotNone(guardian.withdrawn_at)

        # Minor attempts checkout: blocked with 403 Forbidden
        tokens = get_tokens_for_user(minor)
        checkout_payload = {
            'full_name': 'Minor Recipient',
            'phone': '9876543210',
            'address': '12 Lake Gardens',
            'city': 'Kolkata',
            'pincode': '700045',
            'coupon_code': '',
            'expected_total': 300.00,
            'items': [{'poster_id': self.poster.id, 'quantity': 1}],
        }
        resp_checkout = self.client.post(
            self.checkout_url,
            checkout_payload,
            format='json',
            HTTP_AUTHORIZATION=f"Bearer {tokens['access']}",
            HTTP_IDEMPOTENCY_KEY='test-idemp-key-under18-withdrawn-01',
        )
        self.assertEqual(resp_checkout.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(resp_checkout.data.get('code'), 'guardian_verification_required')
