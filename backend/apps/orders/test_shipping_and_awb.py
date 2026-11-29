"""
Shipping & Delivery Manual AWB and Customer Notification Unit Tests
-------------------------------------------------------------------
Verifies manual courier & AWB management, status update history with notes,
and customer notifications without automatic external integrations.
"""

from datetime import date
from decimal import Decimal
from unittest.mock import Mock, patch
from django.test import SimpleTestCase
from django.utils import timezone
from rest_framework.test import APIRequestFactory

from apps.orders.models import Order, OrderStatusHistory
from apps.orders.serializers import AdminOrderDeliveryUpdateSerializer
from apps.orders.services.fulfillment import update_order_fulfillment
from apps.orders.services.notifications import (
    send_shipping_notification,
    NotificationError,
)
from apps.orders.admin_views import (
    AdminPortalOrderCourierView,
    AdminPortalOrderStatusView,
    AdminPortalOrderNotifyCustomerView,
)


class ShippingAndAwbUnitTests(SimpleTestCase):
    def setUp(self):
        self.factory = APIRequestFactory()
        self.now = timezone.now()
        self.admin_user = {'username': 'orders-director', 'role': 'admin'}
        self.perm_patcher = patch(
            'apps.admin_auth.permissions.IsMongoDBAdminAuthenticated.has_permission',
            return_value=True,
        )
        self.perm_patcher.start()
        self.addCleanup(self.perm_patcher.stop)

    def test_serializer_accepts_dispatch_date_and_awb_alias(self):
        """Serializer accepts dispatch_date, maps awb_number -> tracking_number, and accepts status_note."""
        payload = {
            'expected_updated_at': self.now.isoformat(),
            'courier_name': 'Delhivery',
            'awb_number': 'DELHI-987654321',
            'tracking_url': 'https://delhivery.com/track/DELHI-987654321',
            'dispatch_date': '2026-11-29',
            'delivery_notes': 'Handle with care: framed poster artwork.',
            'status_note': 'Package handed to pickup agent.',
            'notify_customer': True,
        }
        serializer = AdminOrderDeliveryUpdateSerializer(data=payload)
        self.assertTrue(serializer.is_valid(), serializer.errors)
        data = serializer.validated_data
        self.assertEqual(data['courier_name'], 'Delhivery')
        self.assertEqual(data['tracking_number'], 'DELHI-987654321')
        self.assertNotIn('awb_number', data)  # Cleanly normalized
        self.assertEqual(data['dispatch_date'], date(2026, 11, 29))
        self.assertEqual(data['delivery_notes'], 'Handle with care: framed poster artwork.')
        self.assertEqual(data['status_note'], 'Package handed to pickup agent.')
        self.assertTrue(data['notify_customer'])

    @patch('django.db.transaction.Atomic.__enter__', return_value=None)
    @patch('django.db.transaction.Atomic.__exit__', return_value=None)
    @patch('apps.orders.models.Order.objects.select_for_update')
    @patch('apps.orders.models.OrderStatusHistory.objects.create')
    def test_manual_status_update_records_status_history_with_note(self, mock_history_create, mock_select_for_update, mock_atomic_exit, mock_atomic_enter):
        """Status update records previous status, new status, admin ID, and optional note."""
        fake_order = Mock(
            pk=101,
            status='CONFIRMED',
            updated_at=self.now,
            courier_name='',
            tracking_number='',
            tracking_url='',
            dispatch_date=None,
            delivery_notes='',
            internal_notes='',
            inventory_deducted=True,
            inventory_restored=False,
            cancellation_reason='',
            save=Mock(),
        )
        mock_select_for_update.return_value.get.return_value = fake_order

        values = {
            'expected_updated_at': self.now,
            'status': 'PROCESSING',
            'status_note': 'Printing started on 300 GSM matte paper.',
        }
        result = update_order_fulfillment(101, 'admin_priyam', values)

        self.assertTrue(result['status_changed'])
        self.assertEqual(result['previous_status'], 'CONFIRMED')
        self.assertEqual(result['order'].status, 'PROCESSING')

        mock_history_create.assert_called_once_with(
            order=fake_order,
            previous_status='CONFIRMED',
            new_status='PROCESSING',
            actor_type='ADMIN',
            changed_by='admin_priyam',
            customer_visible_note='Printing started on 300 GSM matte paper.',
        )

    def test_customer_notification_requires_courier_and_awb(self):
        """Notification fails fast if courier or AWB number is missing."""
        order_without_courier = Mock(
            id=201,
            courier_name='',
            tracking_number='',
            user=Mock(email='cust@example.com'),
        )
        with self.assertRaises(NotificationError) as ctx:
            send_shipping_notification(order_without_courier, actor_username='admin')
        self.assertEqual(ctx.exception.code, 'missing_courier_details')

    def test_customer_notification_requires_recipient_contact(self):
        """Notification fails fast if customer has no email or phone on file."""
        order_without_recipient = Mock(
            id=202,
            courier_name='Blue Dart',
            tracking_number='BD-12345678',
            full_name='',
            phone='',
            user=None,
        )
        with self.assertRaises(NotificationError) as ctx:
            send_shipping_notification(order_without_recipient, actor_username='admin')
        self.assertEqual(ctx.exception.code, 'no_recipient_contact')

    @patch('apps.admin_auth.mongo.get_admin_logs_collection')
    @patch('apps.notifications.models.Notification.objects.create')
    @patch('django.core.mail.EmailMultiAlternatives.send')
    def test_customer_notification_success_and_payload(self, mock_send_email, mock_notif_create, mock_get_logs):
        """Notification delivers email with order ID, courier, AWB, and tracking link, and creates logs."""
        mock_logs_col = Mock()
        mock_get_logs.return_value = mock_logs_col

        fake_user = Mock(
            full_name='Aparna Sen',
            email='aparna@example.com',
            phone='+919876543210',
        )
        fake_order = Mock(
            pk=303,
            id=303,
            full_name='Aparna Sen',
            phone='+919876543210',
            courier_name='Blue Dart',
            tracking_number='BD-99887766',
            tracking_url='https://bluedart.com/track/BD-99887766',
            dispatch_date=date(2026, 11, 29),
            delivery_notes='Leave with doorman if unavailable.',
            status='SHIPPED',
            get_status_display=Mock(return_value='Dispatched / In Transit'),
            user=fake_user,
        )

        result = send_shipping_notification(fake_order, actor_username='admin_subrata')

        self.assertTrue(result['success'])
        self.assertEqual(result['order_id'], 303)
        self.assertEqual(result['courier_name'], 'Blue Dart')
        self.assertEqual(result['awb_number'], 'BD-99887766')
        self.assertEqual(result['tracking_url'], 'https://bluedart.com/track/BD-99887766')
        self.assertEqual(result['current_status'], 'Dispatched / In Transit')
        self.assertEqual(result['recipient'], 'aparna@example.com')

        # Verifies email was sent
        mock_send_email.assert_called_once()

        # Verifies internal notification record was created
        mock_notif_create.assert_called_once()
        notif_kwargs = mock_notif_create.call_args.kwargs
        self.assertEqual(notif_kwargs['actor'], 'admin_subrata')
        self.assertEqual(notif_kwargs['related_order'], fake_order)

        # Verifies MongoDB audit log
        mock_logs_col.insert_one.assert_called_once()
        audit_call = mock_logs_col.insert_one.call_args[0][0]
        self.assertEqual(audit_call['action'], 'CUSTOMER_SHIPPING_NOTIFICATION_SENT')
        self.assertEqual(audit_call['order_id'], 303)
        self.assertEqual(audit_call['awb_number'], 'BD-99887766')

    @patch('django.core.mail.EmailMultiAlternatives.send', side_effect=Exception('SMTP connection timeout'))
    def test_customer_notification_email_failure_raises_error(self, mock_send_email):
        """Notification failure must raise error and strictly NOT report false success."""
        fake_order = Mock(
            pk=304,
            id=304,
            full_name='Soumitra',
            phone='+919876543210',
            courier_name='Delhivery',
            tracking_number='DEL-112233',
            tracking_url='',
            dispatch_date=None,
            delivery_notes='',
            status='SHIPPED',
            get_status_display=Mock(return_value='Dispatched / In Transit'),
            user=Mock(email='soumitra@example.com'),
        )
        with self.assertRaises(NotificationError) as ctx:
            send_shipping_notification(fake_order, actor_username='admin')
        self.assertIn('SMTP connection timeout', str(ctx.exception))
        self.assertEqual(ctx.exception.code, 'email_dispatch_error')

    @patch('apps.orders.admin_views.Order.objects.select_related')
    @patch('apps.orders.services.notifications.send_shipping_notification')
    def test_admin_portal_order_notify_customer_view(self, mock_send_notif, mock_select_related):
        """POST /api/admin-portal/orders/<pk>/notify-customer/ endpoint dispatches notification."""
        mock_order = Mock(id=404)
        mock_select_related.return_value.get.return_value = mock_order

        mock_send_notif.return_value = {
            'success': True,
            'message': 'Customer notification successfully delivered.',
            'order_id': 404,
            'awb_number': 'AWB-100',
        }

        view = AdminPortalOrderNotifyCustomerView.as_view()
        request = self.factory.post(
            '/api/admin-portal/orders/404/notify-customer/',
            {'note': 'Dispatched via express air cargo.'},
            format='json',
        )
        request.admin_user = {'username': 'chief_admin', 'role': 'SUPER_ADMIN'}

        response = view(request, pk=404)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data['success'])
        self.assertEqual(response.data['order_id'], 404)
        mock_send_notif.assert_called_once_with(
            mock_order,
            actor_username='chief_admin',
            custom_note='Dispatched via express air cargo.',
        )

    @patch('apps.orders.admin_views.update_order_fulfillment')
    @patch('apps.orders.admin_views._log_order_action')
    def test_admin_portal_order_courier_view_patch(self, mock_log, mock_update_fulfillment):
        """PATCH /api/admin-portal/orders/<pk>/courier/ updates courier details without changing status."""
        fake_updated_order = Mock(
            pk=505,
            courier_name='DTDC',
            tracking_number='DTDC-556677',
            tracking_url='https://dtdc.in/track/DTDC-556677',
            dispatch_date=date(2026, 11, 29),
            delivery_notes='Call before delivery.',
            updated_at=self.now,
        )
        mock_update_fulfillment.return_value = {
            'order': fake_updated_order,
            'previous_status': 'PACKED',
            'status_changed': False,
            'changed_fields': ['courier_name', 'tracking_number', 'dispatch_date', 'delivery_notes'],
        }

        view = AdminPortalOrderCourierView.as_view()
        request = self.factory.patch(
            '/api/admin-portal/orders/505/courier/',
            {
                'expected_updated_at': self.now.isoformat(),
                'courier_name': 'DTDC',
                'awb_number': 'DTDC-556677',
                'tracking_url': 'https://dtdc.in/track/DTDC-556677',
                'dispatch_date': '2026-11-29',
                'delivery_notes': 'Call before delivery.',
            },
            format='json',
        )
        request.admin_user = {'username': 'dispatch_manager', 'role': 'ADMIN'}

        response = view(request, pk=505)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['courier_name'], 'DTDC')
        self.assertEqual(response.data['awb_number'], 'DTDC-556677')
        self.assertEqual(response.data['tracking_number'], 'DTDC-556677')
        self.assertEqual(response.data['dispatch_date'], '2026-11-29')
        self.assertEqual(response.data['delivery_notes'], 'Call before delivery.')
