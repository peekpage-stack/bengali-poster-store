"""
Regression & Verification Tests:
1. Admin Dashboard 500 Error Fix (mixed poster + merchandise orders, date ranges, Razorpay stats).
2. Razorpay Webhook Route Resolution, Direct HMAC SHA256 Verification, Idempotency & Lifecycle Events.
"""

import hashlib
import hmac
import json
from datetime import date, timedelta
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.db import IntegrityError
from django.test import Client, TestCase, override_settings
from django.urls import resolve, reverse
from django.utils import timezone

from apps.merchandise.models import MerchandiseCategory, MerchandiseProduct
from apps.orders.dashboard_views import AdminDashboardStatsView
from apps.orders.models import Order, OrderItem
from apps.orders.razorpay_views import razorpay_webhook
from apps.orders.services.dashboard import build_dashboard_analytics
from apps.payments.models import PaymentTransaction, RazorpayWebhookEvent, RefundRequest
from apps.products.models import Poster

User = get_user_model()

TEST_WEBHOOK_SECRET = 'whsec_test_peekpage_secret_123456'


def _sign(body_bytes, secret=TEST_WEBHOOK_SECRET):
    return hmac.new(secret.encode('utf-8'), body_bytes, hashlib.sha256).hexdigest()


class AdminDashboardStatsFixTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            email='dash_customer@example.com', phone='9876500001', password='Password123!'
        )
        self.poster = Poster.objects.create(
            title='Dash Poster', category='Cinema', base_price=Decimal('69.00'), stock=20
        )
        self.mcat = MerchandiseCategory.objects.create(name='Hoodies', slug='hoodies', is_active=True)
        self.merch = MerchandiseProduct.objects.create(
            title='Dash Hoodie', slug='dash-hoodie', sku='DH-001',
            category=self.mcat, selling_price=Decimal('899.00'), stock_quantity=10,
        )

    def test_mixed_poster_and_merchandise_orders_do_not_500(self):
        """Regression test for TypeError: '<' not supported between instances of 'NoneType' and 'str'."""
        o_mixed = Order.objects.create(
            user=self.user, full_name='Customer A', phone='9876500001', address='Addr', city='Kolkata',
            pincode='700001', total_amount=Decimal('968.00'), status='CONFIRMED',
            payment_status='CAPTURED', payment_method='RAZORPAY', razorpay_order_id='order_dash_1',
        )
        OrderItem.objects.create(
            order=o_mixed, product_type='POSTER', poster=self.poster,
            poster_title='Dash Poster', size='A4', quantity=1,
            price=Decimal('69.00'), total_price=Decimal('69.00'),
        )
        OrderItem.objects.create(
            order=o_mixed, product_type='MERCHANDISE', merchandise_product=self.merch,
            poster=None, poster_title='Dash Hoodie', size='L', quantity=1,
            price=Decimal('899.00'), total_price=Decimal('899.00'),
        )
        PaymentTransaction.objects.create(
            order=o_mixed, transaction_id='pay_dash_1', payment_method='RAZORPAY',
            payment_gateway='RAZORPAY', razorpay_order_id='order_dash_1', razorpay_payment_id='pay_dash_1',
            amount=Decimal('968.00'), status='CAPTURED',
        )

        # Pure merchandise order (poster_id IS NULL) + COD order
        o_cod = Order.objects.create(
            user=self.user, full_name='Customer A', phone='9876500001', address='Addr', city='Kolkata',
            pincode='700001', total_amount=Decimal('899.00'), status='DELIVERED',
            payment_status='COLLECTED', payment_method='COD',
        )
        OrderItem.objects.create(
            order=o_cod, product_type='MERCHANDISE', merchandise_product=self.merch,
            poster=None, poster_title='Dash Hoodie', size='M', quantity=1,
            price=Decimal('899.00'), total_price=Decimal('899.00'),
        )

        today = timezone.localdate()
        start = today - timedelta(days=29)
        data = build_dashboard_analytics(start_date=start, end_date=today, request=None)

        summary = data['summary']
        self.assertEqual(summary['total_orders'], 2)
        self.assertEqual(summary['prepaid_orders'], 1)
        self.assertEqual(summary['cod_orders'], 1)
        self.assertEqual(summary['poster_units_sold'], 1)
        self.assertEqual(summary['poster_sales_value'], '69.00')
        self.assertEqual(summary['merchandise_units_sold'], 2)
        self.assertEqual(summary['merchandise_sales_value'], '1798.00')
        self.assertEqual(summary['verified_revenue'], '968.00')
        self.assertEqual(summary['today_orders'], 2)
        self.assertEqual(summary['monthly_orders'], 2)
        self.assertEqual(data['razorpay_stats']['captured_count'], 1)
        self.assertEqual(data['razorpay_stats']['captured_amount'], '968.00')

        # Best selling posters must NOT include null poster_id merchandise rows
        self.assertTrue(all(item['poster_id'] is not None for item in data['best_selling_products']))
        self.assertEqual(len(data['best_selling_products']), 1)
        self.assertEqual(data['best_selling_products'][0]['poster_id'], self.poster.id)

        # Category performance keys must never contain None
        self.assertTrue(all(item['category'] is not None for item in data['category_performance']))

    def test_empty_date_range_returns_zero_values(self):
        old_start = date(2020, 1, 1)
        old_end = date(2020, 1, 31)
        data = build_dashboard_analytics(start_date=old_start, end_date=old_end, request=None)
        self.assertEqual(data['summary']['total_orders'], 0)
        self.assertEqual(data['summary']['verified_revenue'], '0.00')
        self.assertEqual(data['summary']['merchandise_sales_value'], '0.00')
        self.assertEqual(data['razorpay_stats']['total_transactions'], 0)

    def test_invalid_date_params_return_400(self):
        from rest_framework.test import APIRequestFactory, force_authenticate
        from apps.admin_auth.permissions import IsMongoDBAdminAuthenticated

        with patch.object(IsMongoDBAdminAuthenticated, 'has_permission', return_value=True):
            client = Client()
            r_bad = client.get(
                '/api/orders/admin/dashboard-stats/?start_date=not-a-date&end_date=2026-12-31',
                HTTP_HOST='localhost',
            )
            self.assertEqual(r_bad.status_code, 400)

            r_inv = client.get(
                '/api/orders/admin/dashboard-stats/?start_date=2026-12-31&end_date=2026-12-02',
                HTTP_HOST='localhost',
            )
            self.assertEqual(r_inv.status_code, 400)

            r_partial = client.get(
                '/api/orders/admin/dashboard-stats/?start_date=2026-12-02',
                HTTP_HOST='localhost',
            )
            self.assertEqual(r_partial.status_code, 400)

            # Valid exact range from user report must return 200 (never 500!)
            r_ok = client.get(
                '/api/orders/admin/dashboard-stats/?start_date=2026-12-02&end_date=2026-12-31',
                HTTP_HOST='localhost',
            )
            self.assertEqual(r_ok.status_code, 200)


@override_settings(
    RAZORPAY_WEBHOOK_SECRET=TEST_WEBHOOK_SECRET,
    RAZORPAY_KEY_ID='',
    RAZORPAY_KEY_SECRET='',
)
class RazorpayWebhookSecurityAndSyncTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.user = User.objects.create_user(
            email='rzp_user@example.com', phone='9876500002', password='Password123!'
        )
        self.order = Order.objects.create(
            user=self.user, full_name='Buyer', phone='9876500002', address='Road',
            city='Kolkata', pincode='700001', total_amount=Decimal('250.00'),
            payment_method='RAZORPAY', payment_status='PENDING',
            razorpay_order_id='order_wh_test_1',
        )
        self.url = reverse('razorpay-webhook')

    def _post_webhook(self, payload_obj, *, signature=None, event_id=None, raw_bytes=None):
        body = raw_bytes if raw_bytes is not None else json.dumps(payload_obj).encode('utf-8')
        headers = {'HTTP_HOST': 'localhost'}
        if signature is not False:
            headers['HTTP_X_RAZORPAY_SIGNATURE'] = signature if signature is not None else _sign(body)
        if event_id:
            headers['HTTP_X_RAZORPAY_EVENT_ID'] = event_id
        return self.client.post(self.url, data=body, content_type='application/json', **headers)

    def test_webhook_url_resolves_to_existing_view(self):
        self.assertEqual(self.url, '/api/payments/razorpay/webhook/')
        match = resolve('/api/payments/razorpay/webhook/')
        self.assertIs(match.func, razorpay_webhook)

    def test_get_method_rejected_405(self):
        resp = self.client.get(self.url, HTTP_HOST='localhost')
        self.assertEqual(resp.status_code, 405)

    def test_missing_signature_rejected_400(self):
        resp = self._post_webhook({'event': 'payment.captured'}, signature=False)
        self.assertEqual(resp.status_code, 400)
        self.assertIn('Missing', resp.json()['error'])

    def test_invalid_signature_rejected_400(self):
        resp = self._post_webhook({'event': 'payment.captured'}, signature='deadbeef' * 8)
        self.assertEqual(resp.status_code, 400)
        self.assertIn('Invalid', resp.json()['error'])

    def test_malformed_json_rejected_400(self):
        bad = b'{not-valid-json'
        resp = self._post_webhook(None, raw_bytes=bad, signature=_sign(bad))
        self.assertEqual(resp.status_code, 400)
        self.assertIn('Invalid JSON', resp.json()['error'])

    def test_payment_captured_and_duplicate_event_idempotency(self):
        payload = {
            'event': 'payment.captured',
            'payload': {
                'payment': {
                    'entity': {
                        'id': 'pay_wh_cap_1',
                        'order_id': 'order_wh_test_1',
                        'amount': 25000,
                        'currency': 'INR',
                        'status': 'captured',
                    }
                }
            },
        }
        # First delivery succeeds even when API key/secret are empty (only webhook secret needed!)
        r1 = self._post_webhook(payload, event_id='evt_cap_001')
        self.assertEqual(r1.status_code, 200)
        self.order.refresh_from_db()
        self.assertEqual(self.order.payment_status, 'PAID')
        self.assertEqual(self.order.razorpay_payment_id, 'pay_wh_cap_1')
        self.assertEqual(PaymentTransaction.objects.filter(order=self.order).count(), 1)

        # Duplicate retry is ignored safely
        r2 = self._post_webhook(payload, event_id='evt_cap_001')
        self.assertEqual(r2.status_code, 200)
        self.assertEqual(r2.json()['status'], 'duplicate_ignored')
        self.assertEqual(RazorpayWebhookEvent.objects.filter(event_id='evt_cap_001').count(), 1)

    def test_payment_failed_event_updates_order_and_txn(self):
        payload = {
            'event': 'payment.failed',
            'payload': {
                'payment': {
                    'entity': {
                        'id': 'pay_wh_fail_1',
                        'order_id': 'order_wh_test_1',
                        'amount': 25000,
                        'currency': 'INR',
                        'error_description': 'Insufficient funds',
                    }
                }
            },
        }
        resp = self._post_webhook(payload, event_id='evt_fail_001')
        self.assertEqual(resp.status_code, 200)
        self.order.refresh_from_db()
        self.assertEqual(self.order.payment_status, 'FAILED')

    def test_refund_processed_event_updates_refund_and_order_payment_status(self):
        # First mark paid
        cap_payload = {
            'event': 'payment.captured',
            'payload': {'payment': {'entity': {'id': 'pay_wh_rf_1', 'order_id': 'order_wh_test_1', 'amount': 25000, 'currency': 'INR'}}},
        }
        self._post_webhook(cap_payload, event_id='evt_rf_cap_1')

        rf_payload = {
            'event': 'refund.processed',
            'payload': {
                'refund': {
                    'entity': {
                        'id': 'rfnd_wh_1',
                        'payment_id': 'pay_wh_rf_1',
                        'amount': 10000,
                        'currency': 'INR',
                        'speed_processed': 'normal',
                    }
                }
            },
        }
        r_rf = self._post_webhook(rf_payload, event_id='evt_rf_proc_1')
        self.assertEqual(r_rf.status_code, 200)
        self.order.refresh_from_db()
        self.assertEqual(self.order.payment_status, 'PARTIALLY_REFUNDED')
        self.assertTrue(RefundRequest.objects.filter(refund_transaction_id='rfnd_wh_1', status='COMPLETED').exists())

    def test_unknown_event_ignored_safely_200(self):
        resp = self._post_webhook({'event': 'subscription.charged', 'payload': {}}, event_id='evt_unk_1')
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()['status'], 'ignored')

    def test_missing_order_reference_handled_safely(self):
        payload = {'event': 'payment.captured', 'payload': {'payment': {'entity': {'id': 'pay_no_ord'}}}}
        resp = self._post_webhook(payload, event_id='evt_no_ord_1')
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()['status'], 'ignored')

    def test_concurrent_duplicate_integrity_error_returns_duplicate_ignored(self):
        payload = {'event': 'payment.captured', 'payload': {'payment': {'entity': {'id': 'pay_race', 'order_id': 'order_wh_test_1', 'amount': 25000, 'currency': 'INR'}}}}
        with patch.object(RazorpayWebhookEvent.objects, 'select_for_update') as mock_sfu:
            mock_sfu.return_value.get_or_create.side_effect = IntegrityError('duplicate key')
            resp = self._post_webhook(payload, event_id='evt_race_1')
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()['status'], 'duplicate_ignored')
