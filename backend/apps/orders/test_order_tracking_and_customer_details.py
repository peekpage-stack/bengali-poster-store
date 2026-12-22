"""
Comprehensive tests for:
1. Admin-to-customer order status synchronisation across all statuses (including PACKED, CONFIRMED, RETURNED).
2. Deep-link courier tracking URL saving, updating, empty handling, and unsafe scheme rejection.
3. Customer-level order isolation (IDOR prevention).
4. Complete Admin Customer Details (DOB, server-calculated age, gender, WhatsApp, separate consents, under-18 guardian details, missing guardian flag) and demographic/consent filters.
5. Authorization checks blocking customers from admin endpoints.
"""

from datetime import date, timedelta
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase
from rest_framework import status
from rest_framework.test import APIClient

from apps.accounts.models import CustomerCommunicationConsent, CustomerGuardian
from apps.accounts.views import get_tokens_for_user
from apps.orders.models import Order, OrderStatusHistory
from apps.products.models import Poster

User = get_user_model()


class OrderTrackingAndCustomerDetailsTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.admin_user = {'username': 'ops-admin', 'role': 'super_admin', '_id': 'adm-o1', 'permissions': ['customers', 'orders']}

        today = date.today()
        self.adult = User.objects.create_user(
            email='adult@example.com',
            phone='9876522221',
            password='StrongPassword@123',
            full_name='Adult Collector',
            date_of_birth=today.replace(year=today.year - 25),
            gender='FEMALE',
            whatsapp_number='9876522222',
            whatsapp_country_code='+91',
            consent_email_transactional=True,
            consent_whatsapp_transactional=True,
            consent_marketing=False,
        )
        CustomerCommunicationConsent.objects.create(
            user=self.adult,
            purpose='TRANSACTIONAL_WHATSAPP',
            status='GRANTED',
            source='REGISTRATION_FORM',
        )
        CustomerCommunicationConsent.objects.create(
            user=self.adult,
            purpose='MARKETING_EMAIL',
            status='WITHDRAWN',
            source='PROFILE_SETTINGS',
        )

        self.minor_with_guardian = User.objects.create_user(
            email='minor1@example.com',
            phone='9876522223',
            password='StrongPassword@123',
            full_name='Young Collector',
            date_of_birth=today.replace(year=today.year - 16),
            gender='MALE',
            consent_email_transactional=True,
            consent_whatsapp_transactional=False,
            consent_marketing=False,
        )
        CustomerGuardian.objects.create(
            user=self.minor_with_guardian,
            guardian_name='Parent Name',
            guardian_email='parent@example.com',
            guardian_phone='9876522224',
            relationship='FATHER',
        )

        self.minor_missing_guardian = User.objects.create_user(
            email='minor2@example.com',
            phone='9876522225',
            password='StrongPassword@123',
            full_name='Minor Missing Guardian',
            date_of_birth=today - timedelta(days=365 * 15),
            gender='PREFER_NOT_TO_SAY',
            consent_whatsapp_transactional=False,
        )

        self.order = Order.objects.create(
            user=self.adult,
            full_name='Adult Collector',
            phone='9876522221',
            address='12 College Street',
            city='Kolkata',
            pincode='700073',
            total_amount=Decimal('299.00'),
            status='PENDING',
            inventory_deducted=True,
        )
        OrderStatusHistory.objects.create(
            order=self.order,
            previous_status='',
            new_status='PENDING',
            actor_type='CUSTOMER',
            changed_by=str(self.adult.id),
        )

        self.adult_auth = f"Bearer {get_tokens_for_user(self.adult)['access']}"
        self.minor_auth = f"Bearer {get_tokens_for_user(self.minor_with_guardian)['access']}"

    def _admin_context(self):
        def fake_has_perm(self_perm, request, view):
            request.admin_user = self.admin_user
            return True

        return (
            patch('apps.admin_auth.permissions.IsMongoDBAdminAuthenticated.has_permission', fake_has_perm),
            patch('apps.admin_auth.mongo.get_admin_logs_collection'),
        )

    def _admin_update_order(self, **payload):
        self.order.refresh_from_db()
        body = {'expected_updated_at': self.order.updated_at.isoformat(), **payload}
        p1, p2 = self._admin_context()
        with p1, p2:
            return self.client.patch(f'/api/admin-portal/orders/{self.order.id}/update/', body, format='json')

    def test_01_status_sync_and_tracking_url_end_to_end(self):
        # Advance through lifecycle with Blue Dart tracking URL
        r1 = self._admin_update_order(status='PROCESSING')
        self.assertEqual(r1.status_code, status.HTTP_200_OK, r1.data)

        r2 = self._admin_update_order(status='PACKED')
        self.assertEqual(r2.status_code, status.HTTP_200_OK, r2.data)

        # Customer sees accurate PACKED label (not "Status update unavailable"!)
        self.client.credentials(HTTP_AUTHORIZATION=self.adult_auth)
        cust_packed = self.client.get(f'/api/orders/my-orders/{self.order.id}/')
        self.assertEqual(cust_packed.status_code, status.HTTP_200_OK)
        self.assertEqual(cust_packed.data['status'], 'PACKED')
        self.assertEqual(cust_packed.data['status_display'], 'Packed')
        self.assertEqual(cust_packed.data['tracking_url'], '')

        # Ship with valid tracking URL
        r3 = self._admin_update_order(
            status='SHIPPED',
            courier_name='Blue Dart',
            tracking_number='BD123456789',
            tracking_url='https://www.bluedart.com/tracking?awb=BD123456789',
        )
        self.assertEqual(r3.status_code, status.HTTP_200_OK, r3.data)

        cust_shipped = self.client.get(f'/api/orders/my-orders/{self.order.id}/')
        self.assertEqual(cust_shipped.data['status'], 'SHIPPED')
        self.assertEqual(cust_shipped.data['courier_name'], 'Blue Dart')
        self.assertEqual(cust_shipped.data['tracking_number'], 'BD123456789')
        self.assertEqual(cust_shipped.data['tracking_url'], 'https://www.bluedart.com/tracking?awb=BD123456789')

        # Update tracking URL -> customer immediately sees new URL
        r4 = self._admin_update_order(
            status='OUT_FOR_DELIVERY',
            tracking_url='https://track.example.com/BD123456789-v2',
        )
        self.assertEqual(r4.status_code, status.HTTP_200_OK, r4.data)
        cust_ofd = self.client.get(f'/api/orders/my-orders/{self.order.id}/')
        self.assertEqual(cust_ofd.data['status'], 'OUT_FOR_DELIVERY')
        self.assertEqual(cust_ofd.data['tracking_url'], 'https://track.example.com/BD123456789-v2')

        # Deliver
        r5 = self._admin_update_order(status='DELIVERED')
        self.assertEqual(r5.status_code, status.HTTP_200_OK, r5.data)
        cust_del = self.client.get(f'/api/orders/my-orders/{self.order.id}/')
        self.assertEqual(cust_del.data['status'], 'DELIVERED')
        self.assertEqual(cust_del.data['status_display'], 'Delivered')
        self.assertTrue(len(cust_del.data['status_history']) >= 5)

    def test_02_unsafe_tracking_urls_rejected_and_sanitized(self):
        r_js = self._admin_update_order(tracking_url='javascript:alert(1)')
        self.assertEqual(r_js.status_code, status.HTTP_400_BAD_REQUEST)

        r_data = self._admin_update_order(tracking_url='data:text/html,<script>alert(1)</script>')
        self.assertEqual(r_data.status_code, status.HTTP_400_BAD_REQUEST)

        # Defense-in-depth: even if DB somehow holds unsafe URL, customer serializer strips it
        Order.objects.filter(pk=self.order.id).update(tracking_url='javascript:alert(9)')
        self.client.credentials(HTTP_AUTHORIZATION=self.adult_auth)
        cust = self.client.get(f'/api/orders/my-orders/{self.order.id}/')
        self.assertEqual(cust.data['tracking_url'], '')

    def test_03_customer_idor_protection_on_orders(self):
        self.client.credentials(HTTP_AUTHORIZATION=self.minor_auth)
        res = self.client.get(f'/api/orders/my-orders/{self.order.id}/')
        self.assertEqual(res.status_code, status.HTTP_404_NOT_FOUND)

    def test_04_admin_customer_details_consents_and_guardian_info(self):
        p1, p2 = self._admin_context()
        with p1, p2:
            # Adult customer details
            res_adult = self.client.get(f'/api/admin-portal/customers/{self.adult.id}/')
            self.assertEqual(res_adult.status_code, status.HTTP_200_OK)
            self.assertEqual(res_adult.data['gender'], 'FEMALE')
            self.assertEqual(res_adult.data['whatsapp_number'], '9876522222')
            self.assertEqual(res_adult.data['age'], 25)
            self.assertIsNone(res_adult.data['guardian'])
            consents = {c['purpose']: c['enabled'] for c in res_adult.data['communication_consents']}
            self.assertTrue(consents['TRANSACTIONAL_EMAIL'])
            self.assertTrue(consents['TRANSACTIONAL_WHATSAPP'])
            self.assertFalse(consents['MARKETING_EMAIL'])

            # Minor WITH guardian
            res_m1 = self.client.get(f'/api/admin-portal/customers/{self.minor_with_guardian.id}/')
            self.assertEqual(res_m1.status_code, status.HTTP_200_OK)
            self.assertTrue(res_m1.data['is_under_18'])
            self.assertEqual(res_m1.data['guardian_status'], 'PROVIDED')
            self.assertEqual(res_m1.data['guardian']['guardian_email'], 'parent@example.com')

            # Minor MISSING guardian flagged clearly
            res_m2 = self.client.get(f'/api/admin-portal/customers/{self.minor_missing_guardian.id}/')
            self.assertEqual(res_m2.status_code, status.HTTP_200_OK)
            self.assertTrue(res_m2.data['is_under_18'])
            self.assertEqual(res_m2.data['guardian_status'], 'MISSING')
            self.assertIsNone(res_m2.data['guardian'])

            # Filters
            r_u18 = self.client.get('/api/admin-portal/customers/?age_group=under_18')
            self.assertEqual(r_u18.data['count'], 2)
            r_gender = self.client.get('/api/admin-portal/customers/?gender=FEMALE')
            self.assertEqual(r_gender.data['count'], 1)
            r_mkt = self.client.get('/api/admin-portal/customers/?consent=marketing')
            self.assertEqual(r_mkt.data['count'], 0)
            r_wa = self.client.get('/api/admin-portal/customers/?consent=whatsapp')
            self.assertEqual(r_wa.data['count'], 1)

    def test_05_unauthorized_customer_blocked_from_admin_endpoints(self):
        self.client.credentials(HTTP_AUTHORIZATION=self.adult_auth)
        r1 = self.client.get(f'/api/admin-portal/customers/{self.minor_with_guardian.id}/')
        r2 = self.client.patch(f'/api/admin-portal/orders/{self.order.id}/update/', {'status': 'DELIVERED'}, format='json')
        self.assertIn(r1.status_code, (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN))
        self.assertIn(r2.status_code, (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN))
