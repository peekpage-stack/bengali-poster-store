"""
Notifications & Alerts Test Suite
---------------------------------
Tests notification types, filtering, unread counts, read/unread toggling,
mark-all-as-read, deletion, stock alert triggers, and strict verified
customer email delivery (never pretending unconfirmed sends succeeded).
"""

from unittest.mock import Mock, patch
from django.test import SimpleTestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIRequestFactory

from apps.notifications.models import Notification, NotificationType
from apps.notifications.services import (
    CustomerNotificationError,
    notify_stock_level,
    send_customer_email,
)
from apps.notifications.views import (
    NotificationListView,
    NotificationDetailView,
    NotificationReadAllView,
    NotificationUnreadCountView,
    NotificationSendCustomerView,
)


class NotificationCenterTests(SimpleTestCase):
    def setUp(self):
        self.factory = APIRequestFactory()
        self.admin_user = {'username': 'superadmin', 'role': 'admin'}
        self.perm_patcher = patch(
            'apps.admin_auth.permissions.IsMongoDBAdminAuthenticated.has_permission',
            return_value=True,
        )
        self.perm_patcher.start()
        self.addCleanup(self.perm_patcher.stop)

    def test_all_required_notification_types_defined(self):
        expected = {
            'NEW_ORDER',
            'NEW_CUSTOMER',
            'PAYMENT_SUCCESS',
            'PAYMENT_FAILED',
            'LOW_STOCK',
            'OUT_OF_STOCK',
            'REFUND_REQUEST',
            'PAYMENT_REFUND',
            'ORDER_CANCELLED',
            'FAILED_DELIVERY',
        }
        defined = {choice[0] for choice in NotificationType.choices}
        self.assertTrue(expected.issubset(defined))

    def test_unread_count_view(self):
        with patch.object(Notification.objects, 'filter') as mock_filter:
            mock_filter.return_value.count.return_value = 7
            request = self.factory.get('/api/admin-portal/notifications/unread-count/')
            request.admin_user = self.admin_user
            view = NotificationUnreadCountView.as_view()
            response = view(request)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.data['unread_count'], 7)

    def test_mark_read_unread_patch_view(self):
        fake_notif = Mock(id=10, is_read=False)
        fake_notif.save = Mock()
        with patch.object(NotificationDetailView, 'get_object', return_value=fake_notif):
            with patch('apps.admin_auth.mongo.get_admin_logs_collection'):
                request = self.factory.patch(
                    '/api/admin-portal/notifications/10/',
                    {'is_read': True},
                    format='json',
                )
                request.admin_user = self.admin_user
                view = NotificationDetailView.as_view()
                response = view(request, pk=10)
                self.assertEqual(response.status_code, 200)
                self.assertTrue(response.data['is_read'])
                self.assertTrue(fake_notif.is_read)
                fake_notif.save.assert_called_once_with(update_fields=['is_read'])

    def test_delete_notification_view(self):
        fake_notif = Mock(id=11)
        fake_notif.delete = Mock()
        with patch.object(NotificationDetailView, 'get_object', return_value=fake_notif):
            with patch('apps.admin_auth.mongo.get_admin_logs_collection'):
                request = self.factory.delete('/api/admin-portal/notifications/11/')
                request.admin_user = self.admin_user
                view = NotificationDetailView.as_view()
                response = view(request, pk=11)
                self.assertEqual(response.status_code, 204)
                fake_notif.delete.assert_called_once()

    def test_mark_all_as_read_view(self):
        with patch.object(Notification.objects, 'filter') as mock_filter:
            mock_filter.return_value.update.return_value = 5
            with patch('apps.admin_auth.mongo.get_admin_logs_collection'):
                request = self.factory.patch('/api/admin-portal/notifications/read-all/')
                request.admin_user = self.admin_user
                view = NotificationReadAllView.as_view()
                response = view(request)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.data['updated_count'], 5)
                self.assertEqual(response.data['unread_count'], 0)

    def test_notify_stock_level_triggers_low_and_out_of_stock(self):
        with patch('apps.notifications.services.Notification.objects.create') as mock_create:
            # Out of stock
            p_out = Mock(id=1, title='Charulata', sku='PST-01', stock=0, low_stock_threshold=5)
            notify_stock_level(p_out, actor='SYSTEM')
            self.assertEqual(mock_create.call_args[1]['notification_type'], NotificationType.OUT_OF_STOCK)

            # Low stock
            mock_create.reset_mock()
            p_low = Mock(id=2, title='Apur Sansar', sku='PST-02', stock=3, low_stock_threshold=5)
            notify_stock_level(p_low, actor='SYSTEM')
            self.assertEqual(mock_create.call_args[1]['notification_type'], NotificationType.LOW_STOCK)

            # Healthy stock
            mock_create.reset_mock()
            p_ok = Mock(id=3, title='Devi', sku='PST-03', stock=25, low_stock_threshold=5)
            notify_stock_level(p_ok, actor='SYSTEM')
            mock_create.assert_not_called()

    def test_send_customer_rejects_unconfigured_sms_and_whatsapp(self):
        for channel in ('sms', 'whatsapp'):
            with self.assertRaises(CustomerNotificationError) as ctx:
                send_customer_email(
                    to_email='customer@example.com',
                    subject='Order update',
                    text_body='Your order shipped',
                    channel=channel,
                )
            self.assertEqual(ctx.exception.code, 'provider_not_configured')

    @override_settings(EMAIL_BACKEND='django.core.mail.backends.dummy.EmailBackend')
    def test_send_customer_rejects_dummy_email_backend(self):
        with self.assertRaises(CustomerNotificationError) as ctx:
            send_customer_email(
                to_email='customer@example.com',
                subject='Test',
                text_body='Body',
            )
        self.assertEqual(ctx.exception.code, 'provider_not_configured')

    @override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
    def test_send_customer_email_fails_when_provider_returns_zero(self):
        with patch('django.core.mail.EmailMultiAlternatives.send', return_value=0):
            with self.assertRaises(CustomerNotificationError) as ctx:
                send_customer_email(
                    to_email='customer@example.com',
                    subject='Test',
                    text_body='Body',
                )
            self.assertEqual(ctx.exception.code, 'email_not_confirmed')

    @override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
    def test_send_customer_email_view_succeeds_only_on_confirmation(self):
        with patch('django.core.mail.EmailMultiAlternatives.send', return_value=1):
            with patch('apps.notifications.services.Notification.objects.create'):
                request = self.factory.post(
                    '/api/admin-portal/notifications/send-customer/',
                    {
                        'email': 'buyer@example.com',
                        'subject': 'Order #101 Update',
                        'message': 'Your poster is ready.',
                    },
                    format='json',
                )
                request.admin_user = self.admin_user
                view = NotificationSendCustomerView.as_view()
                response = view(request)
                self.assertEqual(response.status_code, 200)
                self.assertTrue(response.data['confirmed'])
                self.assertEqual(response.data['recipient'], 'buyer@example.com')
