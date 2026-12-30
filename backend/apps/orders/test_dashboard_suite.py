"""
Dashboard Analytics Test Suite
------------------------------
Tests DashboardDateRangeSerializer validation, AdminDashboardStatsView
permissions, and build_dashboard_analytics aggregation of verified revenue,
refunds, payment status/method distributions, revenue trends, and stock alerts.
"""

from datetime import date
from decimal import Decimal
from unittest.mock import Mock, patch
from django.test import SimpleTestCase
from django.utils import timezone
from rest_framework.test import APIRequestFactory

from apps.orders.dashboard_views import AdminDashboardStatsView, DashboardDateRangeSerializer
from apps.orders.services.dashboard import build_dashboard_analytics


class DashboardDateRangeTests(SimpleTestCase):
    def test_valid_date_range(self):
        today = timezone.localdate()
        start = today - timezone.timedelta(days=7)
        serializer = DashboardDateRangeSerializer(data={
            'start_date': start.isoformat(),
            'end_date': today.isoformat(),
        })
        self.assertTrue(serializer.is_valid(), serializer.errors)

    def test_rejects_partial_date_range(self):
        today = timezone.localdate()
        serializer = DashboardDateRangeSerializer(data={'start_date': today.isoformat()})
        self.assertFalse(serializer.is_valid())

    def test_rejects_inverted_date_range(self):
        today = timezone.localdate()
        start = today
        end = today - timezone.timedelta(days=5)
        serializer = DashboardDateRangeSerializer(data={
            'start_date': start.isoformat(),
            'end_date': end.isoformat(),
        })
        self.assertFalse(serializer.is_valid())
        self.assertIn('start_date', serializer.errors)

    def test_rejects_future_end_date(self):
        today = timezone.localdate()
        future = today + timezone.timedelta(days=3)
        serializer = DashboardDateRangeSerializer(data={
            'start_date': today.isoformat(),
            'end_date': future.isoformat(),
        })
        self.assertFalse(serializer.is_valid())
        self.assertIn('end_date', serializer.errors)


class DashboardAnalyticsServiceTests(SimpleTestCase):
    def setUp(self):
        self.factory = APIRequestFactory()
        self.admin_user = {'username': 'superadmin', 'role': 'admin'}
        self.perm_patcher = patch(
            'apps.admin_auth.permissions.IsMongoDBAdminAuthenticated.has_permission',
            return_value=True,
        )
        self.perm_patcher.start()
        self.addCleanup(self.perm_patcher.stop)

    def test_admin_dashboard_stats_view_returns_analytics(self):
        fake_payload = {
            'summary': {
                'total_orders': 10,
                'verified_revenue': '4500.00',
                'total_refunded_amount': '200.00',
                'refunds_count': 1,
                'pending_refunds_count': 0,
                'average_non_cancelled_order_value': '450.00',
                'low_stock_products': 2,
                'out_of_stock_products': 1,
            },
            'order_status_distribution': [],
            'payment_status_distribution': [],
            'payment_method_distribution': [],
            'order_trends': [],
            'revenue_trends': [],
            'customer_registration_trends': [],
            'best_selling_products': [],
            'category_performance': [],
            'inventory_alerts': [],
            'recent_orders': [],
            'metadata': {'payment_data_available': True},
        }
        with patch('apps.orders.dashboard_views.build_dashboard_analytics', return_value=fake_payload):
            request = self.factory.get('/api/orders/admin/dashboard-stats/')
            request.admin_user = self.admin_user
            view = AdminDashboardStatsView.as_view()
            response = view(request)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.data['summary']['verified_revenue'], '4500.00')
            self.assertEqual(response.data['summary']['total_refunded_amount'], '200.00')
            self.assertTrue(response.data['metadata']['payment_data_available'])

    def test_build_dashboard_analytics_aggregates_payments_and_refunds(self):
        # Mock all DB models accessed by build_dashboard_analytics
        order_qs = Mock()
        order_qs.order_by.return_value.values.return_value.annotate.return_value = [
            {
                'status': 'DELIVERED',
                'count': 2,
                'total_value': Decimal('1000.00'),
                'first_created_at': timezone.now(),
            }
        ]
        order_qs.filter.return_value.aggregate.return_value = {'total': Decimal('1000.00')}
        order_qs.order_by.return_value.values.return_value.annotate.__getitem__ = Mock(return_value=[])
        order_qs.exclude.return_value.filter.return_value.order_by.return_value.values.return_value.annotate.return_value = Mock(
            count=Mock(return_value=1),
            filter=Mock(return_value=Mock(count=Mock(return_value=0))),
        )

        # Separate payment_status_rows & payment_method_rows behavior
        def values_side_effect(*fields):
            m = Mock()
            if fields == ('status',):
                m.annotate.return_value = [
                    {
                        'status': 'DELIVERED',
                        'count': 2,
                        'total_value': Decimal('1000.00'),
                        'first_created_at': timezone.now(),
                    }
                ]
            elif fields == ('payment_status',):
                m.annotate.return_value = [
                    {'payment_status': 'PAID', 'count': 2, 'total_value': Decimal('1000.00')}
                ]
            elif fields == ('payment_method',):
                m.annotate.return_value = [
                    {'payment_method': 'UPI', 'count': 2, 'total_value': Decimal('1000.00')}
                ]
            else:
                # recent orders or snapshot title
                m.annotate.return_value = []
                m.__getitem__ = Mock(return_value=[])
            return m

        order_qs.order_by.return_value.values.side_effect = values_side_effect
        order_qs.order_by.return_value.values.return_value.__getitem__ = Mock(return_value=[])

        payment_qs = Mock()
        payment_qs.aggregate.return_value = {
            'tx_count': 2,
            'paid_amount': Decimal('1000.00'),
            'refunded_amount_tx': Decimal('150.00'),
        }

        refund_qs = Mock()
        refund_qs.aggregate.return_value = {
            'refunds_count': 1,
            'pending_refunds_count': 2,
            'total_refunded_amount': Decimal('150.00'),
        }

        user_qs = Mock()
        user_qs.aggregate.return_value = {
            'registered_customers': 15,
            'active_customers': 14,
            'first_created_at': timezone.now(),
        }
        user_qs.count.return_value = 3

        poster_qs = Mock()
        poster_qs.aggregate.return_value = {
            'total_products': 20,
            'active_products': 18,
            'inactive_products': 2,
            'available_stock': 200,
            'active_available_stock': 190,
            'low_stock_products': 3,
            'out_of_stock_products': 1,
        }
        poster_qs.filter.return_value.order_by.return_value = []
        poster_qs.values.return_value.annotate.return_value = []

        order_item_annotated = Mock()
        order_item_annotated.order_by.return_value = []
        order_item_annotated.__iter__ = Mock(return_value=iter([]))
        order_item_qs = Mock()
        order_item_qs.order_by.return_value = order_item_qs
        order_item_qs.values.return_value.annotate.return_value = order_item_annotated

        trend_qs = Mock()
        trend_qs.values.return_value.annotate.return_value.order_by.return_value = []

        purchasing_qs = Mock()
        purchasing_qs.order_by.return_value.values.return_value.annotate.return_value = Mock(
            count=Mock(return_value=1),
            filter=Mock(return_value=Mock(count=Mock(return_value=0))),
        )

        with patch('apps.orders.services.dashboard.Order.objects') as mock_order_mgr, \
             patch('apps.orders.services.dashboard.PaymentTransaction.objects') as mock_pay_mgr, \
             patch('apps.orders.services.dashboard.RefundRequest.objects') as mock_ref_mgr, \
             patch('apps.orders.services.dashboard.User.objects') as mock_user_mgr, \
             patch('apps.orders.services.dashboard.Poster.objects') as mock_poster_mgr, \
             patch('apps.orders.services.dashboard.OrderItem.objects') as mock_oi_mgr, \
             patch('apps.orders.services.dashboard._apply_dates') as mock_apply_dates, \
             patch('apps.orders.services.dashboard._trend_queryset', return_value=trend_qs), \
             patch('apps.orders.services.dashboard.Subquery', return_value=Mock()):

            def apply_dates_side_effect(qs, field, start_date, end_date):
                if qs is mock_order_mgr.all.return_value:
                    return order_qs
                if qs is mock_order_mgr.exclude.return_value.filter.return_value:
                    return purchasing_qs
                if qs is mock_pay_mgr.all.return_value or qs is mock_pay_mgr.filter.return_value:
                    return payment_qs
                if qs is mock_ref_mgr.all.return_value:
                    return refund_qs
                if qs is mock_user_mgr.filter.return_value:
                    return user_qs
                if (
                    qs is mock_oi_mgr.filter.return_value.exclude.return_value
                    or qs is mock_oi_mgr.filter.return_value
                    or qs is mock_oi_mgr.exclude.return_value
                    or qs is mock_oi_mgr.exclude.return_value.filter.return_value
                ):
                    return order_item_qs
                return order_qs

            mock_apply_dates.side_effect = apply_dates_side_effect
            mock_user_mgr.filter.return_value = user_qs
            mock_poster_mgr.aggregate = poster_qs.aggregate
            mock_poster_mgr.filter.return_value.order_by.return_value = []
            mock_poster_mgr.values.return_value.annotate.return_value = []
            mock_oi_mgr.filter.return_value.exclude.return_value = order_item_qs
            order_item_qs.filter.return_value = order_item_qs
            order_item_qs.aggregate.return_value = {'units': 0, 'value': Decimal('0.00'), 'orders': 0}
            order_item_qs.exclude.return_value.exclude.return_value.order_by.return_value.values.return_value.annotate.return_value = []
            order_qs.aggregate.return_value = {'prepaid_orders': 0, 'cod_orders': 0}
            order_qs.count.return_value = 0
            payment_qs.filter.return_value.aggregate.return_value = {
                'total': 0, 'captured': 0, 'authorized': 0, 'failed': 0, 'refunded': 0, 'captured_amount': Decimal('0.00'),
            }

            today = timezone.localdate()
            with patch('apps.orders.services.dashboard.MerchandiseProduct.objects') as mock_merch_mgr:
                mock_merch_mgr.filter.return_value.aggregate.return_value = {'total': 0, 'active': 0}
                result = build_dashboard_analytics(start_date=today, end_date=today, request=None)

            self.assertEqual(result['summary']['verified_revenue'], '850.00')  # 1000 - 150
            self.assertEqual(result['summary']['total_refunded_amount'], '150.00')
            self.assertEqual(result['summary']['refunds_count'], 1)
            self.assertEqual(result['summary']['pending_refunds_count'], 2)
            self.assertEqual(result['summary']['average_non_cancelled_order_value'], '500.00')
            self.assertEqual(result['summary']['low_stock_products'], 3)
            self.assertEqual(result['summary']['out_of_stock_products'], 1)
            self.assertTrue(result['metadata']['payment_data_available'])
            self.assertEqual(result['payment_method_distribution'][0]['method'], 'UPI')
