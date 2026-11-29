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
        fake_user.orders.exclude.return_value.aggregate.return_value = {'sum': None}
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
        fake_user.orders.exclude.return_value.aggregate.return_value = {'sum': None}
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
        fake_user.orders.exclude.return_value.aggregate.return_value = {'sum': None}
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
            mock_all.return_value.prefetch_related.return_value.order_by.return_value = mock_qs
            mock_qs.filter.return_value = [fake_user]

            view = CustomerExportCsvView.as_view()
            response = view(request)

            self.assertEqual(response.status_code, 200)
            self.assertEqual(response['Content-Type'], 'text/csv; charset=utf-8')
            content = response.content.decode('utf-8')
            self.assertIn('Customer ID,Full Name,Email,Phone,Status', content)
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
