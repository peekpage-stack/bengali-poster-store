from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from threading import Barrier
from unittest import skipUnless
from unittest.mock import Mock, patch

import jwt
from django.contrib.auth import get_user_model
from django.conf import settings
from django.core.cache import cache
from django.db import IntegrityError, close_old_connections, connection
from django.test import TestCase, TransactionTestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone as django_timezone
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import AccessToken
from pymongo.errors import ServerSelectionTimeoutError

from apps.accounts.token_security import PASSWORD_VERSION_CLAIM, password_version
from apps.admin_auth.permissions import ADMIN_ACCESS_COOKIE_NAME
from apps.orders.models import Order, OrderItem, OrderStatusHistory
from apps.orders.services.fulfillment import update_order_fulfillment
from apps.products.models import Poster
from apps.promotions.models import Coupon, CouponUsage


class CheckoutApiTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            email='checkout@example.test',
            password='test-password-123',
            full_name='Checkout Customer',
        )
        self.other_user = get_user_model().objects.create_user(
            email='other@example.test',
            password='test-password-123',
            full_name='Other Customer',
        )
        self.poster = Poster.objects.create(
            title='Test Poster',
            image='posters/test.jpg',
            base_price=Decimal('123.45'),
            stock=5,
        )
        self.client = APIClient()
        self.client.force_authenticate(self.user)

    def item(self, quantity=1, **overrides):
        return {
            'poster_id': self.poster.pk,
            'size': 'A4',
            'frame_type': 'None',
            'mat_type': 'none',
            'quantity': quantity,
            **overrides,
        }

    def payload(self, quantity=1, **overrides):
        return {
            'full_name': 'বাংলা Customer',
            'phone': '9876543210',
            'address': '12 Lake Road, apartment 3',
            'city': 'Kolkata',
            'pincode': '700001',
            'coupon_code': '',
            'expected_total': '172.45',
            'items': [self.item(quantity)],
            **overrides,
        }

    def preview(self, items=None, **extra):
        payload = {'items': items or [self.item()], **extra}
        return self.client.post(
            reverse('customer_checkout_preview'),
            payload,
            format='json',
        )

    def create_order(self, payload=None, key='checkout-key-0001'):
        return self.client.post(
            reverse('customer_checkout'),
            payload or self.payload(),
            format='json',
            HTTP_IDEMPOTENCY_KEY=key,
        )

    def test_preview_uses_database_price_without_creating_order_or_deducting_stock(self):
        response = self.preview([self.item(price='0.01', unit_price='0.01')])

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['items'][0]['unit_price'], '123.45')
        self.assertEqual(response.data['total_amount'], '172.45')
        self.assertEqual(Order.objects.count(), 0)
        self.poster.refresh_from_db()
        self.assertEqual(self.poster.stock, 5)

    def test_unauthenticated_checkout_is_rejected(self):
        self.client.force_authenticate(user=None)
        response = self.create_order()
        self.assertIn(response.status_code, (401, 403))
        self.assertEqual(Order.objects.count(), 0)

    @override_settings(APP_ENV='production')
    def test_production_checkout_is_disabled_without_payment_processing(self):
        response = self.create_order()

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.data['code'], 'production_checkout_disabled')
        self.assertEqual(Order.objects.count(), 0)
        self.poster.refresh_from_db()
        self.assertEqual(self.poster.stock, 5)

    def test_inactive_customer_cannot_create_an_order(self):
        self.user.is_active = False
        self.user.save(update_fields=['is_active'])
        response = self.create_order()
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.data['code'], 'inactive_account')
        self.assertEqual(Order.objects.count(), 0)

    def test_checkout_uses_request_user_and_ignores_client_amounts(self):
        payload = self.payload(user_id=self.other_user.pk, total_amount='0.01', shipping_charge='0.00')
        payload['items'][0]['price'] = '0.01'
        payload['items'][0]['subtotal'] = '0.01'

        response = self.create_order(payload)

        self.assertEqual(response.status_code, 201)
        order = Order.objects.get(pk=response.data['id'])
        self.assertEqual(order.user_id, self.user.pk)
        self.assertEqual(order.total_amount, Decimal('172.45'))
        self.assertEqual(order.items.get().price, Decimal('123.45'))
        self.assertTrue(order.inventory_deducted)
        self.assertEqual(
            list(order.status_history.values_list('new_status', flat=True)),
            ['PENDING'],
        )
        self.poster.refresh_from_db()
        self.assertEqual(self.poster.stock, 4)

    def test_checkout_preserves_distinct_lines_and_deducts_aggregate_quantity_once(self):
        response = self.create_order(self.payload(
            expected_total='370.35',
            items=[self.item(1), self.item(2)],
        ))

        self.assertEqual(response.status_code, 201)
        order = Order.objects.get(pk=response.data['id'])
        self.assertEqual(order.items.count(), 2)
        self.assertEqual(
            list(order.items.order_by('id').values_list('quantity', flat=True)),
            [1, 2],
        )
        self.poster.refresh_from_db()
        self.assertEqual(self.poster.stock, 2)

    def test_preview_rejects_unavailable_products_and_unsupported_variants(self):
        self.poster.is_active = False
        self.poster.save(update_fields=['is_active'])
        inactive = self.preview()
        self.assertEqual(inactive.status_code, 409)

        self.poster.is_active = True
        self.poster.save(update_fields=['is_active'])
        unsupported = self.preview([self.item(size='A3')])
        self.assertEqual(unsupported.status_code, 400)
        self.assertEqual(unsupported.data['code'], 'unsupported_variant')

        unsupported_frame = self.preview([self.item(frame_type='teak')])
        unsupported_mat = self.preview([self.item(mat_type='ivory')])
        self.assertEqual(unsupported_frame.status_code, 400)
        self.assertEqual(unsupported_mat.status_code, 400)

        missing = self.preview([self.item(poster_id=999999)])
        self.assertEqual(missing.status_code, 404)

    def test_preview_rejects_insufficient_stock_and_unsupported_coupon(self):
        unavailable = self.preview([self.item(quantity=6)])
        self.assertEqual(unavailable.status_code, 409)
        self.assertEqual(unavailable.data['code'], 'insufficient_stock')

        coupon = self.preview(coupon_code='NOT-A-REAL-COUPON')
        self.assertEqual(coupon.status_code, 400)
        self.assertEqual(coupon.data['code'], 'unsupported_coupon')

    def test_existing_coupon_and_shipping_rules_are_calculated_server_side(self):
        discounted = self.preview(coupon_code='PEEL10')
        self.assertEqual(discounted.status_code, 200)
        self.assertEqual(discounted.data['discount'], '12.35')
        self.assertEqual(discounted.data['shipping_charge'], '49.00')
        self.assertEqual(discounted.data['total_amount'], '160.10')

        free_shipping = self.preview([self.item(quantity=3)])
        self.assertEqual(free_shipping.status_code, 200)
        self.assertEqual(free_shipping.data['shipping_charge'], '0.00')

    def test_repeated_poster_lines_are_checked_against_aggregate_stock(self):
        self.poster.stock = 3
        self.poster.save(update_fields=['stock'])
        response = self.preview([self.item(2), self.item(2, frame_type='None')])

        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data['code'], 'insufficient_stock')
        self.assertEqual(Order.objects.count(), 0)
        self.poster.refresh_from_db()
        self.assertEqual(self.poster.stock, 3)

    def test_invalid_quantity_and_shipping_fields_are_rejected(self):
        zero = self.preview([self.item(0)])
        negative = self.preview([self.item(-1)])
        bad_phone = self.create_order(self.payload(phone='123'))
        bad_pin = self.create_order(self.payload(pincode='12345'))

        self.assertEqual(zero.status_code, 400)
        self.assertEqual(negative.status_code, 400)
        self.assertEqual(bad_phone.status_code, 400)
        self.assertEqual(bad_pin.status_code, 400)
        self.assertEqual(Order.objects.count(), 0)

    def test_price_change_requires_confirmation_of_new_quote(self):
        self.poster.base_price = Decimal('130.00')
        self.poster.save(update_fields=['base_price'])
        response = self.create_order()

        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data['code'], 'price_changed')
        self.assertEqual(response.data['preview']['total_amount'], '179.00')
        self.assertEqual(Order.objects.count(), 0)
        self.poster.refresh_from_db()
        self.assertEqual(self.poster.stock, 5)

    def test_idempotent_replay_returns_original_and_reuse_with_changed_payload_is_rejected(self):
        original = self.create_order()
        replay = self.create_order()
        changed = self.create_order(self.payload(full_name='Different Customer'))

        self.assertEqual(original.status_code, 201)
        self.assertEqual(replay.status_code, 200)
        self.assertTrue(replay.data['idempotent_replay'])
        self.assertEqual(changed.status_code, 409)
        self.assertEqual(changed.data['code'], 'idempotency_key_reused')
        self.assertEqual(Order.objects.count(), 1)
        self.poster.refresh_from_db()
        self.assertEqual(self.poster.stock, 4)

    def test_order_item_price_and_title_are_snapshotted(self):
        response = self.create_order()
        self.assertEqual(response.status_code, 201)
        item = OrderItem.objects.get(order_id=response.data['id'])

        self.poster.base_price = Decimal('500.00')
        self.poster.title = 'Renamed Poster'
        self.poster.save(update_fields=['base_price', 'title'])
        item.refresh_from_db()

        self.assertEqual(item.price, Decimal('123.45'))
        self.assertEqual(item.poster_title, 'Test Poster')

    def test_order_creation_failure_rolls_back_order_items_and_stock(self):
        with patch(
            'apps.orders.views.OrderItem.objects.create',
            side_effect=IntegrityError('simulated item insert failure'),
        ):
            response = self.create_order()

        self.assertEqual(response.status_code, 503)
        self.assertEqual(Order.objects.count(), 0)
        self.assertEqual(OrderItem.objects.count(), 0)
        self.poster.refresh_from_db()
        self.assertEqual(self.poster.stock, 5)

    def test_order_detail_is_scoped_to_authenticated_customer(self):
        response = self.create_order()
        self.client.force_authenticate(self.other_user)
        denied = self.client.get(
            reverse('customer_order_detail', kwargs={'pk': response.data['id']})
        )
        self.assertEqual(denied.status_code, 404)

    def test_checkout_recovery_returns_only_the_matching_customers_order(self):
        created = self.create_order()
        self.client.credentials(HTTP_IDEMPOTENCY_KEY='checkout-key-0001')
        recovered = self.client.get(reverse('customer_checkout_recovery'))
        self.assertEqual(recovered.status_code, 200)
        self.assertEqual(recovered.data['id'], created.data['id'])
        self.assertTrue(recovered.data['idempotent_replay'])

        self.client.force_authenticate(self.other_user)
        not_owned = self.client.get(reverse('customer_checkout_recovery'))
        self.assertEqual(not_owned.status_code, 404)


class CustomerOrderAccessTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.customer_a = user_model.objects.create_user(
            email='orders-a@example.test',
            password='test-password-123',
            full_name='Customer A',
        )
        self.customer_b = user_model.objects.create_user(
            email='orders-b@example.test',
            password='test-password-123',
            full_name='Customer B',
        )
        self.poster = Poster.objects.create(
            title='Current Poster Title',
            bengali_title='বর্তমান নাম',
            image='posters/history-test.jpg',
            base_price=Decimal('249.00'),
            stock=7,
        )
        self.order_a = self.create_order(
            self.customer_a,
            full_name='Historical Recipient',
            phone='9876543210',
            address='12 Lake Road',
            city='Kolkata',
            pincode='700001',
            total_amount=Decimal('199.00'),
            shipping_charge=Decimal('0.00'),
            discount_amount=Decimal('0.00'),
            status='PENDING',
            courier_name='',
            tracking_number='',
            internal_notes='Private warehouse note',
        )
        self.item_a = OrderItem.objects.create(
            order=self.order_a,
            poster=self.poster,
            poster_title='Purchased Poster Title',
            size='A4',
            frame_type='None',
            price=Decimal('199.00'),
            quantity=1,
        )
        self.order_b = self.create_order(
            self.customer_b,
            full_name='Other Recipient',
            phone='9876543211',
            address='99 Other Street',
            city='Howrah',
            pincode='711101',
            total_amount=Decimal('249.00'),
            shipping_charge=Decimal('0.00'),
            discount_amount=Decimal('0.00'),
            status='PROCESSING',
        )
        OrderItem.objects.create(
            order=self.order_b,
            poster=self.poster,
            poster_title='Other Purchased Title',
            size='A4',
            frame_type='None',
            price=Decimal('249.00'),
            quantity=1,
        )
        self.client = APIClient()

    def authenticate(self, user):
        token = AccessToken.for_user(user)
        token[PASSWORD_VERSION_CLAIM] = password_version(user)
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {token}')

    def create_order(self, user, **fields):
        return Order.objects.create(
            user=user,
            full_name=fields.pop('full_name', user.full_name),
            phone=fields.pop('phone', '9876543210'),
            address=fields.pop('address', '1 Example Road'),
            city=fields.pop('city', 'Kolkata'),
            pincode=fields.pop('pincode', '700001'),
            total_amount=fields.pop('total_amount', Decimal('249.00')),
            **fields,
        )

    def test_history_contains_only_authenticated_customers_orders(self):
        self.authenticate(self.customer_a)

        response = self.client.get(
            reverse('customer_my_orders'),
            {'user': self.customer_b.pk},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual([order['id'] for order in response.data], [self.order_a.pk])
        self.assertIn('no-store', response['Cache-Control'])
        self.assertNotIn('Other Recipient', str(response.data))
        self.assertNotIn('user', response.data[0])
        self.assertNotIn('Private warehouse note', str(response.data[0]))
        self.assertEqual(response.data[0]['delivery_notes'], '')
        self.assertNotIn('internal_notes', response.data[0])

    def test_customer_can_retrieve_own_order_but_other_customers_order_is_not_found(self):
        self.authenticate(self.customer_a)

        own_order = self.client.get(
            reverse('customer_order_detail', kwargs={'pk': self.order_a.pk})
        )
        other_order = self.client.get(
            reverse('customer_order_detail', kwargs={'pk': self.order_b.pk})
        )

        self.assertEqual(own_order.status_code, 200)
        self.assertEqual(own_order.data['id'], self.order_a.pk)
        self.assertIn('no-store', own_order['Cache-Control'])
        self.assertNotIn('Private warehouse note', str(own_order.data))
        self.assertEqual(own_order.data['delivery_notes'], '')
        self.assertNotIn('internal_notes', own_order.data)
        self.assertNotIn('user', own_order.data)
        self.assertEqual(other_order.status_code, 404)

    def test_order_history_and_details_require_authentication(self):
        history = self.client.get(reverse('customer_my_orders'))
        detail = self.client.get(
            reverse('customer_order_detail', kwargs={'pk': self.order_a.pk})
        )

        self.assertIn(history.status_code, (401, 403))
        self.assertIn(detail.status_code, (401, 403))

    def test_nonexistent_and_malformed_order_ids_return_not_found(self):
        self.authenticate(self.customer_a)

        missing = self.client.get(
            reverse('customer_order_detail', kwargs={'pk': 999999})
        )
        malformed = self.client.get('/api/orders/my-orders/not-an-id/')

        self.assertEqual(missing.status_code, 404)
        self.assertEqual(malformed.status_code, 404)

    def test_historical_purchase_data_survives_price_change_and_product_deactivation(self):
        self.poster.base_price = Decimal('499.00')
        self.poster.title = 'Renamed Current Poster'
        self.poster.is_active = False
        self.poster.save(update_fields=['base_price', 'title', 'is_active'])
        self.authenticate(self.customer_a)

        response = self.client.get(
            reverse('customer_order_detail', kwargs={'pk': self.order_a.pk})
        )

        self.assertEqual(response.status_code, 200)
        line = response.data['items'][0]
        self.assertEqual(response.data['total_amount'], '199.00')
        self.assertEqual(line['price'], '199.00')
        self.assertEqual(line['line_subtotal'], '199.00')
        self.assertEqual(line['poster_title'], 'Purchased Poster Title')
        self.assertEqual(line['poster_details']['title'], 'Purchased Poster Title')
        self.assertNotIn('base_price', line['poster_details'])
        self.assertNotIn('stock', line['poster_details'])
        self.poster.refresh_from_db()
        self.assertFalse(self.poster.is_active)

    def test_status_is_current_and_customer_label_does_not_claim_payment(self):
        self.authenticate(self.customer_a)

        status_labels = {
            'PENDING': 'Order Placed',
            'PROCESSING': 'Processing',
            'SHIPPED': 'Shipped',
            'OUT_FOR_DELIVERY': 'Out for Delivery',
            'DELIVERED': 'Delivered',
            'CANCELLED': 'Cancelled',
        }
        for value, label in status_labels.items():
            with self.subTest(status=value):
                Order.objects.filter(pk=self.order_a.pk).update(status=value)
                response = self.client.get(
                    reverse('customer_order_detail', kwargs={'pk': self.order_a.pk})
                )
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.data['status'], value)
                self.assertEqual(response.data['status_display'], label)

    def test_empty_history_is_empty_and_reads_do_not_mutate_orders_or_stock(self):
        self.authenticate(self.customer_b)
        Order.objects.filter(pk=self.order_b.pk).delete()
        initial_stock = self.poster.stock
        initial_count = Order.objects.count()

        response = self.client.get(reverse('customer_my_orders'))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, [])
        self.assertEqual(Order.objects.count(), initial_count)
        self.poster.refresh_from_db()
        self.assertEqual(self.poster.stock, initial_stock)

    def test_history_and_detail_reads_do_not_mutate_order_state_or_inventory(self):
        self.authenticate(self.customer_a)
        initial_count = Order.objects.count()
        initial_status = self.order_a.status
        initial_stock = self.poster.stock

        history = self.client.get(reverse('customer_my_orders'))
        detail = self.client.get(
            reverse('customer_order_detail', kwargs={'pk': self.order_a.pk})
        )

        self.assertEqual(history.status_code, 200)
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(Order.objects.count(), initial_count)
        self.order_a.refresh_from_db()
        self.poster.refresh_from_db()
        self.assertEqual(self.order_a.status, initial_status)
        self.assertEqual(self.poster.stock, initial_stock)


class AdminOrderApiTests(TestCase):
    def setUp(self):
        self.customer = get_user_model().objects.create_user(
            email='admin-order-customer@example.test',
            password='test-password-123',
            full_name='Order Customer',
        )
        self.poster = Poster.objects.create(
            title='Admin Test Poster',
            bengali_title='অ্যাডমিন পোস্টার',
            image='posters/admin-order-test.jpg',
            base_price=Decimal('99.00'),
            stock=3,
        )
        self.order = Order.objects.create(
            user=self.customer,
            full_name='Order Recipient',
            phone='9876543210',
            address='12 Lake Road',
            city='Kolkata',
            pincode='700001',
            total_amount=Decimal('247.00'),
            status='PENDING',
            inventory_deducted=True,
            internal_notes='Private fulfilment detail',
        )
        OrderItem.objects.create(
            order=self.order,
            poster=self.poster,
            poster_title='Purchased Admin Poster',
            size='A4',
            frame_type='None',
            price=Decimal('99.00'),
            quantity=2,
        )
        OrderStatusHistory.objects.create(
            order=self.order,
            new_status='PENDING',
            actor_type='CUSTOMER',
            changed_by=str(self.customer.pk),
        )

        self.admin_collection = Mock()
        self.admin_collection.find_one.return_value = {
            'username': 'stage-admin',
            'role': 'admin',
        }
        self.logs_collection = Mock()
        self.admin_collection_patcher = patch(
            'apps.admin_auth.permissions.get_admin_collection',
            return_value=self.admin_collection,
        )
        self.logs_collection_patcher = patch(
            'apps.orders.services.audit.get_admin_logs_collection',
            return_value=self.logs_collection,
        )
        self.admin_collection_patcher.start()
        self.logs_collection_patcher.start()
        self.addCleanup(self.admin_collection_patcher.stop)
        self.addCleanup(self.logs_collection_patcher.stop)
        self.client = APIClient()
        self.authenticate_admin()

    def admin_token(self, *, username='stage-admin', role='admin', expires=None):
        return jwt.encode({
            'username': username,
            'role': role,
            'token_type': 'admin_access',
            'token_version': 0,
            'iss': 'peekpage-admin-auth',
            'aud': 'peekpage-admin-api',
            'exp': expires or datetime.now(timezone.utc) + timedelta(hours=1),
            'iat': datetime.now(timezone.utc),
        }, settings.ADMIN_JWT_SIGNING_KEY, algorithm='HS256')

    def authenticate_admin(self, **token_options):
        self.client.cookies[ADMIN_ACCESS_COOKIE_NAME] = self.admin_token(**token_options)

    def customer_token(self):
        token = AccessToken.for_user(self.customer)
        token[PASSWORD_VERSION_CLAIM] = password_version(self.customer)
        return str(token)

    def current_order(self):
        self.order.refresh_from_db()
        return self.order

    def delivery_payload(self, **values):
        self.current_order()
        return {
            'expected_updated_at': self.order.updated_at.isoformat(),
            **values,
        }

    def patch_delivery(self, **values):
        return self.client.patch(
            reverse('admin_order_delivery_patch', kwargs={'pk': self.order.pk}),
            self.delivery_payload(**values),
            format='json',
        )

    def test_admin_can_list_search_filter_paginate_and_view_order_details(self):
        second = Order.objects.create(
            user=self.customer,
            full_name='Another Recipient',
            phone='9876543212',
            address='4 Park Street',
            city='Kolkata',
            pincode='700001',
            total_amount=Decimal('99.00'),
            status='PROCESSING',
        )
        OrderItem.objects.create(
            order=second,
            poster=self.poster,
            poster_title='Second Poster',
            price=Decimal('99.00'),
            quantity=1,
        )

        all_orders = self.client.get(reverse('admin_orders_list'), {'page_size': 1})
        filtered = self.client.get(
            reverse('admin_orders_list'),
            {'status': 'PENDING', 'search': 'admin-order-customer@example.test'},
        )
        invalid_filter = self.client.get(
            reverse('admin_orders_list'),
            {'status': 'NOT_A_STATUS'},
        )
        detail = self.client.get(
            reverse('admin_order_detail', kwargs={'pk': self.order.pk})
        )

        self.assertEqual(all_orders.status_code, 200)
        self.assertEqual(all_orders.data['count'], 2)
        self.assertEqual(len(all_orders.data['results']), 1)
        self.assertEqual(filtered.status_code, 200)
        self.assertEqual([item['id'] for item in filtered.data['results']], [self.order.pk])
        self.assertEqual(invalid_filter.status_code, 400)
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.data['customer_name'], self.customer.full_name)
        self.assertEqual(detail.data['customer_email'], self.customer.email)
        self.assertEqual(detail.data['items'][0]['price'], '99.00')
        self.assertEqual(detail.data['items'][0]['line_subtotal'], '198.00')
        self.assertEqual(detail.data['internal_notes'], 'Private fulfilment detail')
        self.assertEqual(detail.data['status_history'][0]['new_status'], 'PENDING')
        self.assertIn('PROCESSING', detail.data['allowed_next_statuses'])
        self.assertNotIn('DELIVERED', detail.data['allowed_next_statuses'])
        missing_detail = self.client.get(
            reverse('admin_order_detail', kwargs={'pk': 999999})
        )
        self.assertEqual(missing_detail.status_code, 404)

    def test_admin_token_is_required_and_customer_expired_and_removed_admin_tokens_fail(self):
        self.client.cookies.pop(ADMIN_ACCESS_COOKIE_NAME, None)
        self.assertIn(
            self.client.get(reverse('admin_orders_list')).status_code,
            (401, 403),
        )

        self.client.credentials(HTTP_AUTHORIZATION='Bearer invalid-admin-token')
        self.assertIn(
            self.client.get(reverse('admin_orders_list')).status_code,
            (401, 403),
        )

        customer_token = AccessToken.for_user(self.customer)
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {customer_token}')
        self.assertIn(
            self.client.get(reverse('admin_orders_list')).status_code,
            (401, 403),
        )

        self.authenticate_admin(
            expires=datetime.now(timezone.utc) - timedelta(minutes=1)
        )
        self.assertIn(
            self.client.get(reverse('admin_orders_list')).status_code,
            (401, 403),
        )

        self.admin_collection.find_one.return_value = None
        self.authenticate_admin()
        self.assertIn(
            self.client.get(reverse('admin_orders_list')).status_code,
            (401, 403),
        )

        self.admin_collection.find_one.return_value = {
            'username': 'stage-admin',
            'role': 'viewer',
        }
        self.authenticate_admin()
        self.assertIn(
            self.client.get(reverse('admin_orders_list')).status_code,
            (401, 403),
        )

    def test_mongodb_admin_authentication_outage_is_reported_as_unavailable(self):
        self.admin_collection.find_one.side_effect = ServerSelectionTimeoutError(
            'connection details must not be returned'
        )
        self.authenticate_admin()

        response = self.client.get(reverse('admin_orders_list'))

        self.assertEqual(response.status_code, 503)
        self.assertNotIn('connection details', str(response.data))

    def test_valid_fulfilment_transitions_create_history_and_preserve_transaction_values(self):
        processing = self.patch_delivery(status='PROCESSING')
        self.assertEqual(processing.status_code, 200)

        shipped = self.patch_delivery(
            status='SHIPPED',
            courier_name='Local Test Courier',
            tracking_number='TEST-AWB-001',
            delivery_notes='Your order has been dispatched.',
        )
        self.assertEqual(shipped.status_code, 200)
        out_for_delivery = self.patch_delivery(status='OUT_FOR_DELIVERY')
        delivered = self.patch_delivery(status='DELIVERED')

        self.assertEqual(out_for_delivery.status_code, 200)
        self.assertEqual(delivered.status_code, 200)
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, 'DELIVERED')
        self.assertEqual(self.order.total_amount, Decimal('247.00'))
        self.assertEqual(self.order.items.get().price, Decimal('99.00'))
        self.assertEqual(self.order.items.get().quantity, 2)
        self.assertEqual(
            list(self.order.status_history.values_list('new_status', flat=True)),
            ['PENDING', 'PROCESSING', 'SHIPPED', 'OUT_FOR_DELIVERY', 'DELIVERED'],
        )
        self.assertTrue(all(event.changed_at for event in self.order.status_history.all()))
        self.assertGreaterEqual(self.logs_collection.insert_one.call_count, 4)
        first_audit = self.logs_collection.insert_one.call_args_list[0].args[0]
        self.assertEqual(first_audit['admin'], 'stage-admin')
        self.assertEqual(first_audit['action'], 'ORDER_STATUS_UPDATED')
        self.assertIn('status', first_audit['changed_fields'])
        self.assertNotIn('phone', first_audit)
        self.assertNotIn('address', first_audit)
        self.assertNotIn('tracking_number', first_audit)
        self.assertNotIn('token', first_audit)

    def test_invalid_transitions_and_immutable_fields_are_rejected(self):
        direct_delivery = self.patch_delivery(status='DELIVERED')
        no_courier = self.patch_delivery(status='PROCESSING')
        self.assertEqual(no_courier.status_code, 200)
        no_tracking = self.patch_delivery(
            status='SHIPPED',
            courier_name='Local Test Courier',
        )
        immutable = self.patch_delivery(
            status='SHIPPED',
            courier_name='Local Test Courier',
            tracking_number='TEST-AWB-001',
            total_amount='1.00',
        )

        self.assertEqual(direct_delivery.status_code, 409)
        self.assertEqual(no_tracking.status_code, 400)
        self.assertIn('tracking_number', no_tracking.data['field_errors'])
        self.assertEqual(immutable.status_code, 400)
        self.assertIn('total_amount', immutable.data)
        self.assertEqual(
            self.order.status_history.count(),
            2,
        )
        self.assertEqual(self.logs_collection.insert_one.call_count, 1)
        self.order.refresh_from_db()
        self.assertEqual(self.order.total_amount, Decimal('247.00'))

    def test_repeated_same_status_is_safe_and_does_not_duplicate_history_or_audit(self):
        previous_history_count = self.order.status_history.count()
        response = self.patch_delivery(status='PENDING')

        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.data['audit']['recorded'])
        self.assertTrue(response.data['audit']['not_required'])
        self.assertEqual(self.order.status_history.count(), previous_history_count)
        self.logs_collection.insert_one.assert_not_called()

    def test_stale_update_conflicts_and_returns_latest_order(self):
        old_updated_at = self.order.updated_at.isoformat()
        self.order.status = 'PROCESSING'
        self.order.save(update_fields=['status', 'updated_at'])

        response = self.client.patch(
            reverse('admin_order_delivery_patch', kwargs={'pk': self.order.pk}),
            {
                'expected_updated_at': old_updated_at,
                'status': 'SHIPPED',
                'courier_name': 'Local Test Courier',
                'tracking_number': 'TEST-AWB-001',
            },
            format='json',
        )

        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data['code'], 'stale_order')
        self.assertEqual(response.data['current_order']['status'], 'PROCESSING')
        self.assertEqual(self.logs_collection.insert_one.call_count, 0)

    def test_audit_failure_is_reported_without_claiming_database_update_failed(self):
        self.logs_collection.insert_one.side_effect = ServerSelectionTimeoutError(
            'database connection detail must not be returned'
        )

        response = self.patch_delivery(status='PROCESSING')

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['order']['status'], 'PROCESSING')
        self.assertFalse(response.data['audit']['recorded'])
        self.assertIn('reconciliation', response.data['audit']['warning'])
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, 'PROCESSING')

    def test_cancellation_restores_inventory_once_and_remains_in_customer_history(self):
        OrderItem.objects.create(
            order=self.order,
            poster=self.poster,
            poster_title='Second Line Same Poster',
            price=Decimal('99.00'),
            quantity=1,
        )
        missing_reason = self.patch_delivery(status='CANCELLED')
        self.assertEqual(missing_reason.status_code, 400)

        cancelled = self.patch_delivery(
            status='CANCELLED',
            cancellation_reason='Customer requested cancellation.',
        )
        self.assertEqual(cancelled.status_code, 200)
        self.assertEqual(cancelled.data['order']['status'], 'CANCELLED')
        self.poster.refresh_from_db()
        self.assertEqual(self.poster.stock, 6)
        self.order.refresh_from_db()
        self.assertTrue(self.order.inventory_restored)
        self.assertTrue(self.order.cancelled_at)
        self.assertEqual(self.order.cancellation_reason, 'Customer requested cancellation.')

        repeated = self.patch_delivery(
            status='CANCELLED',
            cancellation_reason='Customer requested cancellation.',
        )
        self.poster.refresh_from_db()
        self.assertEqual(repeated.status_code, 200)
        self.assertEqual(self.poster.stock, 6)
        self.assertEqual(self.order.status_history.filter(new_status='CANCELLED').count(), 1)

        customer_client = APIClient()
        customer_client.credentials(HTTP_AUTHORIZATION=f'Bearer {self.customer_token()}')
        customer_response = customer_client.get(
            reverse('customer_order_detail', kwargs={'pk': self.order.pk})
        )
        self.assertEqual(customer_response.status_code, 200)
        self.assertEqual(customer_response.data['status'], 'CANCELLED')
        self.assertEqual(
            customer_response.data['status_history'][-1]['status'],
            'CANCELLED',
        )
        self.assertNotIn('changed_by', customer_response.data['status_history'][-1])
        self.assertNotIn('internal_notes', customer_response.data)

    def test_legacy_or_dispatched_orders_are_not_cancelled_or_restocked(self):
        self.order.inventory_deducted = False
        self.order.save(update_fields=['inventory_deducted', 'updated_at'])
        legacy = self.patch_delivery(
            status='CANCELLED',
            cancellation_reason='Legacy reconciliation test.',
        )
        self.assertEqual(legacy.status_code, 409)
        self.assertEqual(legacy.data['code'], 'inventory_reconciliation_required')
        self.poster.refresh_from_db()
        self.assertEqual(self.poster.stock, 3)

        self.order.inventory_deducted = True
        self.order.status = 'SHIPPED'
        self.order.courier_name = 'Courier'
        self.order.tracking_number = 'AWB'
        self.order.save()
        dispatched = self.patch_delivery(
            status='CANCELLED',
            cancellation_reason='Too late.',
        )
        self.assertEqual(dispatched.status_code, 409)
        self.poster.refresh_from_db()
        self.assertEqual(self.poster.stock, 3)

    def test_customer_receives_actual_public_status_history_but_not_admin_identity(self):
        self.patch_delivery(
            status='PROCESSING',
            delivery_notes='Printing has begun.',
            internal_notes='Keep this internal.',
        )
        customer_client = APIClient()
        customer_client.credentials(HTTP_AUTHORIZATION=f'Bearer {self.customer_token()}')

        response = customer_client.get(
            reverse('customer_order_detail', kwargs={'pk': self.order.pk})
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['delivery_notes'], 'Printing has begun.')
        self.assertEqual(response.data['status_history'][-1]['note'], 'Printing has begun.')
        self.assertNotIn('changed_by', response.data['status_history'][-1])
        self.assertNotIn('internal_notes', response.data)

    def test_failed_history_insert_rolls_back_cancellation_and_stock(self):
        from apps.orders.models import OrderStatusHistory as HistoryModel

        with patch(
            'apps.orders.services.fulfillment.OrderStatusHistory.objects.create',
            side_effect=IntegrityError('simulated history insert failure'),
        ):
            with self.assertRaises(IntegrityError):
                update_order_fulfillment(
                    self.order.pk,
                    'stage-admin',
                    {
                        'expected_updated_at': self.order.updated_at,
                        'status': 'CANCELLED',
                        'cancellation_reason': 'Test rollback.',
                    },
                )

        self.order.refresh_from_db()
        self.poster.refresh_from_db()
        self.assertEqual(self.order.status, 'PENDING')
        self.assertFalse(self.order.inventory_restored)
        self.assertEqual(self.poster.stock, 3)
        self.assertEqual(
            HistoryModel.objects.filter(order=self.order, new_status='CANCELLED').count(),
            0,
        )


class AdminDashboardAnalyticsTests(TestCase):
    def setUp(self):
        self.customer = get_user_model().objects.create_user(
            email='dashboard-customer@example.test',
            password='test-password-123',
            full_name='Dashboard Customer',
        )
        self.admin_collection = Mock()
        self.admin_collection.find_one.return_value = {
            'username': 'dashboard-admin',
            'role': 'admin',
        }
        self.admin_patcher = patch(
            'apps.admin_auth.permissions.get_admin_collection',
            return_value=self.admin_collection,
        )
        self.admin_patcher.start()
        self.addCleanup(self.admin_patcher.stop)

        self.client = APIClient()
        self.authenticate_admin()

    def admin_token(self, *, username='dashboard-admin', role='admin', expires=None):
        return jwt.encode({
            'username': username,
            'role': role,
            'token_type': 'admin_access',
            'token_version': 0,
            'iss': 'peekpage-admin-auth',
            'aud': 'peekpage-admin-api',
            'exp': expires or datetime.now(timezone.utc) + timedelta(hours=1),
            'iat': datetime.now(timezone.utc),
        }, settings.ADMIN_JWT_SIGNING_KEY, algorithm='HS256')

    def authenticate_admin(self, **token_options):
        self.client.cookies[ADMIN_ACCESS_COOKIE_NAME] = self.admin_token(**token_options)

    def create_order(self, *, status='PENDING', amount='100.00', created_at=None):
        order = Order.objects.create(
            user=self.customer,
            full_name='Dashboard Recipient',
            phone='9876543210',
            address='Private address',
            city='Kolkata',
            pincode='700001',
            total_amount=Decimal(amount),
            status=status,
        )
        if created_at:
            Order.objects.filter(pk=order.pk).update(created_at=created_at)
            order.refresh_from_db()
        return order

    def test_dashboard_authorization_rejects_missing_customer_and_invalid_admin_tokens(self):
        response = self.client.get(reverse('admin_dashboard_stats'))
        self.assertEqual(response.status_code, 200)

        self.client.cookies.pop(ADMIN_ACCESS_COOKIE_NAME, None)
        self.assertIn(self.client.get(reverse('admin_dashboard_stats')).status_code, (401, 403))

        self.client.credentials(HTTP_AUTHORIZATION='Bearer invalid-token')
        self.assertIn(self.client.get(reverse('admin_dashboard_stats')).status_code, (401, 403))

        customer_token = AccessToken.for_user(self.customer)
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {customer_token}')
        self.assertIn(self.client.get(reverse('admin_dashboard_stats')).status_code, (401, 403))

        self.authenticate_admin(
            expires=datetime.now(timezone.utc) - timedelta(minutes=1)
        )
        self.assertIn(self.client.get(reverse('admin_dashboard_stats')).status_code, (401, 403))

        self.admin_collection.find_one.return_value = None
        self.authenticate_admin()
        self.assertIn(self.client.get(reverse('admin_dashboard_stats')).status_code, (401, 403))

        self.admin_collection.find_one.return_value = {
            'username': 'dashboard-admin',
            'role': 'operator',
        }
        self.authenticate_admin()
        self.assertIn(self.client.get(reverse('admin_dashboard_stats')).status_code, (401, 403))

    def test_empty_database_returns_zeroes_and_no_invented_activity(self):
        self.customer.delete()
        response = self.client.get(reverse('admin_dashboard_stats'))
        product_response = self.client.get(reverse('admin_poster_manage_list_create'))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(product_response.status_code, 200)
        self.assertEqual(product_response.headers['X-Low-Stock-Threshold'], '5')
        self.assertIn('X-Low-Stock-Threshold', settings.CORS_EXPOSE_HEADERS)
        self.assertIn('no-store', response.headers['Cache-Control'])
        self.assertEqual(response.data['summary']['total_orders'], 0)
        self.assertEqual(response.data['summary']['registered_customers'], 0)
        self.assertEqual(response.data['summary']['new_customers'], 0)
        self.assertEqual(response.data['summary']['total_products'], 0)
        self.assertEqual(response.data['summary']['gross_order_value'], '0.00')
        self.assertEqual(response.data['summary']['average_non_cancelled_order_value'], '0.00')
        self.assertNotIn('total_revenue', response.data)
        self.assertEqual(response.data['best_selling_products'], [])
        self.assertEqual(response.data['inventory_alerts'], [])
        self.assertTrue(all(row['orders'] == 0 for row in response.data['order_trends']))
        self.assertEqual(
            sum(row['count'] for row in response.data['order_status_distribution']),
            0,
        )
        self.assertFalse(response.data['metadata']['payment_data_available'])

    def test_order_financial_status_inventory_and_product_metrics_use_stored_records(self):
        poster = Poster.objects.create(
            title='Current Poster Title',
            bengali_title='বর্তমান পোস্টার',
            category='Classic Cinema',
            image='posters/dashboard-test.jpg',
            base_price=Decimal('999.00'),
            stock=2,
            is_active=True,
        )
        Poster.objects.create(
            title='Out of Stock Poster',
            image='posters/dashboard-out.jpg',
            base_price=Decimal('500.00'),
            stock=0,
            is_active=True,
        )
        Poster.objects.create(
            title='Inactive Poster',
            image='posters/dashboard-inactive.jpg',
            base_price=Decimal('300.00'),
            stock=3,
            is_active=False,
        )

        for order_status, amount in [
            ('PENDING', '100.00'),
            ('PROCESSING', '200.00'),
            ('SHIPPED', '300.00'),
            ('OUT_FOR_DELIVERY', '400.00'),
            ('DELIVERED', '500.00'),
            ('CANCELLED', '600.00'),
            ('LEGACY_STATUS', '700.00'),
        ]:
            self.create_order(status=order_status, amount=amount)

        delivered_order = Order.objects.get(status='DELIVERED')
        pending_order = Order.objects.get(status='PENDING')
        cancelled_order = Order.objects.get(status='CANCELLED')
        OrderItem.objects.create(
            order=delivered_order,
            poster=poster,
            poster_title='Purchased Snapshot Title',
            price=Decimal('12.50'),
            quantity=2,
        )
        OrderItem.objects.create(
            order=pending_order,
            poster=poster,
            poster_title='Another Purchased Title',
            price=Decimal('5.00'),
            quantity=3,
        )
        OrderItem.objects.create(
            order=cancelled_order,
            poster=poster,
            poster_title='Cancelled Purchased Title',
            price=Decimal('500.00'),
            quantity=100,
        )
        poster.base_price = Decimal('1999.00')
        poster.save(update_fields=['base_price'])
        get_user_model().objects.create_user(
            email='dashboard-staff@example.test',
            password='test-password-123',
            full_name='Django Staff',
            is_staff=True,
            is_superuser=True,
        )

        response = self.client.get(reverse('admin_dashboard_stats'))

        self.assertEqual(response.status_code, 200)
        summary = response.data['summary']
        self.assertEqual(summary['total_orders'], 7)
        self.assertEqual(summary['non_cancelled_orders'], 6)
        self.assertEqual(summary['unknown_status_orders'], 1)
        self.assertEqual(summary['pending_orders'], 1)
        self.assertEqual(summary['processing_orders'], 1)
        self.assertEqual(summary['shipped_orders'], 1)
        self.assertEqual(summary['out_for_delivery_orders'], 1)
        self.assertEqual(summary['delivered_orders'], 1)
        self.assertEqual(summary['cancelled_orders'], 1)
        self.assertEqual(summary['gross_order_value'], '2800.00')
        self.assertEqual(summary['non_cancelled_order_value'], '2200.00')
        self.assertEqual(summary['cancelled_order_value'], '600.00')
        self.assertEqual(summary['delivered_order_value'], '500.00')
        self.assertEqual(summary['average_non_cancelled_order_value'], '366.67')
        self.assertEqual(summary['registered_customers'], 1)
        self.assertEqual(summary['customers_with_orders'], 1)
        self.assertEqual(summary['repeat_customers'], 1)
        self.assertEqual(summary['total_products'], 3)
        self.assertEqual(summary['active_products'], 2)
        self.assertEqual(summary['inactive_products'], 1)
        self.assertEqual(summary['available_stock'], 5)
        self.assertEqual(summary['active_available_stock'], 2)
        self.assertEqual(summary['low_stock_products'], 1)
        self.assertEqual(summary['out_of_stock_products'], 1)
        self.assertEqual(
            sum(row['count'] for row in response.data['order_status_distribution']),
            summary['total_orders'],
        )
        self.assertEqual(
            sum(row['unknown_status_orders'] for row in response.data['order_trends']),
            1,
        )

        bestseller = response.data['best_selling_products'][0]
        self.assertEqual(bestseller['poster_id'], poster.pk)
        self.assertEqual(bestseller['title'], 'Purchased Snapshot Title')
        self.assertEqual(bestseller['total_ordered_quantity'], 5)
        self.assertEqual(bestseller['distinct_orders'], 2)
        self.assertEqual(bestseller['historical_merchandise_value'], '40.00')
        self.assertTrue(any(
            row['status'] == 'LEGACY_STATUS'
            for row in response.data['order_status_distribution']
        ))
        self.assertEqual(
            {item['alert_type'] for item in response.data['inventory_alerts']},
            {'LOW_STOCK', 'OUT_OF_STOCK'},
        )
        self.assertEqual(response.data['metadata']['low_stock_threshold'], 5)
        category = next(
            row for row in response.data['category_performance']
            if row['category'] == 'Classic Cinema'
        )
        self.assertEqual(category['ordered_units'], 5)
        self.assertEqual(category['non_cancelled_merchandise_value'], '40.00')
        self.assertEqual(response.data['recent_orders'][0]['total_amount'], '700.00')
        self.assertNotIn('phone', response.data['recent_orders'][0])
        self.assertNotIn('address', response.data['recent_orders'][0])
        self.assertEqual(Order.objects.count(), 7)
        self.assertEqual(Poster.objects.get(pk=poster.pk).stock, 2)
        self.assertEqual(Order.objects.get(status='CANCELLED').status, 'CANCELLED')

    def test_date_range_is_inclusive_in_asia_kolkata_and_validated(self):
        today = django_timezone.localdate()
        start_date = today - timedelta(days=3)
        end_date = today - timedelta(days=2)

        def local_time(day, hour=12, minute=0):
            return django_timezone.make_aware(datetime.combine(
                day,
                datetime.min.time().replace(hour=hour, minute=minute),
            ))

        self.create_order(
            status='PENDING',
            created_at=local_time(start_date),
        )
        self.create_order(
            status='DELIVERED',
            created_at=local_time(end_date, 23, 59),
        )
        self.create_order(
            status='CANCELLED',
            created_at=local_time(end_date + timedelta(days=1)),
        )

        response = self.client.get(
            reverse('admin_dashboard_stats'),
            {'start_date': start_date.isoformat(), 'end_date': end_date.isoformat()},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['summary']['total_orders'], 2)
        self.assertEqual(response.data['summary']['cancelled_orders'], 0)
        self.assertEqual(response.data['metadata']['start_date'], start_date.isoformat())
        self.assertTrue(response.data['metadata']['end_date_inclusive'])
        self.assertEqual(response.data['metadata']['timezone'], 'Asia/Kolkata')
        self.assertEqual(response.data['metadata']['trend_granularity'], 'daily')
        new_active_customer = get_user_model().objects.create_user(
            email='dashboard-new-active@example.test',
            password='test-password-123',
            full_name='New Active Customer',
        )
        new_inactive_customer = get_user_model().objects.create_user(
            email='dashboard-new-inactive@example.test',
            password='test-password-123',
            full_name='New Inactive Customer',
            is_active=False,
        )
        get_user_model().objects.filter(
            pk__in=[new_active_customer.pk, new_inactive_customer.pk],
        ).update(created_at=local_time(end_date, 15, 0))
        get_user_model().objects.create_user(
            email='dashboard-new-staff@example.test',
            password='test-password-123',
            full_name='Dashboard Staff',
            is_staff=True,
            is_superuser=True,
        )
        response = self.client.get(
            reverse('admin_dashboard_stats'),
            {'start_date': start_date.isoformat(), 'end_date': end_date.isoformat()},
        )
        self.assertEqual(response.data['summary']['registered_customers'], 3)
        self.assertEqual(response.data['summary']['active_customers'], 2)
        self.assertEqual(response.data['summary']['new_customers'], 2)
        self.assertEqual(
            sum(row['registrations'] for row in response.data['customer_registration_trends']),
            2,
        )
        self.assertEqual(len(response.data['order_trends']), 2)
        self.assertEqual(
            self.client.get(reverse('admin_dashboard_stats'), {'start_date': 'invalid'}).status_code,
            400,
        )
        self.assertEqual(
            self.client.get(
                reverse('admin_dashboard_stats'),
                {'start_date': end_date.isoformat(), 'end_date': start_date.isoformat()},
            ).status_code,
            400,
        )
        self.assertEqual(
            self.client.get(
                reverse('admin_dashboard_stats'),
                {'start_date': start_date.isoformat()},
            ).status_code,
            400,
        )
        self.assertEqual(
            self.client.get(
                reverse('admin_dashboard_stats'),
                {
                    'start_date': (today + timedelta(days=1)).isoformat(),
                    'end_date': (today + timedelta(days=1)).isoformat(),
                },
            ).status_code,
            400,
        )

    def test_weekly_monthly_and_bounded_all_time_trends(self):
        today = django_timezone.localdate()
        oldest = today - timedelta(days=8 * 365)
        oldest_timestamp = django_timezone.make_aware(
            datetime.combine(oldest, datetime.min.time())
        )
        get_user_model().objects.filter(pk=self.customer.pk).update(
            created_at=oldest_timestamp,
        )
        self.create_order(status='PENDING', created_at=oldest_timestamp)

        all_time = self.client.get(reverse('admin_dashboard_stats'))
        self.assertEqual(all_time.status_code, 200)
        self.assertTrue(all_time.data['metadata']['trend_range_is_limited'])
        self.assertEqual(len(all_time.data['order_trends']), 60)
        self.assertEqual(all_time.data['metadata']['trend_start_date'], all_time.data['order_trends'][0]['period'] + '-01')
        self.assertEqual(all_time.data['order_trends'][-1]['period'], today.strftime('%Y-%m'))

        weekly_start = today - timedelta(days=100)
        self.create_order(
            status='PROCESSING',
            created_at=django_timezone.make_aware(
                datetime.combine(weekly_start, datetime.min.time())
            ),
        )
        self.create_order(status='DELIVERED')
        weekly = self.client.get(
            reverse('admin_dashboard_stats'),
            {'start_date': weekly_start.isoformat(), 'end_date': today.isoformat()},
        )
        self.assertEqual(weekly.data['metadata']['trend_granularity'], 'weekly')
        self.assertEqual(sum(row['orders'] for row in weekly.data['order_trends']), 2)
        self.assertEqual(
            weekly.data['order_trends'][0]['period'],
            (weekly_start - timedelta(days=weekly_start.weekday())).isoformat(),
        )

        monthly_start = today - timedelta(days=400)
        monthly = self.client.get(
            reverse('admin_dashboard_stats'),
            {'start_date': monthly_start.isoformat(), 'end_date': today.isoformat()},
        )
        self.assertEqual(monthly.data['metadata']['trend_granularity'], 'monthly')
        self.assertEqual(sum(row['orders'] for row in monthly.data['order_trends']), 2)
        self.assertEqual(monthly.data['order_trends'][-1]['period'], today.strftime('%Y-%m'))

    def test_dashboard_query_count_does_not_scale_with_order_or_product_rows(self):
        poster = Poster.objects.create(
            title='Query Count Poster',
            image='posters/query-count.jpg',
            base_price=Decimal('10.00'),
            stock=8,
        )
        self.create_order(status='PENDING')

        with CaptureQueriesContext(connection) as initial_queries:
            initial_response = self.client.get(reverse('admin_dashboard_stats'))
        self.assertEqual(initial_response.status_code, 200)

        for index in range(8):
            self.create_order(status='PROCESSING', amount=f'{index + 1}.00')
            Poster.objects.create(
                title=f'Query Count Poster {index}',
                image=f'posters/query-count-{index}.jpg',
                base_price=Decimal('10.00'),
                stock=index,
            )
        OrderItem.objects.create(
            order=Order.objects.order_by('-pk').first(),
            poster=poster,
            price=Decimal('10.00'),
            quantity=1,
        )

        with CaptureQueriesContext(connection) as expanded_queries:
            expanded_response = self.client.get(reverse('admin_dashboard_stats'))
        self.assertEqual(expanded_response.status_code, 200)
        self.assertEqual(len(initial_queries), len(expanded_queries))
        self.assertLessEqual(len(expanded_queries), 20)

    def test_recent_activity_returns_sanitized_records_and_reports_mongo_failure(self):
        logs_collection = Mock()
        logs_collection.find.return_value.sort.return_value.limit.return_value = [{
            'admin': 'dashboard-admin',
            'action': 'ORDER_STATUS_UPDATED',
            'timestamp': datetime.now(timezone.utc),
            'order_id': 12,
            'password': 'must-not-be-exposed',
            'ip': '127.0.0.1',
        }]
        logs_patcher = patch(
            'apps.admin_auth.views.get_admin_logs_collection',
            return_value=logs_collection,
        )
        logs_patcher.start()
        self.addCleanup(logs_patcher.stop)

        response = self.client.get(reverse('admin_audit_logs'), {'limit': 5})

        self.assertEqual(response.status_code, 200)
        self.assertIn('no-store', response.headers['Cache-Control'])
        self.assertTrue(response.data['available'])
        self.assertEqual(response.data['logs'][0]['action'], 'ORDER_STATUS_UPDATED')
        self.assertNotIn('password', response.data['logs'][0])
        self.assertNotIn('ip', response.data['logs'][0])

        logs_patcher.stop()
        failed_patcher = patch(
            'apps.admin_auth.views.get_admin_logs_collection',
            side_effect=ServerSelectionTimeoutError('sensitive connection string'),
        )
        failed_patcher.start()
        self.addCleanup(failed_patcher.stop)
        failed_response = self.client.get(reverse('admin_audit_logs'))
        self.assertEqual(failed_response.status_code, 503)
        self.assertFalse(failed_response.data['available'])
        self.assertNotIn('sensitive connection string', str(failed_response.data))


@skipUnless(connection.vendor == 'postgresql', 'PostgreSQL row-locking semantics are required.')
class CheckoutConcurrencyTests(TransactionTestCase):
    reset_sequences = True

    def setUp(self):
        cache.clear()
        self.user = get_user_model().objects.create_user(
            email='concurrent@example.test',
            password='test-password-123',
            full_name='Concurrent Customer',
        )
        self.poster = Poster.objects.create(
            title='One Copy Poster',
            image='posters/one-copy.jpg',
            base_price=Decimal('100.00'),
            stock=1,
        )

    def request_payload(self):
        return {
            'full_name': 'Concurrent Customer',
            'phone': '9876543210',
            'address': '12 Lake Road',
            'city': 'Kolkata',
            'pincode': '700001',
            'expected_total': '149.00',
            'items': [{
                'poster_id': self.poster.pk,
                'size': 'A4',
                'frame_type': 'None',
                'quantity': 1,
            }],
        }

    def submit(self, key, barrier):
        close_old_connections()
        barrier.wait()
        client = APIClient()
        client.force_authenticate(self.user)
        response = client.post(
            reverse('customer_checkout'),
            self.request_payload(),
            format='json',
            HTTP_IDEMPOTENCY_KEY=key,
        )
        close_old_connections()
        return response.status_code

    def submit_coupon(self, key, barrier, user, poster):
        close_old_connections()
        barrier.wait()
        client = APIClient()
        client.force_authenticate(user)
        response = client.post(
            reverse('customer_checkout'),
            {
                'full_name': 'Concurrent Coupon Customer',
                'phone': '9876543210',
                'address': '12 Lake Road',
                'city': 'Kolkata',
                'pincode': '700001',
                'coupon_code': 'RACE10',
                'expected_total': '139.00',
                'items': [{
                    'poster_id': poster.pk,
                    'size': 'A4',
                    'frame_type': 'None',
                    'quantity': 1,
                }],
            },
            format='json',
            HTTP_IDEMPOTENCY_KEY=key,
        )
        close_old_connections()
        return response.status_code

    def test_concurrent_distinct_checkouts_never_oversell(self):
        barrier = Barrier(2)
        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(
                lambda key: self.submit(key, barrier),
                ['distinct-key-0001', 'distinct-key-0002'],
            ))

        self.poster.refresh_from_db()
        self.assertCountEqual(results, [201, 409])
        self.assertEqual(self.poster.stock, 0)
        self.assertEqual(Order.objects.count(), 1)

    def test_concurrent_identical_idempotent_requests_deduct_stock_once(self):
        barrier = Barrier(2)
        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(
                lambda _: self.submit('same-key-checkout-001', barrier),
                range(2),
            ))

        self.poster.refresh_from_db()
        self.assertCountEqual(results, [201, 200])
        self.assertEqual(self.poster.stock, 0)
        self.assertEqual(Order.objects.count(), 1)

    def test_coupon_usage_limit_is_serialized_across_distinct_products(self):
        second_user = get_user_model().objects.create_user(
            email='concurrent-coupon@example.test',
            password='test-password-123',
            full_name='Concurrent Coupon Customer',
        )
        second_poster = Poster.objects.create(
            title='Second Coupon Poster',
            image='posters/second-coupon.jpg',
            base_price=Decimal('100.00'),
            stock=1,
        )
        now = django_timezone.now()
        coupon = Coupon.objects.create(
            code='RACE10',
            discount_type='PERCENTAGE',
            discount_value=Decimal('10.00'),
            min_order_amount=Decimal('0.00'),
            start_date=now - timedelta(days=1),
            expiry_date=now + timedelta(days=1),
            usage_limit=1,
            per_customer_limit=1,
            is_active=True,
        )
        barrier = Barrier(2)
        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(
                lambda args: self.submit_coupon(*args),
                [
                    ('coupon-key-0001', barrier, self.user, self.poster),
                    ('coupon-key-0002', barrier, second_user, second_poster),
                ],
            ))

        coupon.refresh_from_db()
        self.assertCountEqual(results, [201, 400])
        self.assertEqual(CouponUsage.objects.filter(coupon=coupon).count(), 1)
        self.assertEqual(coupon.usage_count, 1)
        self.assertEqual(Order.objects.count(), 1)


@skipUnless(connection.vendor == 'postgresql', 'PostgreSQL row-locking semantics are required.')
class AdminFulfillmentConcurrencyTests(TransactionTestCase):
    reset_sequences = True

    def setUp(self):
        self.customer = get_user_model().objects.create_user(
            email='fulfillment-concurrent@example.test',
            password='test-password-123',
            full_name='Fulfilment Customer',
        )
        self.poster = Poster.objects.create(
            title='Concurrent Cancellation Poster',
            image='posters/concurrent-cancel.jpg',
            base_price=Decimal('99.00'),
            stock=3,
        )
        self.order = Order.objects.create(
            user=self.customer,
            full_name='Fulfilment Recipient',
            phone='9876543210',
            address='12 Lake Road',
            city='Kolkata',
            pincode='700001',
            total_amount=Decimal('247.00'),
            status='PENDING',
            inventory_deducted=True,
        )
        OrderItem.objects.create(
            order=self.order,
            poster=self.poster,
            poster_title='Concurrent Cancellation Poster',
            price=Decimal('99.00'),
            quantity=2,
        )
        self.admin_collection = Mock()
        self.admin_collection.find_one.return_value = {
            'username': 'concurrent-admin',
            'role': 'admin',
        }
        self.logs_collection = Mock()
        self.admin_collection_patcher = patch(
            'apps.admin_auth.permissions.get_admin_collection',
            return_value=self.admin_collection,
        )
        self.logs_collection_patcher = patch(
            'apps.orders.services.audit.get_admin_logs_collection',
            return_value=self.logs_collection,
        )
        self.admin_collection_patcher.start()
        self.logs_collection_patcher.start()
        self.addCleanup(self.admin_collection_patcher.stop)
        self.addCleanup(self.logs_collection_patcher.stop)

    def admin_token(self):
        now = datetime.now(timezone.utc)
        return jwt.encode({
            'username': 'concurrent-admin',
            'role': 'admin',
            'token_type': 'admin_access',
            'token_version': 0,
            'iss': 'peekpage-admin-auth',
            'aud': 'peekpage-admin-api',
            'exp': now + timedelta(hours=1),
            'iat': now,
        }, settings.ADMIN_JWT_SIGNING_KEY, algorithm='HS256')

    def cancel_order(self, barrier, expected_updated_at):
        close_old_connections()
        barrier.wait()
        client = APIClient()
        client.cookies[ADMIN_ACCESS_COOKIE_NAME] = self.admin_token()
        response = client.patch(
            reverse('admin_order_delivery_patch', kwargs={'pk': self.order.pk}),
            {
                'expected_updated_at': expected_updated_at,
                'status': 'CANCELLED',
                'cancellation_reason': 'Concurrent duplicate cancellation test.',
            },
            format='json',
        )
        result = response.status_code
        close_old_connections()
        return result

    def checkout_one_item(self, barrier):
        close_old_connections()
        barrier.wait()
        client = APIClient()
        client.force_authenticate(self.customer)
        response = client.post(
            reverse('customer_checkout'),
            {
                'full_name': 'Fulfilment Customer',
                'phone': '9876543210',
                'address': '12 Lake Road',
                'city': 'Kolkata',
                'pincode': '700001',
                'expected_total': '148.00',
                'items': [{
                    'poster_id': self.poster.pk,
                    'size': 'A4',
                    'frame_type': 'None',
                    'quantity': 1,
                }],
            },
            format='json',
            HTTP_IDEMPOTENCY_KEY='concurrent-checkout-stage8-1',
        )
        result = response.status_code
        close_old_connections()
        return result

    def test_concurrent_cancellation_restores_inventory_once(self):
        expected_updated_at = self.order.updated_at.isoformat()
        barrier = Barrier(2)
        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(
                lambda _: self.cancel_order(barrier, expected_updated_at),
                range(2),
            ))

        self.order.refresh_from_db()
        self.poster.refresh_from_db()
        self.assertCountEqual(results, [200, 409])
        self.assertEqual(self.order.status, 'CANCELLED')
        self.assertTrue(self.order.inventory_restored)
        self.assertEqual(self.poster.stock, 5)
        self.assertEqual(self.order.status_history.filter(new_status='CANCELLED').count(), 1)

    def test_checkout_racing_with_cancellation_preserves_stock(self):
        expected_updated_at = self.order.updated_at.isoformat()
        barrier = Barrier(2)
        with ThreadPoolExecutor(max_workers=2) as executor:
            cancellation = executor.submit(
                self.cancel_order,
                barrier,
                expected_updated_at,
            )
            checkout = executor.submit(self.checkout_one_item, barrier)
            results = [cancellation.result(), checkout.result()]

        self.order.refresh_from_db()
        self.poster.refresh_from_db()
        self.assertEqual(results, [200, 201])
        self.assertEqual(self.order.status, 'CANCELLED')
        self.assertEqual(self.poster.stock, 4)
        self.assertEqual(Order.objects.count(), 2)
