"""
Customer Admin API & Ban Expiry Unit Tests
------------------------------------------
Tests the customer management APIs, ban expiration logic, soft deletion,
restoration, internal admin notes, CSV export, and login blocks.
"""

from unittest.mock import Mock, patch
from django.test import SimpleTestCase, TestCase
from django.utils import timezone
from rest_framework.test import APIRequestFactory

from apps.accounts.models import User, CustomerBanHistory
from apps.accounts.serializers import CustomerBanSerializer
from apps.accounts.admin_views import (
    CustomerListCreateView,
    CustomerDetailView,
    CustomerRestoreView,
    CustomerBanCreateView,
    CustomerUnbanDirectView,
    CustomerExportCsvView,
)
from apps.accounts.views import LoginView


class CustomerModelBanLogicTests(SimpleTestCase):
    def test_active_permanent_ban(self):
        user = User(id=1, email='user@test.com', is_active=True, is_deleted=False)
        ban = Mock(
            id=10,
            ban_type='PERMANENT',
            reason='Fraudulent chargebacks',
            banned_at=timezone.now(),
            expires_at=None,
            unbanned_at=None,
        )

        mock_qs = Mock()
        mock_qs.filter.return_value = mock_qs
        mock_qs.order_by.return_value = mock_qs
        mock_qs.first.return_value = ban

        with patch.object(User, 'ban_history', mock_qs):
            self.assertEqual(user.get_active_ban(), ban)
            self.assertTrue(user.is_banned)
            self.assertEqual(user.account_status, 'BANNED_PERMANENT')

    def test_active_temporary_ban(self):
        user = User(id=2, email='temp@test.com', is_active=True, is_deleted=False)
        future = timezone.now() + timezone.timedelta(days=3)
        ban = Mock(
            id=11,
            ban_type='TEMPORARY',
            reason='Spamming reviews',
            banned_at=timezone.now(),
            expires_at=future,
            unbanned_at=None,
        )

        mock_qs = Mock()
        mock_qs.filter.return_value = mock_qs
        mock_qs.order_by.return_value = mock_qs
        mock_qs.first.return_value = ban

        with patch.object(User, 'ban_history', mock_qs):
            self.assertEqual(user.get_active_ban(), ban)
            self.assertTrue(user.is_banned)
            self.assertEqual(user.account_status, 'BANNED_TEMPORARY')

    def test_auto_expired_temporary_ban(self):
        user = User(id=3, email='expired@test.com', is_active=True, is_deleted=False)
        mock_qs = Mock()
        mock_qs.filter.return_value = mock_qs
        mock_qs.order_by.return_value = mock_qs
        mock_qs.first.return_value = None

        with patch.object(User, 'ban_history', mock_qs):
            self.assertIsNone(user.get_active_ban())
            self.assertFalse(user.is_banned)
            self.assertEqual(user.account_status, 'ACTIVE')

    def test_manually_unbanned_record(self):
        user = User(id=4, email='unbanned@test.com', is_active=True, is_deleted=False)
        mock_qs = Mock()
        mock_qs.filter.return_value = mock_qs
        mock_qs.order_by.return_value = mock_qs
        mock_qs.first.return_value = None

        with patch.object(User, 'ban_history', mock_qs):
            self.assertIsNone(user.get_active_ban())
            self.assertFalse(user.is_banned)
            self.assertEqual(user.account_status, 'ACTIVE')

    def test_soft_deleted_account_status(self):
        user = User(id=5, email='deleted@test.com', is_active=False, is_deleted=True, deleted_at=timezone.now())
        self.assertEqual(user.account_status, 'DELETED')


class CustomerBanSerializerTests(SimpleTestCase):
    def test_ban_serializer_validation(self):
        # Missing reason
        s = CustomerBanSerializer(data={'user_id': 1, 'ban_type': 'PERMANENT'})
        self.assertFalse(s.is_valid())
        self.assertIn('reason', s.errors)

        # Invalid ban_type
        s2 = CustomerBanSerializer(data={'user_id': 1, 'ban_type': 'FOREVER', 'reason': 'test'})
        self.assertFalse(s2.is_valid())
        self.assertIn('ban_type', s2.errors)

        # Valid with duration_hours
        s3 = CustomerBanSerializer(data={
            'user_id': 1,
            'ban_type': 'TEMPORARY',
            'duration_hours': 72,
            'reason': 'Abusive language',
        })
        self.assertTrue(s3.is_valid())

        # Valid with custom expires_at
        future_iso = (timezone.now() + timezone.timedelta(days=14)).isoformat()
        s4 = CustomerBanSerializer(data={
            'user_id': 1,
            'ban_type': 'TEMPORARY',
            'expires_at': future_iso,
            'reason': 'Custom duration ban',
        })
        self.assertTrue(s4.is_valid())


class CustomerAdminApiViewTests(TestCase):
    def setUp(self):
        self.factory = APIRequestFactory()
        self.admin_user = {'username': 'superadmin', 'role': 'admin'}
        self.perm_patcher = patch(
            'apps.admin_auth.permissions.IsMongoDBAdminAuthenticated.has_permission',
            return_value=True,
        )
        self.perm_patcher.start()
        self.addCleanup(self.perm_patcher.stop)

    def test_customer_detail_patch_admin_notes(self):
        now = timezone.now()
        fake_user = Mock(
            id=10,
            pk=10,
            full_name='Apurba Roy',
            email='apurba@example.com',
            phone='01700000000',
            admin_notes='Initial note',
            is_active=True,
            is_deleted=False,
            deleted_at=None,
            created_at=now,
            updated_at=now,
            account_status='ACTIVE',
            is_banned=False,
            orders=Mock(),
            ban_history=Mock(),
        )
        fake_user.orders.count.return_value = 0
        fake_user.orders.all.return_value = []
        fake_user.orders.exclude.return_value.aggregate.return_value = {'sum': None}
        fake_user.guardian = None
        order_qs_mock = Mock()
        order_qs_mock.first.return_value = None
        order_qs_mock.__iter__ = Mock(return_value=iter([]))
        order_qs_mock.__getitem__ = Mock(return_value=[])
        fake_user.orders.order_by.return_value = order_qs_mock
        fake_user.ban_history.all.return_value.order_by.return_value = []
        fake_user.get_active_ban.return_value = None

        request = self.factory.patch(
            '/api/admin-portal/customers/10/',
            {'admin_notes': 'VIP collector of Satyajit Ray posters'},
            format='json',
        )
        request.admin_user = self.admin_user

        with patch.object(CustomerDetailView, 'get_object', return_value=fake_user), \
             patch('apps.admin_auth.mongo.get_admin_logs_collection') as mock_mongo:
            mock_mongo.return_value.insert_one = Mock()

            view = CustomerDetailView.as_view()
            response = view(request, pk=10)

            self.assertEqual(response.status_code, 200)
            fake_user.save.assert_called_once()
            self.assertEqual(fake_user.admin_notes, 'VIP collector of Satyajit Ray posters')

    def test_customer_soft_delete_and_undo_registration(self):
        fake_user = Mock(
            id=15,
            pk=15,
            full_name='Satyajit Roy',
            email='satyajit@example.com',
            is_active=True,
            is_deleted=False,
            save=Mock(),
        )

        request = self.factory.delete('/api/admin-portal/customers/15/')
        request.admin_user = self.admin_user

        with patch.object(CustomerDetailView, 'get_object', return_value=fake_user), \
             patch('apps.undo.models.UndoAction.objects.create') as mock_undo, \
             patch('apps.admin_auth.mongo.get_admin_logs_collection') as mock_mongo:
            mock_mongo.return_value.insert_one = Mock()

            view = CustomerDetailView.as_view()
            response = view(request, pk=15)

            self.assertEqual(response.status_code, 200)
            self.assertTrue(fake_user.is_deleted)
            self.assertFalse(fake_user.is_active)
            self.assertIsNotNone(fake_user.deleted_at)
            fake_user.save.assert_called_once()
            mock_undo.assert_called_once()
            self.assertIn('undo', response.data)
            self.assertEqual(response.data['undo']['expires_in_seconds'], 5)

    def test_customer_restore_view(self):
        now = timezone.now()
        fake_user = Mock(
            id=15,
            pk=15,
            full_name='Satyajit Roy',
            email='satyajit@example.com',
            phone='01711111111',
            is_active=False,
            is_deleted=True,
            deleted_at=now,
            created_at=now,
            updated_at=now,
            account_status='ACTIVE',
            is_banned=False,
            admin_notes='',
            orders=Mock(),
            ban_history=Mock(),
            save=Mock(),
        )
        fake_user.orders.count.return_value = 0
        fake_user.orders.all.return_value = []
        fake_user.orders.exclude.return_value.aggregate.return_value = {'sum': None}
        fake_user.guardian = None
        order_qs_mock = Mock()
        order_qs_mock.first.return_value = None
        order_qs_mock.__iter__ = Mock(return_value=iter([]))
        order_qs_mock.__getitem__ = Mock(return_value=[])
        fake_user.orders.order_by.return_value = order_qs_mock
        fake_user.ban_history.all.return_value.order_by.return_value = []
        fake_user.get_active_ban.return_value = None

        request = self.factory.post('/api/admin-portal/customers/15/restore/')
        request.admin_user = self.admin_user

        with patch('apps.accounts.models.User.objects.get', return_value=fake_user), \
             patch('apps.admin_auth.mongo.get_admin_logs_collection') as mock_mongo:
            mock_mongo.return_value.insert_one = Mock()

            view = CustomerRestoreView.as_view()
            response = view(request, pk=15)

            self.assertEqual(response.status_code, 200)
            self.assertFalse(fake_user.is_deleted)
            self.assertTrue(fake_user.is_active)
            self.assertIsNone(fake_user.deleted_at)
            fake_user.save.assert_called_once()

    def test_customer_ban_create_and_direct_unban(self):
        now = timezone.now()
        fake_user = Mock(
            id=20,
            pk=20,
            full_name='Bad Actor',
            email='badactor@example.com',
            phone='01722222222',
            is_deleted=False,
            deleted_at=None,
            is_active=True,
            created_at=now,
            updated_at=now,
            account_status='BANNED_TEMPORARY',
            is_banned=True,
            ban_history=Mock(),
            orders=Mock(),
        )
        fake_user.ban_history.filter.return_value.update = Mock()
        fake_user.ban_history.filter.return_value.values_list.return_value = []

        fake_ban = Mock(
            id=55,
            pk=55,
            user=fake_user,
            user_id=20,
            ban_type='TEMPORARY',
            get_ban_type_display=Mock(return_value='Temporary Ban'),
            reason='Fraud attempt',
            banned_by='superadmin',
            banned_at=now,
            expires_at=now + timezone.timedelta(hours=24),
            unbanned_at=None,
            unbanned_by=None,
            is_active=True,
            save=Mock(),
        )

        # 1. Ban customer
        request = self.factory.post(
            '/api/admin-portal/customers/ban/',
            {
                'user_id': 20,
                'ban_type': 'TEMPORARY',
                'duration_hours': 24,
                'reason': 'Fraud attempt',
            },
            format='json',
        )
        request.admin_user = self.admin_user

        with patch('apps.accounts.models.User.objects.get', return_value=fake_user), \
             patch('apps.accounts.models.CustomerBanHistory.objects.create', return_value=fake_ban), \
             patch('apps.accounts.serializers.CustomerBanHistorySerializer.to_representation', return_value={'id': 55, 'ban_type': 'TEMPORARY'}), \
             patch('apps.undo.models.UndoAction.objects.create') as mock_undo, \
             patch('apps.admin_auth.mongo.get_admin_logs_collection') as mock_mongo:
            mock_mongo.return_value.insert_one = Mock()

            view = CustomerBanCreateView.as_view()
            response = view(request)

            self.assertEqual(response.status_code, 201)
            mock_undo.assert_called_once()
            self.assertIn('undo', response.data)

        # 2. Direct unban customer
        unban_request = self.factory.post('/api/admin-portal/customers/20/unban/')
        unban_request.admin_user = self.admin_user

        fake_user.ban_history.filter.return_value = [fake_ban]
        fake_user.orders.count.return_value = 0
        fake_user.orders.all.return_value = []
        fake_user.orders.exclude.return_value.aggregate.return_value = {'sum': None}
        fake_user.guardian = None
        order_qs_mock = Mock()
        order_qs_mock.first.return_value = None
        order_qs_mock.__iter__ = Mock(return_value=iter([]))
        order_qs_mock.__getitem__ = Mock(return_value=[])
        fake_user.orders.order_by.return_value = order_qs_mock
        fake_user.ban_history.all.return_value.order_by.return_value = []
        fake_user.get_active_ban.return_value = None

        with patch('apps.accounts.models.User.objects.get', return_value=fake_user), \
             patch('apps.admin_auth.mongo.get_admin_logs_collection') as mock_mongo:
            mock_mongo.return_value.insert_one = Mock()

            view = CustomerUnbanDirectView.as_view()
            unban_resp = view(unban_request, pk=20)

            self.assertEqual(unban_resp.status_code, 200)
            self.assertIsNotNone(fake_ban.unbanned_at)
            fake_ban.save.assert_called_once()

    def test_customer_export_csv_view(self):
        now = timezone.now()
        fake_user = Mock(
            id=1,
            full_name='Rabindranath Tagore',
            email='tagore@example.com',
            phone='01700000001',
            account_status='ACTIVE',
            created_at=now,
            admin_notes='Noble customer',
            orders=Mock(),
        )
        fake_order = Mock(total_amount=1500, status='DELIVERED', created_at=now)
        order_list = [fake_order]
        fake_orders_mock = Mock()
        fake_orders_mock.all.return_value = order_list
        fake_orders_mock.count.return_value = 1
        fake_orders_mock.order_by.return_value.first.return_value = fake_order
        fake_user.orders = fake_orders_mock

        request = self.factory.get('/api/admin-portal/customers/export.csv')
        request.admin_user = self.admin_user

        with patch('apps.accounts.models.User.objects.all') as mock_all, \
             patch('apps.accounts.models.CustomerBanHistory.objects.filter') as mock_ban_filter:
            mock_ban_filter.return_value.filter.return_value.values_list.return_value = []
            mock_qs = Mock()
            mock_qs.filter.return_value = mock_qs
            mock_qs.distinct.return_value = mock_qs
            mock_qs.order_by.return_value = [fake_user]
            mock_all.return_value.select_related.return_value.prefetch_related.return_value = mock_qs
            fake_user.guardian = None
            fake_order.id = 101
            fake_order.full_name = 'Rabindranath Tagore'
            fake_order.phone = '01700000001'
            fake_order.address = 'Shantiniketan'
            fake_order.billing_address = ''
            fake_order.city = 'Bolpur'
            fake_order.pincode = '731204'

            view = CustomerExportCsvView.as_view()
            response = view(request)

            self.assertEqual(response.status_code, 200)
            self.assertEqual(response['Content-Type'], 'text/csv; charset=utf-8')
            self.assertIn('peekpage_customers_', response['Content-Disposition'])
            content = b''.join(response.streaming_content).decode('utf-8')
            self.assertTrue(content.startswith('\ufeff'))
            self.assertIn('Customer ID,Full Name,Email,Phone Number', content)
            self.assertIn('Rabindranath Tagore', content)
            self.assertIn('tagore@example.com', content)


class CustomerBanLoginBlockTests(SimpleTestCase):
    def setUp(self):
        self.factory = APIRequestFactory()

    def test_login_rejected_for_banned_user(self):
        fake_user = Mock(
            id=99,
            email='banned@example.com',
            is_active=True,
            is_deleted=False,
            is_banned=True,
            check_password=Mock(return_value=True),
        )
        fake_ban = Mock(
            ban_type='TEMPORARY',
            get_ban_type_display=Mock(return_value='Temporary Ban'),
            reason='Suspicious credit card activity',
            expires_at=timezone.now() + timezone.timedelta(days=7),
        )
        fake_user.get_active_ban.return_value = fake_ban

        request = self.factory.post(
            '/api/auth/login/',
            {'identifier': 'banned@example.com', 'password': 'secretpassword'},
            format='json',
        )

        with patch('apps.accounts.models.User.objects.filter') as mock_filter, \
             patch.object(LoginView, 'throttle_classes', []):
            mock_filter.return_value.first.return_value = fake_user

            view = LoginView.as_view()
            response = view(request)

            self.assertEqual(response.status_code, 403)
            self.assertIn('suspended', response.data['error'])
            self.assertIn('Suspicious credit card activity', response.data['error'])

    def test_login_rejected_for_deleted_user(self):
        fake_user = Mock(
            id=98,
            email='deleted@example.com',
            is_active=False,
            is_deleted=True,
            check_password=Mock(return_value=True),
        )

        request = self.factory.post(
            '/api/auth/login/',
            {'identifier': 'deleted@example.com', 'password': 'secretpassword'},
            format='json',
        )

        with patch('apps.accounts.models.User.objects.filter') as mock_filter, \
             patch.object(LoginView, 'throttle_classes', []):
            mock_filter.return_value.first.return_value = fake_user

            view = LoginView.as_view()
            response = view(request)

            self.assertEqual(response.status_code, 403)
            self.assertIn('inactive or has been closed', response.data['error'])


class CustomerSoftDeleteIntegrationTests(TestCase):
    """
    Real-database integration tests for customer soft deletion, listing exclusion,
    order preservation, 5-second undo restoration, and permission checks.
    """

    def setUp(self):
        self.factory = APIRequestFactory()
        self.customer = User.objects.create_user(
            email='realcustomer@example.com',
            phone='9876543210',
            full_name='Real Customer',
            password='password123',
        )
        self.admin_user = {'_id': 'admin-id-1', 'username': 'superadmin', 'role': 'superadmin'}
        self.admin_role = {'id': 'super_admin', 'permissions': ['customers']}

    def _attach_admin(self, request, role=None):
        request.admin_user = self.admin_user
        request.admin_role = role or self.admin_role
        return request

    def test_soft_delete_persists_in_database_and_hides_from_listing(self):
        from apps.undo.models import UndoAction

        delete_req = self._attach_admin(
            self.factory.delete(f'/api/admin-portal/customers/{self.customer.id}/')
        )
        with patch.object(CustomerDetailView, 'permission_classes', []), \
             patch('apps.admin_auth.mongo.get_admin_logs_collection') as mock_mongo:
            mock_mongo.return_value.insert_one = Mock()
            response = CustomerDetailView.as_view()(delete_req, pk=self.customer.id)

        self.assertEqual(response.status_code, 200)
        self.assertIn('undo', response.data)

        self.customer.refresh_from_db()
        self.assertTrue(self.customer.is_deleted)
        self.assertFalse(self.customer.is_active)
        self.assertIsNotNone(self.customer.deleted_at)
        self.assertTrue(
            UndoAction.objects.filter(
                action_id=response.data['undo']['action_id'],
                action_type='CUSTOMER_DELETE',
                affected_record_id=str(self.customer.id),
            ).exists()
        )

        # Normal listing excludes deleted customer
        list_req = self._attach_admin(self.factory.get('/api/admin-portal/customers/'))
        with patch.object(CustomerListCreateView, 'permission_classes', []):
            list_resp = CustomerListCreateView.as_view()(list_req)
        self.assertEqual(list_resp.status_code, 200)
        listed_ids = [item['id'] for item in list_resp.data['results']]
        self.assertNotIn(self.customer.id, listed_ids)

        # Deleted filter includes deleted customer
        deleted_list_req = self._attach_admin(
            self.factory.get('/api/admin-portal/customers/?status=deleted&include_deleted=true')
        )
        with patch.object(CustomerListCreateView, 'permission_classes', []):
            deleted_list_resp = CustomerListCreateView.as_view()(deleted_list_req)
        self.assertEqual(deleted_list_resp.status_code, 200)
        deleted_ids = [item['id'] for item in deleted_list_resp.data['results']]
        self.assertIn(self.customer.id, deleted_ids)

    def test_soft_delete_preserves_orders_and_order_items(self):
        from decimal import Decimal
        from apps.orders.models import Order, OrderItem
        from apps.products.models import Poster

        poster = Poster.objects.create(
            title='Satyajit Poster',
            description='Classic cinema poster',
            base_price=Decimal('499.00'),
            stock=10,
            category='Cinema',
        )
        order = Order.objects.create(
            user=self.customer,
            full_name='Real Customer',
            phone='9876543210',
            address='123 College Street',
            city='Kolkata',
            pincode='700073',
            total_amount=Decimal('499.00'),
            status='DELIVERED',
            payment_status='PAID',
        )
        order_item = OrderItem.objects.create(
            order=order,
            poster=poster,
            price=Decimal('499.00'),
            quantity=1,
        )

        delete_req = self._attach_admin(
            self.factory.delete(f'/api/admin-portal/customers/{self.customer.id}/')
        )
        with patch.object(CustomerDetailView, 'permission_classes', []), \
             patch('apps.admin_auth.mongo.get_admin_logs_collection') as mock_mongo:
            mock_mongo.return_value.insert_one = Mock()
            response = CustomerDetailView.as_view()(delete_req, pk=self.customer.id)

        self.assertEqual(response.status_code, 200)
        self.assertTrue(Order.objects.filter(id=order.id, user_id=self.customer.id).exists())
        self.assertTrue(OrderItem.objects.filter(id=order_item.id, order_id=order.id).exists())

    def test_soft_delete_undo_restores_customer_in_database(self):
        from apps.undo.views import UndoActionView

        delete_req = self._attach_admin(
            self.factory.delete(f'/api/admin-portal/customers/{self.customer.id}/')
        )
        with patch.object(CustomerDetailView, 'permission_classes', []), \
             patch('apps.admin_auth.mongo.get_admin_logs_collection') as mock_mongo:
            mock_mongo.return_value.insert_one = Mock()
            del_resp = CustomerDetailView.as_view()(delete_req, pk=self.customer.id)

        action_id = del_resp.data['undo']['action_id']
        self.customer.refresh_from_db()
        self.assertTrue(self.customer.is_deleted)

        undo_req = self._attach_admin(
            self.factory.post(f'/api/admin-portal/undo/{action_id}/')
        )
        with patch.object(UndoActionView, 'permission_classes', []), \
             patch('apps.undo.views.get_admin_logs_collection') as mock_undo_mongo:
            mock_undo_mongo.return_value.insert_one = Mock()
            undo_resp = UndoActionView.as_view()(undo_req, action_id=action_id)

        self.assertEqual(undo_resp.status_code, 200)
        self.customer.refresh_from_db()
        self.assertFalse(self.customer.is_deleted)
        self.assertTrue(self.customer.is_active)
        self.assertIsNone(self.customer.deleted_at)

    def test_delete_without_permission_returns_403_and_does_not_delete(self):
        import jwt
        from django.conf import settings

        token = jwt.encode(
            {
                'username': 'limited_admin',
                'role': 'admin',
                'token_type': 'admin_access',
                'token_version': 1,
                'iss': 'peekpage-admin-auth',
                'aud': 'peekpage-admin-api',
                'exp': timezone.now() + timezone.timedelta(minutes=10),
                'iat': timezone.now(),
            },
            settings.ADMIN_JWT_SIGNING_KEY,
            algorithm='HS256',
        )

        delete_req = self.factory.delete(f'/api/admin-portal/customers/{self.customer.id}/')
        delete_req.COOKIES['peekpage_admin_access'] = token

        limited_admin_doc = {
            '_id': 'admin-limited',
            'username': 'limited_admin',
            'role': 'admin',
            'admin_role': 'product_manager',
            'is_active': True,
            'token_version': 1,
        }
        with patch('apps.admin_auth.permissions.get_admin_collection') as mock_admin_col, \
             patch('apps.admin_auth.permissions.get_role', return_value={'id': 'product_manager', 'permissions': ['products']}), \
             patch('rest_framework.authentication.SessionAuthentication.enforce_csrf'):
            mock_admin_col.return_value.find_one.return_value = limited_admin_doc
            response = CustomerDetailView.as_view()(delete_req, pk=self.customer.id)

        self.assertEqual(response.status_code, 403)
        self.customer.refresh_from_db()
        self.assertFalse(self.customer.is_deleted)
        self.assertTrue(self.customer.is_active)

    def test_double_delete_returns_400(self):
        self.customer.is_deleted = True
        self.customer.is_active = False
        self.customer.save(update_fields=['is_deleted', 'is_active'])

        delete_req = self._attach_admin(
            self.factory.delete(f'/api/admin-portal/customers/{self.customer.id}/')
        )
        with patch.object(CustomerDetailView, 'permission_classes', []):
            response = CustomerDetailView.as_view()(delete_req, pk=self.customer.id)

        self.assertEqual(response.status_code, 400)
        self.assertIn('error', response.data)

    def test_patch_customer_validates_and_normalizes_email_and_phone(self):
        other = User.objects.create_user(
            email='other@example.com',
            phone='9830099999',
            full_name='Other Customer',
            password='Password123!',
        )
        # Valid update with empty phone normalized to None
        valid_req = self._attach_admin(
            self.factory.patch(
                f'/api/admin-portal/customers/{self.customer.id}/',
                data={'full_name': 'Updated Name', 'email': 'UPDATED@example.com', 'phone': ''},
                format='json',
            )
        )
        with patch.object(CustomerDetailView, 'permission_classes', []), \
             patch('apps.admin_auth.mongo.get_admin_logs_collection'):
            resp = CustomerDetailView.as_view()(valid_req, pk=self.customer.id)

        self.assertEqual(resp.status_code, 200)
        self.customer.refresh_from_db()
        self.assertEqual(self.customer.full_name, 'Updated Name')
        self.assertEqual(self.customer.email, 'updated@example.com')
        self.assertIsNone(self.customer.phone)

        # Duplicate email rejected cleanly with 400 (not 500 IntegrityError)
        dup_req = self._attach_admin(
            self.factory.patch(
                f'/api/admin-portal/customers/{self.customer.id}/',
                data={'email': other.email},
                format='json',
            )
        )
        with patch.object(CustomerDetailView, 'permission_classes', []):
            dup_resp = CustomerDetailView.as_view()(dup_req, pk=self.customer.id)

        self.assertEqual(dup_resp.status_code, 400)
        self.assertIn('email', dup_resp.data)

        # Clearing both email and phone rejected with 400
        clear_req = self._attach_admin(
            self.factory.patch(
                f'/api/admin-portal/customers/{self.customer.id}/',
                data={'email': '', 'phone': ''},
                format='json',
            )
        )
        with patch.object(CustomerDetailView, 'permission_classes', []):
            clear_resp = CustomerDetailView.as_view()(clear_req, pk=self.customer.id)

        self.assertEqual(clear_resp.status_code, 400)
