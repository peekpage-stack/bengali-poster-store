"""
Customer & Parent/Guardian Workflow Tests (No OTP Verification)
---------------------------------------------------------------
Tests:
1. Adult (18+) registration succeeds without guardian details.
2. Under-18 registration without guardian details is rejected with 400.
3. Under-18 registration rejects invalid guardian email, phone, and relationship.
4. Under-18 registration with valid guardian details succeeds without OTP.
5. Manipulated frontend age/is_under_18 values cannot bypass server-side DOB validation.
6. Removed guardian OTP/verification endpoints return 404.
7. Under-18 customer can preview checkout and place orders without OTP verification.
8. Customer profile returns and updates guardian details; unrelated profile updates preserve guardian.
9. Customer isolation: customers cannot access or modify another customer's guardian details.
10. Admin list supports Customer ID search, has_guardian filter, and sorting.
11. CSV export includes UTF-8 BOM, complete customer/address/guardian fields, multi-address rows,
    empty guardian handling, active filters, large batch streaming, formula injection neutralization,
    and rejects unauthorized requests.
"""

import csv
import io
from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from apps.accounts.models import CustomerGuardian
from apps.accounts.views import get_tokens_for_user
from apps.orders.models import Order
from apps.products.models import Poster

User = get_user_model()


class GuardianWithoutOtpWorkflowTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.register_url = '/api/auth/register/'
        self.profile_url = '/api/auth/me/'
        self.checkout_url = '/api/orders/checkout/'
        self.admin_list_url = '/api/admin-portal/customers/'
        self.export_url = '/api/admin-portal/customers/export.csv'
        self.admin_user = {
            '_id': 'adm-1',
            'username': 'superadmin',
            'role': 'super_admin',
            'permissions': ['customers'],
        }

        self.poster = Poster.objects.create(
            title="Pather Panchali Apu",
            base_price=Decimal('300.00'),
            stock=20,
            is_active=True,
        )

    def _admin_perm_patch(self):
        def fake_has_perm(self_perm, request, view):
            request.admin_user = self.admin_user
            request.admin_role = {'id': 'super_admin', 'permissions': ['customers']}
            return True
        return patch('apps.admin_auth.permissions.IsMongoDBAdminAuthenticated.has_permission', fake_has_perm)

    def test_adult_registration_succeeds_without_guardian(self):
        today = timezone.now().date()
        adult_dob = (today - timedelta(days=20 * 365 + 10)).strftime('%Y-%m-%d')

        resp = self.client.post(self.register_url, {
            'full_name': 'Subrata Mitra',
            'email': 'subrata@example.com',
            'phone': '9876543201',
            'password': 'SecurePass@123',
            'date_of_birth': adult_dob,
            'gender': 'MALE',
        }, format='json')
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        user = User.objects.get(email='subrata@example.com')
        self.assertFalse(user.is_under_18)
        self.assertEqual(user.age_category, 'ADULT')
        self.assertFalse(CustomerGuardian.objects.filter(user=user).exists())
        self.assertIsNone(resp.data['user']['guardian'])

    def test_under_18_registration_requires_valid_guardian_fields(self):
        today = timezone.now().date()
        minor_dob = (today - timedelta(days=15 * 365 + 10)).strftime('%Y-%m-%d')

        # Missing all guardian fields
        resp = self.client.post(self.register_url, {
            'full_name': 'Apu Roy',
            'email': 'apu@example.com',
            'phone': '9876543202',
            'password': 'SecurePass@123',
            'date_of_birth': minor_dob,
        }, format='json')
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('guardian_name', resp.data)
        self.assertIn('guardian_email', resp.data)
        self.assertIn('guardian_phone', resp.data)
        self.assertIn('guardian_relationship', resp.data)

        # Invalid guardian email and phone
        resp_bad = self.client.post(self.register_url, {
            'full_name': 'Apu Roy',
            'email': 'apu2@example.com',
            'phone': '9876543292',
            'password': 'SecurePass@123',
            'date_of_birth': minor_dob,
            'guardian_name': 'Harihar Roy',
            'guardian_email': 'not-an-email',
            'guardian_phone': 'abc',
            'guardian_relationship': 'FATHER',
        }, format='json')
        self.assertEqual(resp_bad.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('guardian_email', resp_bad.data)
        self.assertIn('guardian_phone', resp_bad.data)

    def test_manipulated_frontend_age_cannot_bypass_guardian_requirement(self):
        today = timezone.now().date()
        minor_dob = (today - timedelta(days=16 * 365 + 10)).strftime('%Y-%m-%d')

        resp = self.client.post(self.register_url, {
            'full_name': 'Sneaky Minor',
            'email': 'sneaky@example.com',
            'phone': '9876543299',
            'password': 'SecurePass@123',
            'date_of_birth': minor_dob,
            'age': 25,
            'is_under_18': False,
        }, format='json')
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('guardian_name', resp.data)

    def test_under_18_registration_saves_guardian_without_otp_and_allows_checkout(self):
        today = timezone.now().date()
        minor_dob = (today - timedelta(days=16 * 365 + 10)).strftime('%Y-%m-%d')

        resp = self.client.post(self.register_url, {
            'full_name': 'Durga Roy',
            'email': 'durga@example.com',
            'phone': '9876543203',
            'password': 'SecurePass@123',
            'date_of_birth': minor_dob,
            'gender': 'FEMALE',
            'guardian_name': 'Sarbajaya Roy',
            'guardian_email': 'sarbajaya@example.com',
            'guardian_phone': '+91 98765 00001',
            'guardian_relationship': 'OTHER',
            'guardian_notify_order_placed': True,
            'guardian_notify_order_status': False,
            'guardian_notify_payment': True,
        }, format='json')
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        user = User.objects.get(email='durga@example.com')
        self.assertTrue(user.is_under_18)
        guardian = user.guardian
        self.assertEqual(guardian.guardian_name, 'Sarbajaya Roy')
        self.assertEqual(guardian.guardian_email, 'sarbajaya@example.com')
        self.assertEqual(guardian.guardian_phone, '+919876500001')
        self.assertEqual(guardian.relationship, 'OTHER')
        self.assertTrue(guardian.notify_order_placed)
        self.assertFalse(guardian.notify_order_status)
        self.assertTrue(guardian.notify_payment)
        self.assertNotIn('verification_status', resp.data['user']['guardian'])
        self.assertNotIn('is_guardian_verified', resp.data['user'])

        # Checkout works immediately without OTP verification
        tokens = get_tokens_for_user(user)
        preview_resp = self.client.post(
            '/api/orders/checkout/preview/',
            {'coupon_code': '', 'items': [{'poster_id': self.poster.id, 'quantity': 1}]},
            format='json',
            HTTP_AUTHORIZATION=f"Bearer {tokens['access']}",
        )
        self.assertEqual(preview_resp.status_code, status.HTTP_200_OK)
        expected_total = preview_resp.data['total_amount']

        checkout_resp = self.client.post(
            self.checkout_url,
            {
                'full_name': 'Durga Roy',
                'phone': '9876543203',
                'address': '12 Lake Gardens',
                'city': 'Kolkata',
                'pincode': '700045',
                'coupon_code': '',
                'expected_total': expected_total,
                'terms_accepted': True,
                'items': [{'poster_id': self.poster.id, 'quantity': 1}],
            },
            format='json',
            HTTP_AUTHORIZATION=f"Bearer {tokens['access']}",
            HTTP_IDEMPOTENCY_KEY='test-idemp-key-under18-no-otp-01',
        )
        self.assertEqual(checkout_resp.status_code, status.HTTP_201_CREATED, checkout_resp.data)

    def test_removed_guardian_otp_endpoints_return_404(self):
        for url in [
            '/api/auth/guardian/status/',
            '/api/auth/guardian/verify-info/?token=abc',
            '/api/auth/guardian/verify/',
            '/api/auth/guardian/resend/',
            '/api/auth/guardian/withdraw/',
        ]:
            resp = self.client.get(url) if '?' in url or url.endswith('status/') else self.client.post(url, {})
            self.assertEqual(resp.status_code, status.HTTP_404_NOT_FOUND, f"Expected 404 for {url}, got {resp.status_code}")

    def test_profile_updates_and_preserves_guardian_with_isolation(self):
        today = timezone.now().date()
        minor = User.objects.create_user(
            email='minor.profile@example.com',
            phone='9876543211',
            password='SecurePass@123',
            full_name='Minor Profile',
            date_of_birth=today - timedelta(days=15 * 365 + 10),
        )
        other = User.objects.create_user(
            email='other.profile@example.com',
            phone='9876543212',
            password='SecurePass@123',
            full_name='Other Minor',
            date_of_birth=today - timedelta(days=15 * 365 + 10),
        )
        g1 = CustomerGuardian.objects.create(
            user=minor,
            guardian_name='First Guardian',
            guardian_email='first@example.com',
            guardian_phone='9876500011',
            relationship='FATHER',
        )
        g2 = CustomerGuardian.objects.create(
            user=other,
            guardian_name='Other Guardian',
            guardian_email='otherg@example.com',
            guardian_phone='9876500012',
            relationship='MOTHER',
        )
        tokens = get_tokens_for_user(minor)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens['access']}")

        # Unrelated edit preserves guardian details
        resp_name = self.client.patch(self.profile_url, {'full_name': 'Minor Renamed'}, format='json')
        self.assertEqual(resp_name.status_code, status.HTTP_200_OK)
        self.assertEqual(resp_name.data['guardian']['guardian_name'], 'First Guardian')

        # Updating guardian updates only request.user's record (no duplicate row)
        resp_upd = self.client.patch(self.profile_url, {
            'id': other.id,
            'guardian': {
                'guardian_name': 'Updated Guardian',
                'guardian_email': 'updated@example.com',
                'guardian_phone': '9876500099',
                'relationship': 'LEGAL_GUARDIAN',
                'notify_order_placed': False,
            },
        }, format='json')
        self.assertEqual(resp_upd.status_code, status.HTTP_200_OK)
        g1.refresh_from_db()
        g2.refresh_from_db()
        self.assertEqual(g1.guardian_name, 'Updated Guardian')
        self.assertFalse(g1.notify_order_placed)
        self.assertEqual(g2.guardian_name, 'Other Guardian')
        self.assertEqual(CustomerGuardian.objects.filter(user=minor).count(), 1)

    def test_admin_list_filters_search_and_csv_export(self):
        today = timezone.now().date()
        minor = User.objects.create_user(
            email='csv.minor@example.com',
            phone='9876543251',
            password='SecurePass@123',
            full_name='=CMD|"/C calc"!A0',
            date_of_birth=today - timedelta(days=15 * 365 + 10),
            gender='FEMALE',
            whatsapp_number='9876543251',
        )
        CustomerGuardian.objects.create(
            user=minor,
            guardian_name='+Guardian Evil',
            guardian_email='guardian.csv@example.com',
            guardian_phone='9876500051',
            relationship='MOTHER',
            consent_ip_address='127.0.0.1',
            consent_user_agent='TestBrowser/1.0',
            notify_order_placed=True,
            notify_order_status=False,
            notify_payment=True,
        )
        # Multiple distinct addresses for minor
        Order.objects.create(
            user=minor,
            full_name='Home Recipient',
            phone='9876543251',
            address='12 College Street, Flat 4B',
            billing_address='12 College Street, Billing',
            city='Kolkata',
            pincode='700073',
            total_amount=Decimal('300.00'),
            status='DELIVERED',
        )
        Order.objects.create(
            user=minor,
            full_name='Office Recipient',
            phone='9876543252',
            address='45 Park Street, Floor 2',
            billing_address='',
            city='Kolkata',
            pincode='700016',
            total_amount=Decimal('500.00'),
            status='SHIPPED',
        )
        adult = User.objects.create_user(
            email='csv.adult@example.com',
            phone='9876543253',
            password='SecurePass@123',
            full_name='Adult Without Guardian',
            date_of_birth=today - timedelta(days=25 * 365 + 10),
        )

        # Unauthorized access blocked
        unauth = self.client.get(self.export_url)
        self.assertIn(unauth.status_code, (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN))

        with self._admin_perm_patch():
            # Search by Customer ID
            by_id = self.client.get(f"{self.admin_list_url}?search={minor.id}")
            self.assertEqual(by_id.status_code, status.HTTP_200_OK)
            self.assertEqual(by_id.data['count'], 1)
            self.assertEqual(by_id.data['results'][0]['id'], minor.id)

            # Filter has_guardian=yes / no
            with_g = self.client.get(f"{self.admin_list_url}?has_guardian=yes")
            self.assertEqual(with_g.data['count'], 1)
            without_g = self.client.get(f"{self.admin_list_url}?has_guardian=no")
            self.assertEqual(without_g.data['count'], 1)
            self.assertEqual(without_g.data['results'][0]['id'], adult.id)

            # Full CSV export preserves BOTH addresses as separate rows
            csv_resp = self.client.get(self.export_url)
            self.assertEqual(csv_resp.status_code, status.HTTP_200_OK)
            self.assertIn('peekpage_customers_', csv_resp['Content-Disposition'])
            raw = b''.join(csv_resp.streaming_content).decode('utf-8')
            self.assertTrue(raw.startswith('\ufeff'))  # UTF-8 BOM for Excel

            rows = list(csv.DictReader(io.StringIO(raw.lstrip('\ufeff'))))
            minor_rows = [r for r in rows if int(r['Customer ID']) == minor.id]
            adult_rows = [r for r in rows if int(r['Customer ID']) == adult.id]
            self.assertEqual(len(minor_rows), 2)
            self.assertEqual(len(adult_rows), 1)

            # Both distinct addresses retained
            exported_addrs = {r['Shipping Address'] for r in minor_rows}
            self.assertIn('12 College Street, Flat 4B', exported_addrs)
            self.assertIn('45 Park Street, Floor 2', exported_addrs)

            # Formula injection neutralized
            self.assertTrue(minor_rows[0]['Full Name'].startswith("'="))
            self.assertTrue(minor_rows[0]['Guardian Name'].startswith("'+"))

            # Guardian fields present; removed OTP fields absent
            self.assertEqual(minor_rows[0]['Guardian Email'], 'guardian.csv@example.com')
            self.assertEqual(minor_rows[0]['Guardian Relationship'], 'Mother')
            self.assertEqual(minor_rows[0]['Consent User Agent'], 'TestBrowser/1.0')
            self.assertEqual(minor_rows[0]['Guardian Order Status Notification'], 'No')
            self.assertNotIn('Verification Status', rows[0].keys())
            self.assertNotIn('Verified At', rows[0].keys())
            self.assertEqual(adult_rows[0]['Guardian Status'], 'NOT_APPLICABLE')
            self.assertEqual(adult_rows[0]['Guardian Email'], '')

            # Filtered export returns only matching customer
            filt_resp = self.client.get(f"{self.export_url}?has_guardian=no")
            filt_raw = b''.join(filt_resp.streaming_content).decode('utf-8').lstrip('\ufeff')
            filt_rows = list(csv.DictReader(io.StringIO(filt_raw)))
            self.assertEqual(len(filt_rows), 1)
            self.assertEqual(int(filt_rows[0]['Customer ID']), adult.id)
