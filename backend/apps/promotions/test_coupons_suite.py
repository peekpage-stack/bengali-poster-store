"""
Coupons & Discounts Test Suite
------------------------------
Tests coupon creation, editing, deletion with 5-second undo tracking,
activation/deactivation, percentage/fixed/free shipping discounts,
usage limits, per-customer limits, product/category restrictions,
usage history, and backend checkout discount validation.
"""

from decimal import Decimal
from unittest.mock import Mock, patch
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIRequestFactory

from apps.promotions.models import Coupon, CouponUsage
from apps.undo.models import UndoAction
from apps.promotions.serializers import (
    CouponSerializer,
    CouponCreateUpdateSerializer,
    CouponUsageSerializer,
)
from apps.promotions.views import (
    CouponListView,
    CouponDetailView,
    CouponToggleActiveView,
    CouponUsageListView,
)
from apps.orders.services.pricing import (
    calculate_checkout,
    CheckoutPricingError,
)


class CouponValidationAndPricingTests(TestCase):
    def setUp(self):
        self.factory = APIRequestFactory()
        self.admin_user = {'username': 'superadmin', 'role': 'admin'}
        self.perm_patcher = patch(
            'apps.admin_auth.permissions.IsMongoDBAdminAuthenticated.has_permission',
            return_value=True,
        )
        self.perm_patcher.start()
        self.addCleanup(self.perm_patcher.stop)

        # Mock serializer uniqueness checks.
        self.qs_exists_patcher = patch('rest_framework.validators.qs_exists', return_value=False)
        self.qs_exists_patcher.start()
        self.addCleanup(self.qs_exists_patcher.stop)

    # -------------------------------------------------------------
    # Serializer Validation Tests
    # -------------------------------------------------------------
    def test_coupon_serializer_validates_dates(self):
        now = timezone.now()
        data = {
            'code': 'INVALIDDATES',
            'discount_type': 'PERCENTAGE',
            'discount_value': '15.00',
            'start_date': now.isoformat(),
            'expiry_date': (now - timezone.timedelta(days=1)).isoformat(),
        }
        serializer = CouponCreateUpdateSerializer(data=data)
        self.assertFalse(serializer.is_valid())
        self.assertIn('expiry_date', serializer.errors)

    def test_coupon_serializer_validates_percentage_range(self):
        now = timezone.now()
        data = {
            'code': 'HIGHPERCENT',
            'discount_type': 'PERCENTAGE',
            'discount_value': '150.00',
            'start_date': now.isoformat(),
            'expiry_date': (now + timezone.timedelta(days=7)).isoformat(),
        }
        serializer = CouponCreateUpdateSerializer(data=data)
        self.assertFalse(serializer.is_valid())
        self.assertIn('discount_value', serializer.errors)

    def test_coupon_serializer_valid_create(self):
        now = timezone.now()
        data = {
            'code': 'bengal25',
            'discount_type': 'PERCENTAGE',
            'discount_value': '25.00',
            'min_order_amount': '500.00',
            'max_discount_amount': '200.00',
            'start_date': now.isoformat(),
            'expiry_date': (now + timezone.timedelta(days=14)).isoformat(),
            'usage_limit': 100,
            'per_customer_limit': 2,
            'is_active': True,
        }
        with patch.object(Coupon.objects, 'filter') as mock_filter:
            mock_filter.return_value.exists.return_value = False
            serializer = CouponCreateUpdateSerializer(data=data)
            self.assertTrue(serializer.is_valid(), serializer.errors)
            self.assertEqual(serializer.validated_data['code'], 'BENGAL25')

    # -------------------------------------------------------------
    # Admin API Views Tests
    # -------------------------------------------------------------
    def test_coupon_toggle_active_view(self):
        coupon = Coupon.objects.create(
            code='SUMMER10',
            is_active=True,
            discount_type='PERCENTAGE',
            discount_value=Decimal('10.00'),
            min_order_amount=Decimal('0.00'),
            max_discount_amount=None,
            start_date=timezone.now(),
            expiry_date=timezone.now() + timezone.timedelta(days=5),
            usage_limit=50,
            per_customer_limit=1,
        )
        with patch('apps.admin_auth.mongo.get_admin_logs_collection'):
            request = self.factory.post(f'/api/admin-portal/coupons/{coupon.id}/toggle-active/')
            request.admin_user = self.admin_user
            view = CouponToggleActiveView.as_view()
            response = view(request, pk=str(coupon.id))
            self.assertEqual(response.status_code, 200)
            self.assertFalse(Coupon.objects.get(pk=coupon.id).is_active)
            self.assertTrue(response.data['undo_action_id'])
            self.assertTrue(UndoAction.objects.filter(action_id=response.data['undo_action_id']).exists())

    def test_coupon_delete_creates_undo_action(self):
        fake_coupon = Mock(
            id=15,
            code='DISCARDED',
            discount_type='FIXED',
            discount_value=Decimal('50.00'),
            min_order_amount=Decimal('300.00'),
            max_discount_amount=None,
            start_date=timezone.now(),
            expiry_date=timezone.now() + timezone.timedelta(days=10),
            usage_limit=10,
            per_customer_limit=1,
            is_active=True,
            applicable_products=Mock(values_list=Mock(return_value=[1, 2])),
            applicable_categories=Mock(values_list=Mock(return_value=[])),
            usages=Mock(values=Mock(return_value=[])),
        )
        fake_coupon.delete = Mock()

        with patch.object(CouponDetailView, 'get_object', return_value=fake_coupon):
            with patch('apps.undo.models.UndoAction.objects.create') as mock_undo:
                with patch('apps.admin_auth.mongo.get_admin_logs_collection'):
                    request = self.factory.delete('/api/admin-portal/coupons/15/')
                    request.admin_user = self.admin_user
                    view = CouponDetailView.as_view()
                    response = view(request, pk='15')
                    self.assertEqual(response.status_code, 200)
                    self.assertIn('undo_action_id', response.data)
                    mock_undo.assert_called_once()
                    self.assertEqual(mock_undo.call_args[1]['action_type'], 'COUPON_DELETE')
                    fake_coupon.delete.assert_called_once()

    def test_coupon_usage_history_view(self):
        fake_coupon = Mock(
            id=5,
            code='PUJA20',
            usage_count=2,
        )
        fake_usage = Mock(
            id=101,
            order=Mock(
                id=301,
                full_name='Subhash Bose',
                phone='9876543210',
                user=Mock(email='subhash@example.com'),
                total_amount=Decimal('950.00'),
                discount_amount=Decimal('100.00'),
                status='DELIVERED',
            ),
            used_at=timezone.now(),
        )

        with patch.object(Coupon.objects, 'filter') as mock_c_filter:
            mock_c_filter.return_value.first.return_value = fake_coupon
            with patch.object(CouponUsage.objects, 'filter') as mock_u_filter:
                mock_u_qs = mock_u_filter.return_value.select_related.return_value.order_by.return_value
                mock_u_qs.count.return_value = 1
                mock_u_qs.__iter__ = Mock(return_value=iter([fake_usage]))
                mock_u_qs.__len__ = Mock(return_value=1)
                mock_u_qs.__getitem__ = Mock(return_value=[fake_usage])

                request = self.factory.get('/api/admin-portal/coupons/5/usages/')
                request.admin_user = self.admin_user
                view = CouponUsageListView.as_view()
                response = view(request, pk='5')
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.data['total_usages'], 1)

    # -------------------------------------------------------------
    # Server-Side Checkout Discount Calculation & Validation Tests
    # -------------------------------------------------------------
    def test_calculate_checkout_percentage_discount_with_cap(self):
        now = timezone.now()
        fake_coupon = Mock(
            code='SUMMER50',
            discount_type='PERCENTAGE',
            discount_value=Decimal('50.00'),
            min_order_amount=Decimal('200.00'),
            max_discount_amount=Decimal('150.00'),  # Cap at ₹150
            start_date=now - timezone.timedelta(days=1),
            expiry_date=now + timezone.timedelta(days=5),
            usage_limit=100,
            usage_count=5,
            per_customer_limit=2,
            is_active=True,
            applicable_products=Mock(values_list=Mock(return_value=[])),
            applicable_categories=Mock(values_list=Mock(return_value=[])),
        )
        fake_poster = Mock(
            id=1,
            title='Sonar Kella',
            base_price=Decimal('500.00'),
            stock=10,
            is_active=True,
            category_fk_id=1,
        )
        items = [{
            'poster_id': 1,
            'quantity': 1,
            'size': 'A4',
            'frame_type': 'None',
        }]

        with patch('apps.promotions.models.Coupon.objects.filter') as mock_filter:
            mock_filter.return_value.prefetch_related.return_value.first.return_value = fake_coupon
            quote = calculate_checkout(items, coupon_code='SUMMER50', posters={1: fake_poster})
            # Subtotal = 500, 50% = 250, but capped at 150. Shipping is free because 500 >= 299
            self.assertEqual(quote['subtotal'], Decimal('500.00'))
            self.assertEqual(quote['discount'], Decimal('150.00'))
            self.assertEqual(quote['shipping_charge'], Decimal('0.00'))
            self.assertEqual(quote['total_amount'], Decimal('350.00'))
            self.assertEqual(quote['coupon_obj'], fake_coupon)

    def test_calculate_checkout_fixed_discount(self):
        now = timezone.now()
        fake_coupon = Mock(
            code='FLAT80',
            discount_type='FIXED',
            discount_value=Decimal('80.00'),
            min_order_amount=Decimal('100.00'),
            max_discount_amount=None,
            start_date=now - timezone.timedelta(days=1),
            expiry_date=now + timezone.timedelta(days=5),
            usage_limit=50,
            usage_count=2,
            per_customer_limit=1,
            is_active=True,
            applicable_products=Mock(values_list=Mock(return_value=[])),
            applicable_categories=Mock(values_list=Mock(return_value=[])),
        )
        fake_poster = Mock(
            id=2,
            title='Apur Sansar',
            base_price=Decimal('200.00'),
            stock=5,
            is_active=True,
            category_fk_id=1,
        )
        items = [{
            'poster_id': 2,
            'quantity': 1,
            'size': 'A4',
            'frame_type': 'None',
        }]

        with patch('apps.promotions.models.Coupon.objects.filter') as mock_filter:
            mock_filter.return_value.prefetch_related.return_value.first.return_value = fake_coupon
            quote = calculate_checkout(items, coupon_code='FLAT80', posters={2: fake_poster})
            # Subtotal 200, discount 80, shipping 49 (under 299) -> 200 - 80 + 49 = 169
            self.assertEqual(quote['subtotal'], Decimal('200.00'))
            self.assertEqual(quote['discount'], Decimal('80.00'))
            self.assertEqual(quote['shipping_charge'], Decimal('49.00'))
            self.assertEqual(quote['total_amount'], Decimal('169.00'))

    def test_calculate_checkout_free_shipping_coupon(self):
        now = timezone.now()
        fake_coupon = Mock(
            code='FREEDELIVERY',
            discount_type='FREE_SHIPPING',
            discount_value=Decimal('0.00'),
            min_order_amount=Decimal('0.00'),
            max_discount_amount=None,
            start_date=now - timezone.timedelta(days=1),
            expiry_date=now + timezone.timedelta(days=5),
            usage_limit=None,
            usage_count=0,
            per_customer_limit=5,
            is_active=True,
            applicable_products=Mock(values_list=Mock(return_value=[])),
            applicable_categories=Mock(values_list=Mock(return_value=[])),
        )
        fake_poster = Mock(
            id=3,
            title='Devi',
            base_price=Decimal('150.00'),
            stock=10,
            is_active=True,
            category_fk_id=1,
        )
        items = [{
            'poster_id': 3,
            'quantity': 1,
            'size': 'A4',
            'frame_type': 'None',
        }]

        with patch('apps.promotions.models.Coupon.objects.filter') as mock_filter:
            mock_filter.return_value.prefetch_related.return_value.first.return_value = fake_coupon
            quote = calculate_checkout(items, coupon_code='FREEDELIVERY', posters={3: fake_poster})
            # Subtotal 150 (< 299 normally requires 49 shipping), but free shipping coupon waives it!
            self.assertEqual(quote['shipping_charge'], Decimal('0.00'))
            self.assertEqual(quote['total_amount'], Decimal('150.00'))

    def test_calculate_checkout_rejects_expired_coupon(self):
        now = timezone.now()
        fake_coupon = Mock(
            code='EXPIREDCODE',
            discount_type='PERCENTAGE',
            discount_value=Decimal('10.00'),
            min_order_amount=Decimal('0.00'),
            max_discount_amount=None,
            start_date=now - timezone.timedelta(days=10),
            expiry_date=now - timezone.timedelta(days=1),  # Expired yesterday
            usage_limit=None,
            usage_count=0,
            per_customer_limit=1,
            is_active=True,
            applicable_products=Mock(values_list=Mock(return_value=[])),
            applicable_categories=Mock(values_list=Mock(return_value=[])),
        )
        fake_poster = Mock(
            id=1,
            title='Sonar Kella',
            base_price=Decimal('400.00'),
            stock=10,
            is_active=True,
        )
        items = [{'poster_id': 1, 'quantity': 1, 'size': 'A4', 'frame_type': 'None'}]

        with patch('apps.promotions.models.Coupon.objects.filter') as mock_filter:
            mock_filter.return_value.prefetch_related.return_value.first.return_value = fake_coupon
            with self.assertRaises(CheckoutPricingError) as ctx:
                calculate_checkout(items, coupon_code='EXPIREDCODE', posters={1: fake_poster})
            self.assertEqual(ctx.exception.code, 'coupon_expired')

    def test_calculate_checkout_rejects_below_minimum_order(self):
        now = timezone.now()
        fake_coupon = Mock(
            code='BIGSPENDER',
            discount_type='PERCENTAGE',
            discount_value=Decimal('20.00'),
            min_order_amount=Decimal('1000.00'),  # Requires 1000
            max_discount_amount=None,
            start_date=now - timezone.timedelta(days=1),
            expiry_date=now + timezone.timedelta(days=5),
            usage_limit=None,
            usage_count=0,
            per_customer_limit=1,
            is_active=True,
            applicable_products=Mock(values_list=Mock(return_value=[])),
            applicable_categories=Mock(values_list=Mock(return_value=[])),
        )
        fake_poster = Mock(
            id=1,
            title='Sonar Kella',
            base_price=Decimal('350.00'),
            stock=10,
            is_active=True,
        )
        items = [{'poster_id': 1, 'quantity': 1, 'size': 'A4', 'frame_type': 'None'}]

        with patch('apps.promotions.models.Coupon.objects.filter') as mock_filter:
            mock_filter.return_value.prefetch_related.return_value.first.return_value = fake_coupon
            with self.assertRaises(CheckoutPricingError) as ctx:
                calculate_checkout(items, coupon_code='BIGSPENDER', posters={1: fake_poster})
            self.assertEqual(ctx.exception.code, 'coupon_min_amount')

    def test_calculate_checkout_rejects_per_customer_limit_reached(self):
        now = timezone.now()
        fake_coupon = Mock(
            code='ONCEONLY',
            discount_type='PERCENTAGE',
            discount_value=Decimal('15.00'),
            min_order_amount=Decimal('0.00'),
            max_discount_amount=None,
            start_date=now - timezone.timedelta(days=1),
            expiry_date=now + timezone.timedelta(days=5),
            usage_limit=100,
            usage_count=10,
            per_customer_limit=1,
            is_active=True,
            applicable_products=Mock(values_list=Mock(return_value=[])),
            applicable_categories=Mock(values_list=Mock(return_value=[])),
        )
        fake_poster = Mock(
            id=1,
            title='Sonar Kella',
            base_price=Decimal('400.00'),
            stock=10,
            is_active=True,
        )
        fake_user = Mock(is_authenticated=True)
        items = [{'poster_id': 1, 'quantity': 1, 'size': 'A4', 'frame_type': 'None'}]

        with patch('apps.promotions.models.Coupon.objects.filter') as mock_filter:
            mock_filter.return_value.prefetch_related.return_value.first.return_value = fake_coupon
            with patch('apps.promotions.models.CouponUsage.objects.filter') as mock_u_filter:
                mock_u_filter.return_value.count.return_value = 1  # Already used once
                with self.assertRaises(CheckoutPricingError) as ctx:
                    calculate_checkout(items, coupon_code='ONCEONLY', posters={1: fake_poster}, user=fake_user)
                self.assertEqual(ctx.exception.code, 'coupon_customer_limit_reached')

    def test_calculate_checkout_fallback_legacy_coupon(self):
        fake_poster = Mock(
            id=1,
            title='Sonar Kella',
            base_price=Decimal('500.00'),
            stock=10,
            is_active=True,
        )
        items = [{'poster_id': 1, 'quantity': 1, 'size': 'A4', 'frame_type': 'None'}]

        with patch('apps.promotions.models.Coupon.objects.filter') as mock_filter:
            mock_filter.return_value.prefetch_related.return_value.first.return_value = None
            quote = calculate_checkout(items, coupon_code='BENGAL10', posters={1: fake_poster})
            # 10% of 500 = 50
            self.assertEqual(quote['discount'], Decimal('50.00'))
            self.assertEqual(quote['total_amount'], Decimal('450.00'))
