"""
Comprehensive Per-Section Tests for Bulk Actions:
1. OrdersBulkActionsTests
2. CustomersBulkActionsTests
3. ProductsBulkActionsTests
4. InventoryBulkActionsTests

Each section verifies:
- Valid bulk action & post-refresh database state (via list GET + DB refresh)
- Invalid bulk action rejection
- Partial failure per-record reporting
- Unauthorized (403) RBAC enforcement
- MongoDB activity log recording
"""

from datetime import timedelta
from decimal import Decimal
from unittest.mock import Mock, patch

import jwt
from django.conf import settings
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIRequestFactory

from apps.accounts.admin_views import CustomerBulkActionView, CustomerListCreateView
from apps.accounts.models import CustomerBanHistory, User
from apps.inventory.models import StockMovement
from apps.inventory.views import InventoryBulkAdjustView, InventoryProductListView
from apps.orders.admin_views import AdminPortalOrderBulkStatusView, AdminPortalOrderListView
from apps.orders.models import Order, OrderStatusHistory
from apps.products.models import Category, Poster
from apps.products.views import AdminPosterBulkActionView, AdminPosterListCreateView


def _make_token(username='limited_admin'):
    return jwt.encode(
        {
            'username': username,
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


class _BaseBulkTestCase(TestCase):
    def setUp(self):
        self.factory = APIRequestFactory()
        self.admin_user = {'_id': 'admin-1', 'username': 'superadmin', 'role': 'superadmin'}
        self.admin_role = {
            'id': 'super_admin',
            'permissions': ['orders', 'customers', 'products', 'inventory'],
        }

    def _attach_admin(self, req):
        req.admin_user = self.admin_user
        req.admin_role = self.admin_role
        return req


class OrdersBulkActionsTests(_BaseBulkTestCase):
    def setUp(self):
        super().setUp()
        self.c1 = User.objects.create_user(email='oc1@example.com', phone='9100000001', full_name='Order C1', password='pass')
        self.c2 = User.objects.create_user(email='oc2@example.com', phone='9100000002', full_name='Order C2', password='pass')
        self.o1 = Order.objects.create(
            user=self.c1, full_name='Order C1', phone='9100000001', address='Addr 1',
            city='Kolkata', pincode='700001', total_amount=Decimal('300.00'),
            status='PENDING', payment_status='PENDING',
        )
        self.o2 = Order.objects.create(
            user=self.c2, full_name='Order C2', phone='9100000002', address='Addr 2',
            city='Kolkata', pincode='700002', total_amount=Decimal('450.00'),
            status='PENDING', payment_status='PAID',
        )
        self.o_cancelled = Order.objects.create(
            user=self.c2, full_name='Order C3', phone='9100000002', address='Addr 3',
            city='Kolkata', pincode='700003', total_amount=Decimal('500.00'),
            status='CANCELLED', payment_status='PENDING',
        )

    def test_valid_bulk_status_update_persists_on_refresh_and_logs_activity(self):
        req = self._attach_admin(self.factory.post(
            '/api/admin-portal/orders/bulk-status/',
            {
                'orders': [
                    {'id': self.o1.id, 'expected_updated_at': self.o1.updated_at.isoformat()},
                    {'id': self.o2.id, 'expected_updated_at': self.o2.updated_at.isoformat()},
                ],
                'status': 'CONFIRMED',
            },
            format='json',
        ))
        with patch.object(AdminPortalOrderBulkStatusView, 'permission_classes', []), \
             patch('apps.admin_auth.mongo.get_admin_logs_collection') as mock_mongo:
            mock_insert = Mock()
            mock_mongo.return_value.insert_one = mock_insert
            resp = AdminPortalOrderBulkStatusView.as_view()(req)

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data['succeeded_count'], 2)
        self.assertEqual(resp.data['failed_count'], 0)
        self.assertTrue(mock_insert.called)
        self.assertEqual(mock_insert.call_args[0][0]['action'], 'ORDER_BULK_STATUS')
        self.assertEqual(mock_insert.call_args[0][0]['target_status'], 'CONFIRMED')

        # Simulate page refresh via GET listing
        list_req = self._attach_admin(self.factory.get('/api/admin-portal/orders/'))
        with patch.object(AdminPortalOrderListView, 'permission_classes', []):
            list_resp = AdminPortalOrderListView.as_view()(list_req)
        statuses_by_id = {row['id']: row['status'] for row in list_resp.data['results']}
        self.assertEqual(statuses_by_id[self.o1.id], 'CONFIRMED')
        self.assertEqual(statuses_by_id[self.o2.id], 'CONFIRMED')
        self.assertTrue(OrderStatusHistory.objects.filter(order=self.o1, new_status='CONFIRMED').exists())

    def test_invalid_bulk_status_and_duplicate_ids_rejected(self):
        bad_status_req = self._attach_admin(self.factory.post(
            '/api/admin-portal/orders/bulk-status/',
            {'ids': [self.o1.id], 'status': 'BOGUS_STATUS'},
            format='json',
        ))
        with patch.object(AdminPortalOrderBulkStatusView, 'permission_classes', []):
            self.assertEqual(AdminPortalOrderBulkStatusView.as_view()(bad_status_req).status_code, 400)

        dup_req = self._attach_admin(self.factory.post(
            '/api/admin-portal/orders/bulk-status/',
            {'ids': [self.o1.id, self.o1.id], 'status': 'CONFIRMED'},
            format='json',
        ))
        with patch.object(AdminPortalOrderBulkStatusView, 'permission_classes', []):
            self.assertEqual(AdminPortalOrderBulkStatusView.as_view()(dup_req).status_code, 400)

    def test_partial_failure_updates_only_eligible_orders(self):
        req = self._attach_admin(self.factory.post(
            '/api/admin-portal/orders/bulk-status/',
            {
                'orders': [
                    {'id': self.o1.id, 'expected_updated_at': self.o1.updated_at.isoformat()},
                    {'id': self.o_cancelled.id, 'expected_updated_at': self.o_cancelled.updated_at.isoformat()},
                ],
                'status': 'CONFIRMED',
            },
            format='json',
        ))
        with patch.object(AdminPortalOrderBulkStatusView, 'permission_classes', []), \
             patch('apps.admin_auth.mongo.get_admin_logs_collection'):
            resp = AdminPortalOrderBulkStatusView.as_view()(req)

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data['succeeded_count'], 1)
        self.assertEqual(resp.data['failed_count'], 1)
        self.o1.refresh_from_db()
        self.o_cancelled.refresh_from_db()
        self.assertEqual(self.o1.status, 'CONFIRMED')
        self.assertEqual(self.o_cancelled.status, 'CANCELLED')

    def test_unauthorized_admin_cannot_bulk_update_orders(self):
        req = self.factory.post('/api/admin-portal/orders/bulk-status/', {'ids': [self.o1.id], 'status': 'CONFIRMED'}, format='json')
        req.COOKIES['peekpage_admin_access'] = _make_token()
        with patch('apps.admin_auth.permissions.get_admin_collection') as mock_admin, \
             patch('apps.admin_auth.permissions.get_role', return_value={'id': 'product_manager', 'permissions': ['products']}), \
             patch('rest_framework.authentication.SessionAuthentication.enforce_csrf'):
            mock_admin.return_value.find_one.return_value = {
                '_id': 'a2', 'username': 'limited_admin', 'role': 'admin', 'admin_role': 'product_manager', 'is_active': True, 'token_version': 1,
            }
            resp = AdminPortalOrderBulkStatusView.as_view()(req)
        self.assertEqual(resp.status_code, 403)
        self.o1.refresh_from_db()
        self.assertEqual(self.o1.status, 'PENDING')


class CustomersBulkActionsTests(_BaseBulkTestCase):
    def setUp(self):
        super().setUp()
        self.c1 = User.objects.create_user(email='cc1@example.com', phone='9200000001', full_name='Cust One', password='pass')
        self.c2 = User.objects.create_user(email='cc2@example.com', phone='9200000002', full_name='Cust Two', password='pass')
        self.c_deleted = User.objects.create_user(
            email='ccdel@example.com', phone='9200000003', full_name='Cust Deleted', password='pass',
            is_deleted=True, is_active=False,
        )

    def test_valid_bulk_ban_unban_delete_persists_on_refresh_and_logs(self):
        ban_req = self._attach_admin(self.factory.post(
            '/api/admin-portal/customers/bulk-action/',
            {'action': 'ban', 'ids': [self.c1.id, self.c2.id], 'ban_type': 'TEMPORARY', 'duration_hours': 24, 'reason': 'Abuse'},
            format='json',
        ))
        with patch.object(CustomerBulkActionView, 'permission_classes', []), \
             patch('apps.admin_auth.mongo.get_admin_logs_collection') as mock_mongo:
            mock_insert = Mock()
            mock_mongo.return_value.insert_one = mock_insert
            ban_resp = CustomerBulkActionView.as_view()(ban_req)

        self.assertEqual(ban_resp.status_code, 200)
        self.assertEqual(ban_resp.data['succeeded_count'], 2)
        self.assertEqual(mock_insert.call_count, 2)
        self.assertEqual(mock_insert.call_args[0][0]['action'], 'CUSTOMER_BANNED')

        # Refresh customer list via GET
        list_req = self._attach_admin(self.factory.get('/api/admin-portal/customers/'))
        with patch.object(CustomerListCreateView, 'permission_classes', []):
            list_resp = CustomerListCreateView.as_view()(list_req)
        by_id = {row['id']: row for row in list_resp.data['results']}
        self.assertTrue(by_id[self.c1.id]['is_banned'])
        self.assertTrue(by_id[self.c2.id]['is_banned'])

        # Bulk unban
        unban_req = self._attach_admin(self.factory.post(
            '/api/admin-portal/customers/bulk-action/',
            {'action': 'unban', 'ids': [self.c1.id, self.c2.id]},
            format='json',
        ))
        with patch.object(CustomerBulkActionView, 'permission_classes', []), \
             patch('apps.admin_auth.mongo.get_admin_logs_collection') as mock_mongo:
            mock_insert = Mock()
            mock_mongo.return_value.insert_one = mock_insert
            unban_resp = CustomerBulkActionView.as_view()(unban_req)
        self.assertEqual(unban_resp.data['succeeded_count'], 2)
        self.assertEqual(mock_insert.call_args[0][0]['action'], 'CUSTOMER_UNBANNED')

        # Bulk delete
        del_req = self._attach_admin(self.factory.post(
            '/api/admin-portal/customers/bulk-action/',
            {'action': 'delete', 'ids': [self.c1.id]},
            format='json',
        ))
        with patch.object(CustomerBulkActionView, 'permission_classes', []), \
             patch('apps.admin_auth.mongo.get_admin_logs_collection') as mock_mongo:
            mock_insert = Mock()
            mock_mongo.return_value.insert_one = mock_insert
            del_resp = CustomerBulkActionView.as_view()(del_req)
        self.assertEqual(del_resp.data['succeeded_count'], 1)
        self.assertEqual(mock_insert.call_args[0][0]['action'], 'CUSTOMER_DELETED')
        self.c1.refresh_from_db()
        self.assertTrue(self.c1.is_deleted)

    def test_invalid_customer_bulk_action_and_partial_failure(self):
        bad_req = self._attach_admin(self.factory.post(
            '/api/admin-portal/customers/bulk-action/',
            {'action': 'ban', 'ids': [self.c1.id], 'ban_type': 'TEMPORARY', 'duration_hours': 24, 'reason': ''},
            format='json',
        ))
        with patch.object(CustomerBulkActionView, 'permission_classes', []):
            self.assertEqual(CustomerBulkActionView.as_view()(bad_req).status_code, 400)

        partial_req = self._attach_admin(self.factory.post(
            '/api/admin-portal/customers/bulk-action/',
            {'action': 'delete', 'ids': [self.c1.id, self.c_deleted.id]},
            format='json',
        ))
        with patch.object(CustomerBulkActionView, 'permission_classes', []), \
             patch('apps.admin_auth.mongo.get_admin_logs_collection'):
            resp = CustomerBulkActionView.as_view()(partial_req)
        self.assertEqual(resp.data['succeeded_count'], 1)
        self.assertEqual(resp.data['failed_count'], 1)

    def test_unauthorized_admin_cannot_bulk_act_on_customers(self):
        req = self.factory.post('/api/admin-portal/customers/bulk-action/', {'action': 'delete', 'ids': [self.c1.id]}, format='json')
        req.COOKIES['peekpage_admin_access'] = _make_token()
        with patch('apps.admin_auth.permissions.get_admin_collection') as mock_admin, \
             patch('apps.admin_auth.permissions.get_role', return_value={'id': 'product_manager', 'permissions': ['products']}), \
             patch('rest_framework.authentication.SessionAuthentication.enforce_csrf'):
            mock_admin.return_value.find_one.return_value = {
                '_id': 'a2', 'username': 'limited_admin', 'role': 'admin', 'admin_role': 'product_manager', 'is_active': True, 'token_version': 1,
            }
            resp = CustomerBulkActionView.as_view()(req)
        self.assertEqual(resp.status_code, 403)
        self.c1.refresh_from_db()
        self.assertFalse(self.c1.is_deleted)


class ProductsBulkActionsTests(_BaseBulkTestCase):
    def setUp(self):
        super().setUp()
        self.cat_cinema = Category.objects.create(name_en='Cinema', slug='cinema-bulk')
        self.cat_music = Category.objects.create(name_en='Music', slug='music-bulk')
        self.p1 = Poster.objects.create(
            title='Prod 1', description='D1', base_price=Decimal('300.00'), stock=10,
            category='Cinema', category_fk=self.cat_cinema, is_active=True,
        )
        self.p2 = Poster.objects.create(
            title='Prod 2', description='D2', base_price=Decimal('400.00'), stock=8,
            category='Cinema', category_fk=self.cat_cinema, is_active=True,
        )
        self.p_archived = Poster.objects.create(
            title='Prod Arch', description='D3', base_price=Decimal('200.00'), stock=2,
            category='Cinema', category_fk=self.cat_cinema, is_archived=True, is_active=False,
        )

    def test_valid_product_bulk_actions_persist_on_refresh_and_log(self):
        req = self._attach_admin(self.factory.post(
            '/api/products/manage/bulk-action/',
            {'action': 'change_category', 'ids': [self.p1.id, self.p2.id], 'category': 'Music'},
            format='json',
        ))
        with patch.object(AdminPosterBulkActionView, 'permission_classes', []), \
             patch('apps.admin_auth.mongo.get_admin_logs_collection') as mock_mongo:
            mock_insert = Mock()
            mock_mongo.return_value.insert_one = mock_insert
            resp = AdminPosterBulkActionView.as_view()(req)

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data['succeeded_count'], 2)
        self.assertTrue(mock_insert.called)
        self.assertEqual(mock_insert.call_args[0][0]['action'], 'PRODUCT_BULK_ACTION')

        # Refresh product list via GET
        list_req = self._attach_admin(self.factory.get('/api/products/manage/'))
        with patch.object(AdminPosterListCreateView, 'permission_classes', []):
            list_resp = AdminPosterListCreateView.as_view()(list_req)
        results = list_resp.data if isinstance(list_resp.data, list) else list_resp.data.get('results', [])
        cats_by_id = {row['id']: row['category'] for row in results}
        self.assertEqual(cats_by_id[self.p1.id], 'Music')
        self.assertEqual(cats_by_id[self.p2.id], 'Music')

    def test_invalid_product_bulk_action_and_partial_failure(self):
        bad_req = self._attach_admin(self.factory.post(
            '/api/products/manage/bulk-action/',
            {'action': 'update_flags', 'ids': [self.p1.id]},
            format='json',
        ))
        with patch.object(AdminPosterBulkActionView, 'permission_classes', []):
            self.assertEqual(AdminPosterBulkActionView.as_view()(bad_req).status_code, 400)

        partial_req = self._attach_admin(self.factory.post(
            '/api/products/manage/bulk-action/',
            {'action': 'activate', 'ids': [self.p1.id, self.p_archived.id]},
            format='json',
        ))
        with patch.object(AdminPosterBulkActionView, 'permission_classes', []), \
             patch('apps.admin_auth.mongo.get_admin_logs_collection'):
            resp = AdminPosterBulkActionView.as_view()(partial_req)
        self.assertEqual(resp.data['succeeded_count'], 1)
        self.assertEqual(resp.data['failed_count'], 1)

    def test_unauthorized_admin_cannot_bulk_act_on_products(self):
        req = self.factory.post('/api/products/manage/bulk-action/', {'action': 'deactivate', 'ids': [self.p1.id]}, format='json')
        req.COOKIES['peekpage_admin_access'] = _make_token()
        with patch('apps.admin_auth.permissions.get_admin_collection') as mock_admin, \
             patch('apps.admin_auth.permissions.get_role', return_value={'id': 'order_manager', 'permissions': ['orders']}), \
             patch('rest_framework.authentication.SessionAuthentication.enforce_csrf'):
            mock_admin.return_value.find_one.return_value = {
                '_id': 'a2', 'username': 'limited_admin', 'role': 'admin', 'admin_role': 'order_manager', 'is_active': True, 'token_version': 1,
            }
            resp = AdminPosterBulkActionView.as_view()(req)
        self.assertEqual(resp.status_code, 403)
        self.p1.refresh_from_db()
        self.assertTrue(self.p1.is_active)


class InventoryBulkActionsTests(_BaseBulkTestCase):
    def setUp(self):
        super().setUp()
        self.p1 = Poster.objects.create(title='Inv 1', description='D1', base_price=Decimal('300.00'), stock=10, category='Cinema')
        self.p2 = Poster.objects.create(title='Inv 2', description='D2', base_price=Decimal('400.00'), stock=5, category='Cinema')
        self.p_archived = Poster.objects.create(
            title='Inv Arch', description='D3', base_price=Decimal('200.00'), stock=5, category='Cinema', is_archived=True, is_active=False,
        )

    def test_valid_bulk_adjust_and_correction_persist_on_refresh_and_log(self):
        req = self._attach_admin(self.factory.post(
            '/api/admin-portal/inventory/bulk-adjust/',
            {
                'movement_type': 'PURCHASE',
                'reason': 'Restock delivery',
                'items': [
                    {'poster_id': self.p1.id, 'quantity_change': 5},
                    {'poster_id': self.p2.id, 'target_stock': 14},
                ],
            },
            format='json',
        ))
        with patch.object(InventoryBulkAdjustView, 'permission_classes', []), \
             patch('apps.admin_auth.mongo.get_admin_logs_collection') as mock_mongo:
            mock_insert = Mock()
            mock_mongo.return_value.insert_one = mock_insert
            resp = InventoryBulkAdjustView.as_view()(req)

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data['succeeded_count'], 2)
        self.assertEqual(mock_insert.call_count, 2)
        self.assertEqual(mock_insert.call_args[0][0]['action'], 'STOCK_ADJUSTED')

        # Refresh inventory products list via GET
        list_req = self._attach_admin(self.factory.get('/api/admin-portal/inventory/products/'))
        with patch.object(InventoryProductListView, 'permission_classes', []):
            list_resp = InventoryProductListView.as_view()(list_req)
        results = list_resp.data if isinstance(list_resp.data, list) else list_resp.data.get('results', [])
        stock_by_id = {row['id']: row['stock'] for row in results}
        self.assertEqual(stock_by_id[self.p1.id], 15)
        self.assertEqual(stock_by_id[self.p2.id], 14)
        self.assertTrue(StockMovement.objects.filter(poster=self.p1, quantity_change=5, running_balance=15).exists())
        self.assertTrue(StockMovement.objects.filter(poster=self.p2, quantity_change=9, running_balance=14).exists())

    def test_invalid_inventory_bulk_adjust_and_partial_failure(self):
        bad_req = self._attach_admin(self.factory.post(
            '/api/admin-portal/inventory/bulk-adjust/',
            {'movement_type': 'ADJUSTMENT', 'reason': '', 'items': [{'poster_id': self.p1.id, 'quantity_change': 2}]},
            format='json',
        ))
        with patch.object(InventoryBulkAdjustView, 'permission_classes', []):
            self.assertEqual(InventoryBulkAdjustView.as_view()(bad_req).status_code, 400)

        partial_req = self._attach_admin(self.factory.post(
            '/api/admin-portal/inventory/bulk-adjust/',
            {
                'movement_type': 'ADJUSTMENT',
                'reason': 'Audit adjustment',
                'items': [
                    {'poster_id': self.p1.id, 'quantity_change': 3},
                    {'poster_id': self.p2.id, 'quantity_change': -50},
                    {'poster_id': self.p_archived.id, 'quantity_change': 2},
                ],
            },
            format='json',
        ))
        with patch.object(InventoryBulkAdjustView, 'permission_classes', []), \
             patch('apps.admin_auth.mongo.get_admin_logs_collection'):
            resp = InventoryBulkAdjustView.as_view()(partial_req)
        self.assertEqual(resp.data['succeeded_count'], 1)
        self.assertEqual(resp.data['failed_count'], 2)
        self.p1.refresh_from_db()
        self.p2.refresh_from_db()
        self.assertEqual(self.p1.stock, 13)
        self.assertEqual(self.p2.stock, 5)

    def test_unauthorized_admin_cannot_bulk_adjust_inventory(self):
        req = self.factory.post(
            '/api/admin-portal/inventory/bulk-adjust/',
            {'movement_type': 'ADJUSTMENT', 'reason': 'Test', 'items': [{'poster_id': self.p1.id, 'quantity_change': 1}]},
            format='json',
        )
        req.COOKIES['peekpage_admin_access'] = _make_token()
        with patch('apps.admin_auth.permissions.get_admin_collection') as mock_admin, \
             patch('apps.admin_auth.permissions.get_role', return_value={'id': 'order_manager', 'permissions': ['orders']}), \
             patch('rest_framework.authentication.SessionAuthentication.enforce_csrf'):
            mock_admin.return_value.find_one.return_value = {
                '_id': 'a2', 'username': 'limited_admin', 'role': 'admin', 'admin_role': 'order_manager', 'is_active': True, 'token_version': 1,
            }
            resp = InventoryBulkAdjustView.as_view()(req)
        self.assertEqual(resp.status_code, 403)
        self.p1.refresh_from_db()
        self.assertEqual(self.p1.stock, 10)
