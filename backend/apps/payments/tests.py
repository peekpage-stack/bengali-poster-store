"""
Payment Management and Refund Verification Unit Tests
-----------------------------------------------------
Tests payment verification, full and partial refunds, remaining balance checks,
rejection with reasons, and enforces the rule that completed refunds are never
undone automatically.
"""

from decimal import Decimal
from unittest.mock import Mock, patch
from django.test import SimpleTestCase
from django.utils import timezone
from rest_framework.test import APIRequestFactory

from apps.payments.models import PaymentTransaction, RefundRequest
from apps.payments.services.gateway import (
    verify_gateway_payment,
    execute_gateway_refund,
    reject_gateway_refund,
    RefundError,
)
from apps.payments.views import (
    PaymentDashboardStatsView,
    PaymentListView,
    PaymentVerifyView,
    PaymentInitiateRefundView,
    RefundApproveView,
    RefundRejectView,
)


class PaymentManagementTests(SimpleTestCase):
    def setUp(self):
        self.factory = APIRequestFactory()
        self.now = timezone.now()
        self.admin_user = {'username': 'finance-director', 'role': 'admin'}
        self.perm_patcher = patch(
            'apps.admin_auth.permissions.IsMongoDBAdminAuthenticated.has_permission',
            return_value=True,
        )
        self.perm_patcher.start()
        self.addCleanup(self.perm_patcher.stop)

        self.atomic_enter_patcher = patch('django.db.transaction.Atomic.__enter__', return_value=None)
        self.atomic_exit_patcher = patch('django.db.transaction.Atomic.__exit__', return_value=None)
        self.atomic_enter_patcher.start()
        self.atomic_exit_patcher.start()
        self.addCleanup(self.atomic_enter_patcher.stop)
        self.addCleanup(self.atomic_exit_patcher.stop)

    @patch('apps.admin_auth.mongo.get_admin_logs_collection')
    def test_verify_gateway_payment(self, mock_get_logs):
        """Backend verification confirms payment and synchronizes order status."""
        mock_logs_col = Mock()
        mock_get_logs.return_value = mock_logs_col

        fake_order = Mock(id=10, payment_status='PENDING', save=Mock())
        fake_payment = Mock(
            id=101,
            transaction_id='TXN-UPI-998877',
            payment_method='UPI',
            amount=Decimal('1299.00'),
            status='SUCCESS',
            paid_at=None,
            gateway_response={},
            order=fake_order,
            save=Mock(),
        )

        result = verify_gateway_payment(fake_payment, actor_username='finance-director')

        self.assertTrue(result['verified'])
        self.assertEqual(result['payment_id'], 101)
        self.assertEqual(result['status'], 'SUCCESS')

        fake_payment.save.assert_called_once()
        self.assertEqual(fake_order.payment_status, 'PAID')
        fake_order.save.assert_called_once()

        mock_logs_col.insert_one.assert_called_once()
        log_entry = mock_logs_col.insert_one.call_args[0][0]
        self.assertEqual(log_entry['action'], 'PAYMENT_TRANSACTION_VERIFIED')

    @patch('apps.admin_auth.mongo.get_admin_logs_collection')
    @patch('apps.notifications.models.Notification.objects.create')
    @patch('apps.payments.models.PaymentTransaction.objects.select_for_update')
    def test_full_refund_execution(self, mock_select, mock_notif, mock_get_logs):
        """Full refund completes, sets status to REFUNDED, updates order, and never creates undo."""
        mock_logs_col = Mock()
        mock_get_logs.return_value = mock_logs_col

        fake_order = Mock(id=20, payment_status='PAID', save=Mock())
        fake_payment = Mock(
            id=202,
            transaction_id='TXN-CARD-112233',
            payment_method='CREDIT_CARD',
            amount=Decimal('899.00'),
            refunded_amount=Decimal('0.00'),
            status='SUCCESS',
            order=fake_order,
            save=Mock(),
        )
        mock_select.return_value.get.return_value = fake_payment

        fake_refund_req = Mock(
            id=505,
            payment_id=202,
            amount=Decimal('899.00'),
            reason='Customer cancelled before dispatch.',
            status='PENDING',
            refund_transaction_id='',
            processed_at=None,
            approved_by='',
            save=Mock(),
        )

        result = execute_gateway_refund(fake_refund_req, actor_username='finance-director')

        self.assertTrue(result['success'])
        self.assertEqual(result['amount'], 899.00)
        self.assertEqual(result['payment_status'], 'REFUNDED')
        self.assertEqual(result['order_payment_status'], 'REFUNDED')

        self.assertEqual(fake_payment.refunded_amount, Decimal('899.00'))
        self.assertEqual(fake_payment.status, 'REFUNDED')
        self.assertEqual(fake_order.payment_status, 'REFUNDED')
        self.assertEqual(fake_refund_req.status, 'COMPLETED')
        self.assertTrue(fake_refund_req.refund_transaction_id.startswith('REF-CREDIT_CARD-'))

        # Verifies MongoDB audit log marked with no_undo_allowed
        mock_logs_col.insert_one.assert_called_once()
        audit_entry = mock_logs_col.insert_one.call_args[0][0]
        self.assertEqual(audit_entry['action'], 'PAYMENT_REFUND_COMPLETED')
        self.assertTrue(audit_entry['no_undo_allowed'])

    @patch('apps.admin_auth.mongo.get_admin_logs_collection')
    @patch('apps.notifications.models.Notification.objects.create')
    @patch('apps.payments.models.PaymentTransaction.objects.select_for_update')
    def test_partial_refund_execution(self, mock_select, mock_notif, mock_get_logs):
        """Partial refund updates refunded balance and sets status to PARTIALLY_REFUNDED."""
        fake_order = Mock(id=30, payment_status='PAID', save=Mock())
        fake_payment = Mock(
            id=303,
            transaction_id='TXN-UPI-445566',
            payment_method='UPI',
            amount=Decimal('1500.00'),
            refunded_amount=Decimal('0.00'),
            status='SUCCESS',
            order=fake_order,
            save=Mock(),
        )
        mock_select.return_value.get.return_value = fake_payment

        fake_refund_req = Mock(
            id=606,
            payment_id=303,
            amount=Decimal('500.00'),
            reason='Partial return of 1 out of 3 poster items.',
            status='PENDING',
            refund_transaction_id='',
            processed_at=None,
            approved_by='',
            save=Mock(),
        )

        result = execute_gateway_refund(fake_refund_req, actor_username='finance-director')

        self.assertTrue(result['success'])
        self.assertEqual(result['amount'], 500.00)
        self.assertEqual(result['payment_status'], 'PARTIALLY_REFUNDED')
        self.assertEqual(result['order_payment_status'], 'PARTIALLY_REFUNDED')
        self.assertEqual(fake_payment.refunded_amount, Decimal('500.00'))

    @patch('apps.payments.models.PaymentTransaction.objects.select_for_update')
    def test_refund_exceeding_balance_raises_error(self, mock_select):
        """Attempting to refund more than remaining refundable balance is blocked."""
        fake_payment = Mock(
            id=404,
            payment_method='UPI',
            amount=Decimal('1000.00'),
            refunded_amount=Decimal('700.00'),
            status='PARTIALLY_REFUNDED',
            order=Mock(),
        )
        mock_select.return_value.get.return_value = fake_payment

        # Remaining balance is 300.00; attempting to refund 350.00
        excessive_refund = Mock(
            id=707,
            payment_id=404,
            amount=Decimal('350.00'),
            status='PENDING',
        )

        with self.assertRaises(RefundError) as ctx:
            execute_gateway_refund(excessive_refund, actor_username='admin')
        self.assertEqual(ctx.exception.code, 'amount_exceeds_balance')

    @patch('apps.admin_auth.mongo.get_admin_logs_collection')
    def test_reject_refund_request(self, mock_get_logs):
        """Rejecting a refund records the rejection reason and updates status."""
        fake_refund = Mock(
            id=808,
            payment_id=505,
            status='PENDING',
            rejection_reason='',
            approved_by='',
            processed_at=None,
            save=Mock(),
        )

        result = reject_gateway_refund(
            fake_refund,
            actor_username='chief_accountant',
            rejection_reason='Customer decided to keep merchandise with discount coupon.',
        )

        self.assertTrue(result['success'])
        self.assertEqual(result['status'], 'REJECTED')
        self.assertEqual(fake_refund.status, 'REJECTED')
        self.assertEqual(fake_refund.approved_by, 'chief_accountant')
        self.assertIn('Customer decided to keep', fake_refund.rejection_reason)
        fake_refund.save.assert_called_once()
