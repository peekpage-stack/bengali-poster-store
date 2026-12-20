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
    PaymentGatewayError,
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

    def test_payment_verification_is_unavailable_without_a_provider(self):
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

        with self.assertRaises(PaymentGatewayError) as error:
            verify_gateway_payment(fake_payment, actor_username='finance-director')

        self.assertEqual(error.exception.code, 'provider_unavailable')
        self.assertEqual(error.exception.status_code, 503)
        fake_payment.save.assert_not_called()
        fake_order.save.assert_not_called()

    @patch('apps.payments.models.PaymentTransaction.objects.select_for_update')
    @patch('apps.payments.models.RefundRequest.objects.select_for_update')
    def test_full_refund_stays_pending_without_a_provider(self, mock_refund_select, mock_payment_select):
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
        mock_payment_select.return_value.get.return_value = fake_payment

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
        mock_refund_select.return_value.get.return_value = fake_refund_req

        with self.assertRaises(PaymentGatewayError) as error:
            execute_gateway_refund(fake_refund_req, actor_username='finance-director')

        self.assertEqual(error.exception.code, 'provider_unavailable')
        self.assertEqual(fake_refund_req.status, 'PENDING')
        self.assertEqual(fake_refund_req.refund_transaction_id, '')
        self.assertEqual(fake_payment.refunded_amount, Decimal('0.00'))
        self.assertEqual(fake_payment.status, 'SUCCESS')
        fake_payment.save.assert_not_called()
        fake_order.save.assert_not_called()
        fake_refund_req.save.assert_not_called()

    @patch('apps.payments.models.PaymentTransaction.objects.select_for_update')
    @patch('apps.payments.models.RefundRequest.objects.select_for_update')
    def test_partial_refund_stays_pending_without_a_provider(self, mock_refund_select, mock_payment_select):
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
        mock_payment_select.return_value.get.return_value = fake_payment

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
        mock_refund_select.return_value.get.return_value = fake_refund_req

        with self.assertRaises(PaymentGatewayError):
            execute_gateway_refund(fake_refund_req, actor_username='finance-director')

        self.assertEqual(fake_payment.refunded_amount, Decimal('0.00'))
        self.assertEqual(fake_payment.status, 'SUCCESS')
        self.assertEqual(fake_refund_req.status, 'PENDING')

    @patch('apps.payments.models.PaymentTransaction.objects.select_for_update')
    @patch('apps.payments.models.RefundRequest.objects.select_for_update')
    def test_refund_exceeding_balance_raises_error(self, mock_refund_select, mock_payment_select):
        fake_payment = Mock(
            id=404,
            payment_method='UPI',
            amount=Decimal('1000.00'),
            refunded_amount=Decimal('700.00'),
            status='PARTIALLY_REFUNDED',
            order=Mock(),
        )
        mock_payment_select.return_value.get.return_value = fake_payment

        # Remaining balance is 300.00; attempting to refund 350.00
        excessive_refund = Mock(
            id=707,
            payment_id=404,
            amount=Decimal('350.00'),
            status='PENDING',
        )
        mock_refund_select.return_value.get.return_value = excessive_refund

        with self.assertRaises(RefundError) as ctx:
            execute_gateway_refund(excessive_refund, actor_username='admin')
        self.assertEqual(ctx.exception.code, 'amount_exceeds_balance')

    def test_refund_approval_hides_internal_exception_details(self):
        request = self.factory.post('/api/admin-portal/refunds/1/approve/', {}, format='json')
        request.admin_user = {'username': 'finance-director'}

        with (
            patch('apps.payments.views.RefundRequest.objects.select_related') as select_related,
            patch(
                'apps.payments.views.execute_gateway_refund',
                side_effect=RuntimeError('sensitive database detail'),
            ),
        ):
            select_related.return_value.get.return_value = Mock()
            response = RefundApproveView.as_view()(request, pk=1)

        self.assertEqual(response.status_code, 500)
        self.assertEqual(
            response.data['error'],
            'Refund processing failed. Please try again or contact support.',
        )
        self.assertNotIn('sensitive database detail', response.data['error'])

    def test_refund_initiation_hides_internal_exception_details(self):
        request = self.factory.post(
            '/api/admin-portal/payments/1/refund/',
            {'amount': '10.00', 'reason': 'Synthetic test'},
            format='json',
        )
        request.admin_user = {'username': 'finance-director'}

        with (
            patch('apps.payments.views.PaymentTransaction.objects.select_related') as payment_select,
            patch('apps.payments.views.RefundCreateSerializer') as serializer_class,
            patch('apps.payments.views.RefundRequest.objects.create'),
            patch('apps.notifications.services.create_admin_notification'),
            patch(
                'apps.payments.views.execute_gateway_refund',
                side_effect=RuntimeError('sensitive database detail'),
            ),
        ):
            payment_select.return_value.get.return_value = Mock(id=1, order_id=1, order=Mock())
            serializer = serializer_class.return_value
            serializer.is_valid.return_value = True
            serializer.validated_data = {
                'amount': Decimal('10.00'),
                'reason': 'Synthetic test',
            }
            response = PaymentInitiateRefundView.as_view()(request, pk=1)

        self.assertEqual(response.status_code, 500)
        self.assertEqual(
            response.data['error'],
            'Refund processing failed. Please try again or contact support.',
        )
        self.assertNotIn('sensitive database detail', response.data['error'])

    @patch('apps.payments.models.PaymentTransaction.objects.select_for_update')
    @patch('apps.payments.models.RefundRequest.objects.select_for_update')
    def test_completed_refund_cannot_be_processed_twice(self, mock_refund_select, mock_payment_select):
        refund = Mock(id=909, payment_id=404, amount=Decimal('10.00'), status='COMPLETED')
        payment = Mock(
            id=404,
            amount=Decimal('100.00'),
            refunded_amount=Decimal('10.00'),
            status='PARTIALLY_REFUNDED',
            order=None,
        )
        mock_refund_select.return_value.get.return_value = refund
        mock_payment_select.return_value.get.return_value = payment

        with self.assertRaises(RefundError) as error:
            execute_gateway_refund(refund)

        self.assertEqual(error.exception.code, 'already_completed')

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
