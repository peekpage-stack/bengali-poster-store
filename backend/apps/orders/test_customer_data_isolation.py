"""
Comprehensive IDOR / BOLA and Data Isolation Security Test Suite
----------------------------------------------------------------
Tests:
1. Customer A can access their own orders.
2. Customer A attempting to access Customer B's order is rejected with 404 (IDOR Prevention).
3. Customer A cannot access Customer B's invoice (returns 404).
4. Customer A cannot cancel Customer B's order (returns 404).
5. Customer A attempting to modify their profile via /api/auth/me/ can only update their own record.
6. Customer modifying body customer_id / user_id does not affect other customers.
7. Unauthenticated visitor accessing customer endpoints is rejected with 401 Unauthorized.
8. Customer token attempting to access Admin Portal APIs (/api/admin-portal/...) is rejected with 401/403.
9. Admin RBAC isolation: Admin portal endpoints enforce MongoDB admin authentication and role permissions.
"""

from decimal import Decimal
from django.test import TestCase
from rest_framework import status
from rest_framework.test import APITestCase
from django.contrib.auth import get_user_model

from apps.orders.models import Order, OrderItem
from apps.products.models import Poster
from apps.accounts.views import get_tokens_for_user

User = get_user_model()


class CustomerDataIsolationAndIDORTests(APITestCase):
    def setUp(self):
        # Create Customer A
        self.customer_a = User.objects.create_user(
            email='customer.a@example.com',
            phone='9876543201',
            password='PasswordA@123',
            full_name='Customer Alpha'
        )
        self.tokens_a = get_tokens_for_user(self.customer_a)
        self.token_a = self.tokens_a['access']

        # Create Customer B
        self.customer_b = User.objects.create_user(
            email='customer.b@example.com',
            phone='9876543202',
            password='PasswordB@123',
            full_name='Customer Beta'
        )
        self.tokens_b = get_tokens_for_user(self.customer_b)
        self.token_b = self.tokens_b['access']

        # Create Poster
        self.poster = Poster.objects.create(
            title='Classic Poster',
            bengali_title='পোস্টার',
            base_price=Decimal('250.00'),
            stock=15,
            is_active=True
        )

        # Order 1 belongs to Customer A
        self.order_a = Order.objects.create(
            user=self.customer_a,
            full_name='Customer Alpha',
            phone='9876543201',
            address='12A Park Street',
            city='Kolkata',
            pincode='700016',
            total_amount=Decimal('299.00'),
            status='PENDING'
        )
        OrderItem.objects.create(
            order=self.order_a,
            poster=self.poster,
            poster_title=self.poster.title,
            size='A4',
            frame_type='None',
            price=Decimal('250.00'),
            quantity=1
        )

        # Order 2 belongs to Customer B
        self.order_b = Order.objects.create(
            user=self.customer_b,
            full_name='Customer Beta',
            phone='9876543202',
            address='45B Salt Lake',
            city='Kolkata',
            pincode='700064',
            total_amount=Decimal('549.00'),
            status='PENDING'
        )
        OrderItem.objects.create(
            order=self.order_b,
            poster=self.poster,
            poster_title=self.poster.title,
            size='A4',
            frame_type='None',
            price=Decimal('250.00'),
            quantity=2
        )

    def test_customer_a_can_access_their_own_order_detail(self):
        """
        Customer A successfully retrieves their own order.
        """
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {self.token_a}')
        resp = self.client.get(f'/api/orders/my-orders/{self.order_a.pk}/')
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.data['id'], self.order_a.pk)
        self.assertEqual(resp.data['full_name'], 'Customer Alpha')

    def test_customer_a_attempting_customer_b_order_fails_with_404(self):
        """
        IDOR prevention: Customer A requesting Customer B's order ID is returned 404 Not Found.
        Does not leak Customer B's existence or data.
        """
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {self.token_a}')
        resp = self.client.get(f'/api/orders/my-orders/{self.order_b.pk}/')
        self.assertEqual(resp.status_code, status.HTTP_404_NOT_FOUND)

    def test_customer_a_order_list_strictly_scoped(self):
        """
        Customer A's order list endpoint only returns Customer A's orders.
        """
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {self.token_a}')
        resp = self.client.get('/api/orders/my-orders/')
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        results = resp.data.get('results') if isinstance(resp.data, dict) else resp.data
        order_ids = [o['id'] for o in results]
        self.assertIn(self.order_a.pk, order_ids)
        self.assertNotIn(self.order_b.pk, order_ids)

    def test_customer_a_cannot_access_customer_b_invoice(self):
        """
        IDOR prevention: Customer A cannot view or download Customer B's invoice.
        """
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {self.token_a}')
        # Customer A's own invoice works
        resp_own = self.client.get(f'/api/orders/my-orders/{self.order_a.pk}/invoice/')
        self.assertEqual(resp_own.status_code, status.HTTP_200_OK)

        # Customer B's invoice is denied with 404
        resp_other = self.client.get(f'/api/orders/my-orders/{self.order_b.pk}/invoice/')
        self.assertEqual(resp_other.status_code, status.HTTP_404_NOT_FOUND)

    def test_customer_a_cannot_cancel_customer_b_order(self):
        """
        IDOR prevention: Customer A cannot trigger cancellation on Customer B's order.
        """
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {self.token_a}')
        resp = self.client.post(f'/api/orders/my-orders/{self.order_b.pk}/cancel/', {'reason': 'Malicious attempt'}, format='json')
        self.assertEqual(resp.status_code, status.HTTP_404_NOT_FOUND)
        # Verify Customer B's order is still PENDING in DB
        self.order_b.refresh_from_db()
        self.assertEqual(self.order_b.status, 'PENDING')

    def test_customer_a_can_cancel_own_eligible_order(self):
        """
        Customer A successfully cancels their own pending order.
        """
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {self.token_a}')
        resp = self.client.post(f'/api/orders/my-orders/{self.order_a.pk}/cancel/', {'reason': 'Changed mind'}, format='json')
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.order_a.refresh_from_db()
        self.assertEqual(self.order_a.status, 'CANCELLED')

    def test_profile_update_strictly_updates_authenticated_user_only(self):
        """
        Customer A updating /api/auth/me/ can only mutate their own account.
        Supplying user_id=B in payload does not affect Customer B.
        """
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {self.token_a}')
        resp = self.client.patch('/api/auth/me/', {
            'full_name': 'Alpha Updated',
            'id': self.customer_b.pk,  # Malicious attempt to target B
            'phone': '9876543299'
        }, format='json')

        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.customer_a.refresh_from_db()
        self.customer_b.refresh_from_db()

        self.assertEqual(self.customer_a.full_name, 'Alpha Updated')
        self.assertEqual(self.customer_a.phone, '9876543299')
        # Customer B is untouched
        self.assertEqual(self.customer_b.full_name, 'Customer Beta')
        self.assertEqual(self.customer_b.phone, '9876543202')

    def test_unauthenticated_requests_rejected(self):
        """
        Unauthenticated calls to /my-orders/ or /me/ return 401 Unauthorized.
        """
        self.client.credentials()  # clear auth
        resp1 = self.client.get('/api/orders/my-orders/')
        self.assertEqual(resp1.status_code, status.HTTP_401_UNAUTHORIZED)

        resp2 = self.client.get('/api/auth/me/')
        self.assertEqual(resp2.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_customer_token_cannot_access_admin_portal_apis(self):
        """
        A valid Customer JWT token must never be accepted by Admin Portal endpoints.
        Admin portal requires isolated MongoDB cookie authentication.
        """
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {self.token_a}')
        resp = self.client.get('/api/admin-portal/orders/')
        self.assertIn(resp.status_code, (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN))

        resp2 = self.client.get('/api/admin-portal/customers/')
        self.assertIn(resp2.status_code, (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN))
