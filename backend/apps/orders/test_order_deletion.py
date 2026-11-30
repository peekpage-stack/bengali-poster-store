"""
Tests for Scheduled Order Soft-Deletion (15-Minute Cancellation Window)
"""

from datetime import timedelta
from decimal import Decimal
from unittest.mock import Mock, patch

import jwt
from django.conf import settings
from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIRequestFactory

from apps.accounts.models import User
from apps.orders.admin_views import (
    AdminPortalOrderCancelDeletionView,
    AdminPortalOrderDeleteView,
    AdminPortalOrderDetailView,
    AdminPortalOrderListView,
    AdminPortalOrderPendingDeletionsView,
    AdminPortalOrderStatusView,
)
from apps.orders.models import Order, OrderItem, OrderStatusHistory
from apps.orders.services.deletion import (
    ORDER_DELETION_GRACE_MINUTES,
    finalize_expired_order_deletions,
)
from apps.payments.models import PaymentTransaction
from apps.products.models import Poster


class ScheduledOrderDeletionTests(TestCase):
    def setUp(self):
        self.factory = APIRequestFactory()
        self.customer = User.objects.create_user(
            email='orderdel@example.com',
            phone='9876500001',
            full_name='Order Customer',
            password='password123',
        )
        self.poster = Poster.objects.create(
            title='Ray Classic',
            description='Poster',
            base_price=Decimal('500.00'),
            stock=10,
            category='Cinema',
        )
        self.order = Order.objects.create(
            user=self.customer,
            full_name='Order Customer',
            phone='9876500001',
            address='10 Park Street',
            city='Kolkata',
            pincode='700016',
            total_amount=Decimal('500.00'),
            status='PROCESSING',
            payment_status='PAID',
        )
        self.order_item = OrderItem.objects.create(
            order=self.order,
            poster=self.poster,
            price=Decimal('500.00'),
            quantity=1,
        )
        self.payment = PaymentTransaction.objects.create(
            order=self.order,
            amount=Decimal('500.00'),
            payment_method='UPI',
            status='SUCCESS',
            transaction_id='txn_del_test_1',
        )
        self.history = OrderStatusHistory.objects.create(
            order=self.order,
            previous_status='',
            new_status='PROCESSING',
            actor_type='SYSTEM',
            changed_by='checkout',
        )
        self.admin_user = {'_id': 'admin-1', 'username': 'superadmin', 'role': 'superadmin'}
        self.admin_role = {'id': 'super_admin', 'permissions': ['orders']}

    def _attach_admin(self, request, role=None):
        request.admin_user = self.admin_user
        request.admin_role = role or self.admin_role
        return request

    def test_schedule_order_deletion_sets_15_minute_window_and_hides_from_list(self):
        req = self._attach_admin(self.factory.delete(f'/api/admin-portal/orders/{self.order.id}/delete/'))
        with patch.object(AdminPortalOrderDeleteView, 'permission_classes', []), \
             patch('apps.admin_auth.mongo.get_admin_logs_collection') as mock_mongo:
            mock_mongo.return_value.insert_one = Mock()
            resp = AdminPortalOrderDeleteView.as_view()(req, pk=self.order.id)

        self.assertEqual(resp.status_code, 200)
        self.order.refresh_from_db()
        self.assertFalse(self.order.is_deleted)
        self.assertIsNotNone(self.order.deletion_requested_at)
        self.assertIsNotNone(self.order.deletion_scheduled_for)
        self.assertEqual(
            self.order.deletion_scheduled_for - self.order.deletion_requested_at,
            timedelta(minutes=ORDER_DELETION_GRACE_MINUTES),
        )
        self.assertIn('superadmin', self.order.deletion_requested_by)
        self.assertIn('IST', resp.data['deletion_scheduled_for_ist'])

        # Pending deletions endpoint returns the scheduled order
        pending_req = self._attach_admin(self.factory.get('/api/admin-portal/orders/pending-deletions/'))
        with patch.object(AdminPortalOrderPendingDeletionsView, 'permission_classes', []):
            pending_resp = AdminPortalOrderPendingDeletionsView.as_view()(pending_req)
        self.assertEqual(pending_resp.status_code, 200)
        self.assertEqual([item['order_id'] for item in pending_resp.data['results']], [self.order.id])
        self.assertGreater(pending_resp.data['results'][0]['remaining_seconds'], 800)

        # Active listing hides pending-deletion order
        list_req = self._attach_admin(self.factory.get('/api/admin-portal/orders/'))
        with patch.object(AdminPortalOrderListView, 'permission_classes', []):
            list_resp = AdminPortalOrderListView.as_view()(list_req)
        self.assertEqual(list_resp.status_code, 200)
        self.assertNotIn(self.order.id, [o['id'] for o in list_resp.data['results']])

    def test_duplicate_deletion_and_ineligible_status_rejected(self):
        req1 = self._attach_admin(self.factory.delete(f'/api/admin-portal/orders/{self.order.id}/delete/'))
        with patch.object(AdminPortalOrderDeleteView, 'permission_classes', []), \
             patch('apps.admin_auth.mongo.get_admin_logs_collection'):
            resp1 = AdminPortalOrderDeleteView.as_view()(req1, pk=self.order.id)
        self.assertEqual(resp1.status_code, 200)

        # Duplicate delete request rejected
        req2 = self._attach_admin(self.factory.delete(f'/api/admin-portal/orders/{self.order.id}/delete/'))
        with patch.object(AdminPortalOrderDeleteView, 'permission_classes', []):
            resp2 = AdminPortalOrderDeleteView.as_view()(req2, pk=self.order.id)
        self.assertEqual(resp2.status_code, 400)

        # Delivered order is ineligible
        delivered = Order.objects.create(
            user=self.customer,
            full_name='Delivered Customer',
            phone='9876500002',
            address='11 Park Street',
            city='Kolkata',
            pincode='700016',
            total_amount=Decimal('500.00'),
            status='DELIVERED',
        )
        req3 = self._attach_admin(self.factory.delete(f'/api/admin-portal/orders/{delivered.id}/delete/'))
        with patch.object(AdminPortalOrderDeleteView, 'permission_classes', []):
            resp3 = AdminPortalOrderDeleteView.as_view()(req3, pk=delivered.id)
        self.assertEqual(resp3.status_code, 400)

    def test_cancel_deletion_within_window_restores_order_and_rejects_duplicate(self):
        del_req = self._attach_admin(self.factory.delete(f'/api/admin-portal/orders/{self.order.id}/delete/'))
        with patch.object(AdminPortalOrderDeleteView, 'permission_classes', []), \
             patch('apps.admin_auth.mongo.get_admin_logs_collection'):
            AdminPortalOrderDeleteView.as_view()(del_req, pk=self.order.id)

        cancel_req = self._attach_admin(
            self.factory.post(f'/api/admin-portal/orders/{self.order.id}/cancel-deletion/')
        )
        with patch.object(AdminPortalOrderCancelDeletionView, 'permission_classes', []), \
             patch('apps.admin_auth.mongo.get_admin_logs_collection') as mock_mongo:
            mock_mongo.return_value.insert_one = Mock()
            cancel_resp = AdminPortalOrderCancelDeletionView.as_view()(cancel_req, pk=self.order.id)

        self.assertEqual(cancel_resp.status_code, 200)
        self.order.refresh_from_db()
        self.assertFalse(self.order.is_deleted)
        self.assertIsNone(self.order.deletion_requested_at)
        self.assertIsNone(self.order.deletion_scheduled_for)
        self.assertEqual(self.order.deletion_requested_by, '')

        # Order appears in normal listing again
        list_req = self._attach_admin(self.factory.get('/api/admin-portal/orders/'))
        with patch.object(AdminPortalOrderListView, 'permission_classes', []):
            list_resp = AdminPortalOrderListView.as_view()(list_req)
        self.assertIn(self.order.id, [o['id'] for o in list_resp.data['results']])

        # Duplicate cancel rejected
        dup_req = self._attach_admin(
            self.factory.post(f'/api/admin-portal/orders/{self.order.id}/cancel-deletion/')
        )
        with patch.object(AdminPortalOrderCancelDeletionView, 'permission_classes', []):
            dup_resp = AdminPortalOrderCancelDeletionView.as_view()(dup_req, pk=self.order.id)
        self.assertEqual(dup_resp.status_code, 400)

    def test_expired_deletion_finalizes_and_preserves_financial_records(self):
        past_request = timezone.now() - timedelta(minutes=16)
        past_scheduled = past_request + timedelta(minutes=15)
        self.order.deletion_requested_at = past_request
        self.order.deletion_scheduled_for = past_scheduled
        self.order.deletion_requested_by = 'superadmin'
        self.order.save(update_fields=[
            'deletion_requested_at', 'deletion_scheduled_for', 'deletion_requested_by'
        ])

        # Attempting to cancel after expiration returns 410 Gone and finalizes deletion
        cancel_req = self._attach_admin(
            self.factory.post(f'/api/admin-portal/orders/{self.order.id}/cancel-deletion/')
        )
        with patch.object(AdminPortalOrderCancelDeletionView, 'permission_classes', []), \
             patch('apps.admin_auth.mongo.get_admin_logs_collection'):
            cancel_resp = AdminPortalOrderCancelDeletionView.as_view()(cancel_req, pk=self.order.id)

        self.assertEqual(cancel_resp.status_code, 410)
        self.order.refresh_from_db()
        self.assertTrue(self.order.is_deleted)
        self.assertEqual(self.order.deleted_at, past_scheduled)

        # Financial & audit records are preserved intact
        self.assertTrue(Order.objects.filter(pk=self.order.id).exists())
        self.assertTrue(OrderItem.objects.filter(pk=self.order_item.id).exists())
        self.assertTrue(PaymentTransaction.objects.filter(pk=self.payment.id).exists())
        self.assertTrue(OrderStatusHistory.objects.filter(pk=self.history.id).exists())

        # Ordinary order status updates are blocked on deleted orders
        status_req = self._attach_admin(
            self.factory.patch(
                f'/api/admin-portal/orders/{self.order.id}/status/',
                {'status': 'PACKED', 'expected_updated_at': self.order.updated_at.isoformat()},
                format='json',
            )
        )
        with patch.object(AdminPortalOrderStatusView, 'permission_classes', []):
            status_resp = AdminPortalOrderStatusView.as_view()(status_req, pk=self.order.id)
        self.assertEqual(status_resp.status_code, 400)

        # Deleted order excluded from normal listing but visible for audit with deleted_only=true
        list_req = self._attach_admin(self.factory.get('/api/admin-portal/orders/'))
        with patch.object(AdminPortalOrderListView, 'permission_classes', []):
            list_resp = AdminPortalOrderListView.as_view()(list_req)
        self.assertNotIn(self.order.id, [o['id'] for o in list_resp.data['results']])

        audit_req = self._attach_admin(self.factory.get('/api/admin-portal/orders/?deleted_only=true'))
        with patch.object(AdminPortalOrderListView, 'permission_classes', []):
            audit_resp = AdminPortalOrderListView.as_view()(audit_req)
        self.assertIn(self.order.id, [o['id'] for o in audit_resp.data['results']])

        # Detail endpoint still allows authorized admin inspection
        detail_req = self._attach_admin(self.factory.get(f'/api/admin-portal/orders/{self.order.id}/'))
        with patch.object(AdminPortalOrderDetailView, 'permission_classes', []):
            detail_resp = AdminPortalOrderDetailView.as_view()(detail_req, pk=self.order.id)
        self.assertEqual(detail_resp.status_code, 200)

    def test_management_command_and_multiple_pending_orders(self):
        order2 = Order.objects.create(
            user=self.customer,
            full_name='Second Customer',
            phone='9876500003',
            address='12 Park Street',
            city='Kolkata',
            pincode='700016',
            total_amount=Decimal('750.00'),
            status='PENDING',
        )
        now = timezone.now()
        self.order.deletion_requested_at = now - timedelta(minutes=16)
        self.order.deletion_scheduled_for = now - timedelta(minutes=1)
        self.order.deletion_requested_by = 'superadmin'
        self.order.save()

        order2.deletion_requested_at = now - timedelta(minutes=5)
        order2.deletion_scheduled_for = now + timedelta(minutes=10)
        order2.deletion_requested_by = 'superadmin'
        order2.save()

        with patch('apps.admin_auth.mongo.get_admin_logs_collection'):
            call_command('finalize_expired_order_deletions')

        self.order.refresh_from_db()
        order2.refresh_from_db()
        self.assertTrue(self.order.is_deleted)
        self.assertFalse(order2.is_deleted)

    def test_unauthorized_admin_cannot_delete_or_cancel_deletion(self):
        token = jwt.encode(
            {
                'username': 'product_only_admin',
                'role': 'admin',
                'token_type': 'admin_access',
                'token_version': 1,
                'iss': 'peekpage-admin-auth',
                'aud': 'peekpage-admin-api',
                'exp': timezone.now() + timedelta(minutes=10),
                'iat': timezone.now(),
            },
            settings.ADMIN_JWT_SIGNING_KEY,
            algorithm='HS256',
        )
        limited_admin_doc = {
            '_id': 'admin-limited',
            'username': 'product_only_admin',
            'role': 'admin',
            'admin_role': 'product_manager',
            'is_active': True,
            'token_version': 1,
        }

        del_req = self.factory.delete(f'/api/admin-portal/orders/{self.order.id}/delete/')
        del_req.COOKIES['peekpage_admin_access'] = token
        with patch('apps.admin_auth.permissions.get_admin_collection') as mock_admin_col, \
             patch('apps.admin_auth.permissions.get_role', return_value={'id': 'product_manager', 'permissions': ['products']}), \
             patch('rest_framework.authentication.SessionAuthentication.enforce_csrf'):
            mock_admin_col.return_value.find_one.return_value = limited_admin_doc
            del_resp = AdminPortalOrderDeleteView.as_view()(del_req, pk=self.order.id)
        self.assertEqual(del_resp.status_code, 403)

        cancel_req = self.factory.post(f'/api/admin-portal/orders/{self.order.id}/cancel-deletion/')
        cancel_req.COOKIES['peekpage_admin_access'] = token
        with patch('apps.admin_auth.permissions.get_admin_collection') as mock_admin_col, \
             patch('apps.admin_auth.permissions.get_role', return_value={'id': 'product_manager', 'permissions': ['products']}), \
             patch('rest_framework.authentication.SessionAuthentication.enforce_csrf'):
            mock_admin_col.return_value.find_one.return_value = limited_admin_doc
            cancel_resp = AdminPortalOrderCancelDeletionView.as_view()(cancel_req, pk=self.order.id)
        self.assertEqual(cancel_resp.status_code, 403)
