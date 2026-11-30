"""
Order Management Improvements Unit Tests
-----------------------------------------
Tests complete order lifecycle transitions, separate order & payment statuses,
pricing breakdown, internal notes, invoice generation, packing slips,
return requests, and CSV export.
"""

from decimal import Decimal
from unittest.mock import Mock, patch
from django.test import SimpleTestCase
from django.utils import timezone
from rest_framework.test import APIRequestFactory

from apps.orders.models import Order, OrderItem, OrderStatusHistory, ReturnRequest
from apps.orders.serializers import (
    AdminOrderListSerializer,
    AdminOrderDetailSerializer,
    ReturnRequestSerializer,
)
from apps.orders.services.fulfillment import (
    ALLOWED_STATUS_TRANSITIONS,
    CANCELLABLE_STATUSES,
    allowed_next_statuses,
    update_order_fulfillment,
    FulfillmentError,
)
from apps.orders.services.documents import (
    get_invoice_data,
    render_invoice_html,
    get_packing_slip_data,
    render_packing_slip_html,
)
from apps.orders.admin_views import (
    AdminPortalOrderListView,
    AdminPortalOrderDetailView,
    AdminPortalOrderInvoiceView,
    AdminPortalOrderPackingSlipView,
    AdminPortalReturnRequestListView,
    AdminPortalReturnRequestReviewView,
    AdminPortalOrderCsvExportView,
)


class OrderStatusTransitionsTests(SimpleTestCase):
    def test_allowed_status_transitions_completeness(self):
        """Verify all 11 lifecycle statuses exist in transition map."""
        expected_statuses = {
            'PENDING', 'CONFIRMED', 'PROCESSING', 'PACKED', 'SHIPPED',
            'OUT_FOR_DELIVERY', 'DELIVERED', 'CANCELLED', 'FAILED_DELIVERY',
            'RETURNED', 'REFUNDED'
        }
        self.assertEqual(set(ALLOWED_STATUS_TRANSITIONS.keys()), expected_statuses)

        self.assertEqual(ALLOWED_STATUS_TRANSITIONS['PENDING'], {'CONFIRMED', 'PROCESSING', 'CANCELLED'})
        self.assertEqual(ALLOWED_STATUS_TRANSITIONS['CONFIRMED'], {'PROCESSING', 'CANCELLED'})
        self.assertEqual(ALLOWED_STATUS_TRANSITIONS['PROCESSING'], {'PACKED', 'SHIPPED', 'CANCELLED'})
        self.assertEqual(ALLOWED_STATUS_TRANSITIONS['PACKED'], {'SHIPPED', 'CANCELLED'})
        self.assertIn('OUT_FOR_DELIVERY', ALLOWED_STATUS_TRANSITIONS['SHIPPED'])
        self.assertIn('FAILED_DELIVERY', ALLOWED_STATUS_TRANSITIONS['SHIPPED'])
        self.assertEqual(ALLOWED_STATUS_TRANSITIONS['DELIVERED'], {'RETURNED'})
        self.assertEqual(ALLOWED_STATUS_TRANSITIONS['RETURNED'], {'REFUNDED'})

    def test_cancellable_statuses(self):
        self.assertIn('PENDING', CANCELLABLE_STATUSES)
        self.assertIn('CONFIRMED', CANCELLABLE_STATUSES)
        self.assertIn('PROCESSING', CANCELLABLE_STATUSES)
        self.assertIn('PACKED', CANCELLABLE_STATUSES)
        self.assertNotIn('SHIPPED', CANCELLABLE_STATUSES)
        self.assertNotIn('DELIVERED', CANCELLABLE_STATUSES)

    def test_invalid_status_transition_raises_fulfillment_error(self):
        now = timezone.now()
        fake_order = Mock(
            pk=1,
            id=1,
            status='DELIVERED',
            updated_at=now,
        )

        with patch('django.db.transaction.Atomic.__enter__', return_value=None), \
             patch('django.db.transaction.Atomic.__exit__', return_value=None), \
             patch('apps.orders.models.Order.objects.select_for_update') as mock_select:
            mock_select.return_value.get.return_value = fake_order
            with self.assertRaises(FulfillmentError) as ctx:
                update_order_fulfillment(
                    order_id=1,
                    actor_username='admin',
                    values={
                        'expected_updated_at': now,
                        'status': 'PROCESSING',  # Cannot jump from DELIVERED to PROCESSING
                    },
                )
            self.assertEqual(ctx.exception.code, 'invalid_status_transition')

    def test_concurrency_stale_order_protection(self):
        past_time = timezone.now() - timezone.timedelta(minutes=5)
        current_time = timezone.now()
        fake_order = Mock(
            pk=2,
            id=2,
            status='PENDING',
            updated_at=current_time,
        )

        with patch('django.db.transaction.Atomic.__enter__', return_value=None), \
             patch('django.db.transaction.Atomic.__exit__', return_value=None), \
             patch('apps.orders.models.Order.objects.select_for_update') as mock_select:
            mock_select.return_value.get.return_value = fake_order
            with self.assertRaises(FulfillmentError) as ctx:
                update_order_fulfillment(
                    order_id=2,
                    actor_username='admin',
                    values={
                        'expected_updated_at': past_time,  # Stale timestamp
                        'status': 'CONFIRMED',
                    },
                )
            self.assertEqual(ctx.exception.code, 'stale_order')
            self.assertEqual(ctx.exception.status_code, 409)


class OrderDocumentsTests(SimpleTestCase):
    def test_invoice_data_and_html_generation(self):
        now = timezone.now()
        fake_poster = Mock(
            pk=101,
            title='Pather Panchali',
            bengali_title='পথের পাঁচালী',
            sku='PST-PP-001',
            image=None,
        )
        fake_item = Mock(
            id=1,
            poster=fake_poster,
            poster_id=101,
            poster_title='Pather Panchali',
            size='A3',
            frame_type='Teak Wood',
            price=Decimal('450.00'),
            quantity=2,
        )

        fake_user = Mock(id=7, full_name='Soumitra Chatterjee', email='soumitra@example.com')

        fake_order = Mock(
            id=42,
            pk=42,
            user=fake_user,
            full_name='Soumitra Chatterjee',
            phone='01712345678',
            address='14 Ray Street',
            city='Kolkata',
            pincode='700029',
            billing_address='14 Ray Street, Kolkata',
            total_amount=Decimal('950.00'),
            tax_amount=Decimal('50.00'),
            shipping_charge=Decimal('50.00'),
            discount_amount=Decimal('100.00'),
            coupon_code='SATYAJIT10',
            status='CONFIRMED',
            payment_status='PAID',
            payment_method='UPI',
            courier_name='Blue Dart',
            tracking_number='BLU123456789',
            delivery_notes='Leave with security',
            internal_notes='VIP art customer',
            created_at=now,
        )
        fake_order.get_status_display = Mock(return_value='Confirmed')
        fake_order.get_payment_status_display = Mock(return_value='Paid')

        item_qs_mock = Mock()
        item_qs_mock.all.return_value = [fake_item]
        fake_order.items.select_related.return_value = item_qs_mock

        data = get_invoice_data(fake_order)
        self.assertEqual(data['invoice_number'], f"INV-42-{now.strftime('%Y%m%d')}")
        self.assertEqual(data['order_id'], 42)
        self.assertEqual(data['payment_status'], 'PAID')
        self.assertEqual(data['payment_method'], 'UPI')
        self.assertEqual(data['financials']['subtotal'], 900.0)
        self.assertEqual(data['financials']['grand_total'], 950.0)
        self.assertEqual(len(data['items']), 1)
        self.assertEqual(data['items'][0]['sku'], 'PST-PP-001')

        html = render_invoice_html(data)
        self.assertIn('TAX INVOICE', html)
        self.assertIn('Pather Panchali', html)
        self.assertIn('পথের পাঁচালী', html)
        self.assertIn('Soumitra Chatterjee', html)
        self.assertIn('PeekPage Atelier', html)
        self.assertIn('₹950.00', html)

    def test_packing_slip_data_and_html_generation(self):
        now = timezone.now()
        fake_poster = Mock(
            pk=102,
            title='Charulata',
            bengali_title='চারুলতা',
            sku='PST-CHA-002',
        )
        fake_item = Mock(
            id=2,
            poster=fake_poster,
            poster_id=102,
            poster_title='Charulata',
            size='A4',
            frame_type='Black Wood',
            quantity=3,
        )

        fake_order = Mock(
            id=50,
            pk=50,
            full_name='Madhabi Mukherjee',
            phone='01799999999',
            address='22 Lake View Rd',
            city='Dhaka',
            pincode='1205',
            courier_name='Pathao Express',
            tracking_number='PTH-88899',
            tracking_url='https://tracking.pathao.com/PTH-88899',
            delivery_notes='Handle with care - fragile glass frame',
            internal_notes='Double bubble-wrap requested',
            created_at=now,
        )

        item_qs_mock = Mock()
        item_qs_mock.all.return_value = [fake_item]
        fake_order.items.select_related.return_value = item_qs_mock

        slip_data = get_packing_slip_data(fake_order)
        self.assertEqual(slip_data['slip_number'], 'PACK-50')
        self.assertEqual(slip_data['order_id'], 50)
        self.assertEqual(slip_data['total_items_count'], 3)
        self.assertEqual(slip_data['courier_name'], 'Pathao Express')

        html = render_packing_slip_html(slip_data)
        self.assertIn('WAREHOUSE PACKING SLIP', html)
        self.assertIn('Madhabi Mukherjee', html)
        self.assertIn('Charulata', html)
        self.assertIn('PST-CHA-002', html)
        self.assertIn('Handle with care', html)


class OrderSerializerPricingBreakdownTests(SimpleTestCase):
    def test_pricing_breakdown_calculation(self):
        now = timezone.now()
        fake_item1 = Mock(price=Decimal('200.00'), quantity=2)
        fake_item2 = Mock(price=Decimal('150.00'), quantity=1)

        fake_order = Mock(
            id=88,
            pk=88,
            full_name='Customer Name',
            phone='01700000000',
            city='Kolkata',
            pincode='700001',
            status='PENDING',
            payment_status='PENDING',
            courier_name='',
            tracking_number='',
            created_at=now,
            updated_at=now,
            discount_amount=Decimal('50.00'),
            shipping_charge=Decimal('60.00'),
            tax_amount=Decimal('25.00'),
            total_amount=Decimal('585.00'),
            items=Mock(),
            user=Mock(full_name='Customer Name', email='customer@example.com'),
        )
        fake_order.items.all.return_value = [fake_item1, fake_item2]
        fake_order.get_status_display = Mock(return_value='Pending')
        fake_order.get_payment_status_display = Mock(return_value='Payment Pending')

        serializer = AdminOrderDetailSerializer(fake_order)
        breakdown = serializer.get_pricing_breakdown(fake_order)

        self.assertEqual(breakdown['subtotal'], 550.00)
        self.assertEqual(breakdown['discount_amount'], 50.00)
        self.assertEqual(breakdown['shipping_charge'], 60.00)
        self.assertEqual(breakdown['tax_amount'], 25.00)
        self.assertEqual(breakdown['total_amount'], 585.00)


class OrderAdminApiViewTests(SimpleTestCase):
    def setUp(self):
        self.factory = APIRequestFactory()
        self.admin_user = {'username': 'orders-director', 'role': 'admin'}
        self.perm_patcher = patch(
            'apps.admin_auth.permissions.IsMongoDBAdminAuthenticated.has_permission',
            return_value=True,
        )
        self.perm_patcher.start()
        self.addCleanup(self.perm_patcher.stop)

    def test_invoice_view_json_and_html(self):
        now = timezone.now()
        fake_order = Mock(
            id=12,
            pk=12,
            created_at=now,
            user=Mock(id=1, full_name='Aparna Sen', email='aparna@example.com'),
            full_name='Aparna Sen',
            phone='01700000000',
            address='Alipore',
            city='Kolkata',
            pincode='700027',
            billing_address='',
            total_amount=Decimal('600.00'),
            tax_amount=Decimal('0.00'),
            shipping_charge=Decimal('0.00'),
            discount_amount=Decimal('0.00'),
            coupon_code='',
            status='DELIVERED',
            payment_status='PAID',
            payment_method='CARD',
            courier_name='Delhivery',
            tracking_number='DEL123',
            delivery_notes='',
            internal_notes='',
            items=Mock(),
        )
        fake_order.get_status_display = Mock(return_value='Delivered')
        fake_order.get_payment_status_display = Mock(return_value='Paid')
        fake_order.items.select_related.return_value.all.return_value = []

        with patch('apps.orders.models.Order.objects.get', return_value=fake_order):
            # 1. JSON response
            req_json = self.factory.get('/api/admin-portal/orders/12/invoice/')
            req_json.admin_user = self.admin_user
            view = AdminPortalOrderInvoiceView.as_view()
            resp_json = view(req_json, pk=12)
            self.assertEqual(resp_json.status_code, 200)
            self.assertEqual(resp_json.data['order_id'], 12)
            self.assertEqual(resp_json.data['payment_status'], 'PAID')

            # 2. HTML printable response
            req_html = self.factory.get('/api/admin-portal/orders/12/invoice/?format=html')
            req_html.admin_user = self.admin_user
            resp_html = view(req_html, pk=12)
            self.assertEqual(resp_html.status_code, 200)
            self.assertIn('text/html', resp_html['Content-Type'])
            self.assertIn(b'TAX INVOICE', resp_html.content)

    def test_packing_slip_view_json_and_html(self):
        now = timezone.now()
        fake_order = Mock(
            id=14,
            pk=14,
            created_at=now,
            user=Mock(id=2, full_name='Tapas Paul', email='tapas@example.com'),
            full_name='Tapas Paul',
            phone='01711111111',
            address='Behala',
            city='Kolkata',
            pincode='700034',
            courier_name='Ecom Express',
            tracking_number='ECOM99',
            delivery_notes='',
            internal_notes='',
            items=Mock(),
        )
        fake_order.items.select_related.return_value.all.return_value = []

        with patch('apps.orders.models.Order.objects.get', return_value=fake_order):
            # 1. JSON response
            req_json = self.factory.get('/api/admin-portal/orders/14/packing-slip/')
            req_json.admin_user = self.admin_user
            view = AdminPortalOrderPackingSlipView.as_view()
            resp_json = view(req_json, pk=14)
            self.assertEqual(resp_json.status_code, 200)
            self.assertEqual(resp_json.data['order_id'], 14)
            self.assertEqual(resp_json.data['courier_name'], 'Ecom Express')

            # 2. HTML printable response
            req_html = self.factory.get('/api/admin-portal/orders/14/packing-slip/?format=html')
            req_html.admin_user = self.admin_user
            resp_html = view(req_html, pk=14)
            self.assertEqual(resp_html.status_code, 200)
            self.assertIn('text/html', resp_html['Content-Type'])
            self.assertIn(b'WAREHOUSE PACKING SLIP', resp_html.content)

    def test_return_request_lifecycle(self):
        now = timezone.now()
        fake_user = Mock(id=8, full_name='Uttam Kumar', email='uttam@example.com')
        fake_order = Mock(
            id=77,
            pk=77,
            user=fake_user,
            total_amount=Decimal('1200.00'),
            status='DELIVERED',
            payment_status='PAID',
            save=Mock(),
        )
        fake_return = Mock(
            id=5,
            pk=5,
            order=fake_order,
            customer=fake_user,
            reason='Framing acrylic had a small scratch on corner',
            status='PENDING',
            get_status_display=Mock(return_value='Pending Review'),
            admin_notes='',
            refund_amount=Decimal('1200.00'),
            reviewed_by='',
            reviewed_at=None,
            requested_at=now,
            updated_at=now,
            save=Mock(),
        )

        # 1. Create return request
        post_req = self.factory.post(
            '/api/admin-portal/orders/77/returns/',
            {'reason': 'Framing acrylic had a small scratch on corner'},
            format='json',
        )
        post_req.admin_user = self.admin_user

        with patch('apps.orders.models.Order.objects.get', return_value=fake_order), \
             patch('apps.orders.models.ReturnRequest.objects.create', return_value=fake_return):
            view_create = AdminPortalReturnRequestListView.as_view()
            create_resp = view_create(post_req, pk=77)
            self.assertEqual(create_resp.status_code, 201)
            self.assertEqual(create_resp.data['status'], 'PENDING')

        # 2. Review return request (Items received -> marks order RETURNED)
        patch_req = self.factory.patch(
            '/api/admin-portal/orders/returns/5/',
            {'status': 'ITEMS_RECEIVED', 'admin_notes': 'Package received in warehouse'},
            format='json',
        )
        patch_req.admin_user = self.admin_user

        with patch('apps.orders.models.ReturnRequest.objects.select_related') as mock_ret_select, \
             patch('apps.orders.models.OrderStatusHistory.objects.create') as mock_history:
            mock_ret_select.return_value.get.return_value = fake_return
            view_review = AdminPortalReturnRequestReviewView.as_view()
            review_resp = view_review(patch_req, pk=5)

            self.assertEqual(review_resp.status_code, 200)
            self.assertEqual(fake_return.status, 'ITEMS_RECEIVED')
            self.assertEqual(fake_order.status, 'RETURNED')
            fake_return.save.assert_called_once()
            fake_order.save.assert_called_once()
            mock_history.assert_called_once()

        # 3. Complete return request (Completed -> marks order REFUNDED and payment REFUNDED)
        fake_return.save.reset_mock()
        fake_order.save.reset_mock()
        mock_history.reset_mock()

        patch_complete = self.factory.patch(
            '/api/admin-portal/orders/returns/5/',
            {'status': 'COMPLETED', 'admin_notes': 'Refund credited to customer via bKash'},
            format='json',
        )
        patch_complete.admin_user = self.admin_user

        with patch('apps.orders.models.ReturnRequest.objects.select_related') as mock_ret_select, \
             patch('apps.orders.models.OrderStatusHistory.objects.create') as mock_history:
            mock_ret_select.return_value.get.return_value = fake_return
            view_review = AdminPortalReturnRequestReviewView.as_view()
            review_resp = view_review(patch_complete, pk=5)

            self.assertEqual(review_resp.status_code, 200)
            self.assertEqual(fake_return.status, 'COMPLETED')
            self.assertEqual(fake_order.status, 'REFUNDED')
            self.assertEqual(fake_order.payment_status, 'REFUNDED')
            fake_return.save.assert_called_once()
            fake_order.save.assert_called_once()

    def test_order_export_csv_view(self):
        now = timezone.now()
        fake_user = Mock(id=1, full_name='Chhabi Biswas', email='chhabi@example.com')
        fake_order = Mock(
            id=100,
            pk=100,
            created_at=now,
            user=fake_user,
            full_name='Chhabi Biswas',
            phone='01788888888',
            city='Kolkata',
            pincode='700019',
            status='PROCESSING',
            payment_status='PAID',
            payment_method='COD',
            discount_amount=Decimal('0.00'),
            shipping_charge=Decimal('60.00'),
            tax_amount=Decimal('0.00'),
            total_amount=Decimal('560.00'),
            courier_name='',
            tracking_number='',
            tracking_url='',
            delivery_notes='Call before arrival',
            internal_notes='Special gift packing',
            items=Mock(),
        )
        fake_order.get_status_display = Mock(return_value='Processing & Printing')
        fake_order.get_payment_status_display = Mock(return_value='Paid')
        fake_order.items.all.return_value = []

        req = self.factory.get('/api/admin-portal/orders/export.csv')
        req.admin_user = self.admin_user

        with patch('apps.orders.models.Order.objects.select_related') as mock_select:
            mock_qs = Mock()
            mock_select.return_value.prefetch_related.return_value.order_by.return_value = mock_qs
            mock_qs.filter.return_value = [fake_order]
            mock_qs.__iter__ = Mock(return_value=iter([fake_order]))

            view = AdminPortalOrderCsvExportView.as_view()
            resp = view(req)

            self.assertEqual(resp.status_code, 200)
            self.assertEqual(resp['Content-Type'], 'text/csv; charset=utf-8')
            content = resp.content.decode('utf-8')
            self.assertIn('Order ID,Order Date,Customer Name', content)
            self.assertIn('Chhabi Biswas', content)
            self.assertIn('560.00', content)
            self.assertIn('Special gift packing', content)

    def test_update_view_sends_customer_notification_when_requested(self):
        from apps.orders.admin_views import AdminPortalOrderUpdateView

        now = timezone.now()
        fake_order = Mock(
            id=22,
            pk=22,
            updated_at=now,
            created_at=now,
            user=Mock(id=1, full_name='Test User', email='test@example.com'),
            full_name='Test User',
            phone='9876543210',
            address='Park Street',
            city='Kolkata',
            pincode='700016',
            billing_address='',
            total_amount=Decimal('500.00'),
            discount_amount=Decimal('0.00'),
            shipping_charge=Decimal('0.00'),
            tax_amount=Decimal('0.00'),
            coupon_code='',
            status='SHIPPED',
            payment_status='PAID',
            payment_method='COD',
            courier_name='Blue Dart',
            tracking_number='BD12345',
            tracking_url='',
            dispatch_date=None,
            delivery_notes='',
            internal_notes='',
            cancellation_reason='',
            cancelled_at=None,
            inventory_deducted=True,
            inventory_restored=False,
            is_deleted=False,
            deleted_at=None,
            deletion_requested_at=None,
            deletion_scheduled_for=None,
            deletion_requested_by='',
            items=Mock(),
            status_history=Mock(),
            return_requests=Mock(),
        )
        fake_order.get_status_display = Mock(return_value='Shipped')
        fake_order.get_payment_status_display = Mock(return_value='Paid')
        fake_order.items = []
        fake_order.status_history = []
        fake_order.return_requests = []

        req = self.factory.patch(
            '/api/admin-portal/orders/22/update/',
            data={
                'expected_updated_at': now.isoformat(),
                'status': 'SHIPPED',
                'courier_name': 'Blue Dart',
                'tracking_number': 'BD12345',
                'notify_customer': True,
            },
            format='json',
        )
        req.admin_user = self.admin_user

        with patch('apps.orders.admin_views.update_order_fulfillment', return_value={
            'order': fake_order,
            'previous_status': 'PACKED',
            'status_changed': True,
            'changed_fields': ['status', 'courier_name', 'tracking_number'],
            'cancelled': False,
            'undo_action_id': None,
        }), patch('apps.orders.admin_views._log_order_action', return_value=True), \
                patch('apps.orders.admin_views.AdminOrderDetailSerializer', return_value=Mock(data={'id': 22, 'status': 'SHIPPED'})), \
                patch('apps.orders.services.notifications.send_shipping_notification', return_value={
                    'success': True, 'recipient': 'test@example.com'
                }) as mock_notify:
            resp = AdminPortalOrderUpdateView.as_view()(req, pk=22)

        self.assertEqual(resp.status_code, 200)
        mock_notify.assert_called_once()
        self.assertEqual(resp.data['notification']['recipient'], 'test@example.com')

    def test_return_review_records_actual_previous_order_status(self):
        from apps.orders.admin_views import AdminPortalReturnRequestReviewView

        now = timezone.now()
        fake_order = Mock(id=30, pk=30, status='DELIVERED', payment_status='PAID', save=Mock())
        fake_ret = Mock(
            id=5,
            pk=5,
            order=fake_order,
            customer=Mock(full_name='Customer', email='c@example.com'),
            status='APPROVED',
            reason='Damaged',
            admin_notes='',
            refund_amount=Decimal('250.00'),
            requested_at=now,
            updated_at=now,
            reviewed_by='orders-director',
            reviewed_at=now,
            save=Mock(),
        )
        fake_ret.get_status_display = Mock(return_value='Items Received')

        req = self.factory.patch(
            '/api/admin-portal/orders/returns/5/',
            data={'status': 'ITEMS_RECEIVED'},
            format='json',
        )
        req.admin_user = self.admin_user

        with patch('apps.orders.models.ReturnRequest.objects.select_related') as mock_sel, \
                patch('apps.orders.models.OrderStatusHistory.objects.create') as mock_hist:
            mock_sel.return_value.get.return_value = fake_ret
            resp = AdminPortalReturnRequestReviewView.as_view()(req, pk=5)

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(mock_hist.call_args.kwargs['previous_status'], 'DELIVERED')
        self.assertEqual(mock_hist.call_args.kwargs['new_status'], 'RETURNED')
