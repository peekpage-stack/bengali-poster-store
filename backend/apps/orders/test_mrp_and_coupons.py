"""
Comprehensive MRP, Selling Price, Product Discount & Coupon System Tests
------------------------------------------------------------------------
Covers:
- True MRP vs selling price breakdown (never invents MRP)
- Mixed poster + merchandise checkout billing summary
- Percentage, fixed, and free-shipping coupons on eligible SELLING-PRICE subtotal (never MRP/shipping)
- Inactive, expired, not-started, invalid coupons
- min_order_amount, max_discount_amount, min_quantity, first_order_only
- Poster-only, merchandise-only, M2M poster category, and merchandise category/product restrictions
- usage_limit, per_customer_limit, and atomic lock/increment on order creation
- Historical order snapshot immutability after admin price/MRP changes
"""

from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone

from apps.merchandise.models import MerchandiseCategory, MerchandiseProduct
from apps.orders.models import Order, OrderItem
from apps.orders.services.pricing import CheckoutPricingError, calculate_checkout, quote_response
from apps.products.models import Category, Poster, PosterSizePricing
from apps.promotions.models import Coupon, CouponUsage

User = get_user_model()


class MrpAndCouponIntegrationTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            email='cpn_user@example.com', phone='9876511111', password='Password123!'
        )
        self.pcat_cinema = Category.objects.create(name_en='Cinema', slug='cinema', is_active=True)
        self.pcat_lit = Category.objects.create(name_en='Literature', slug='literature', is_active=True)

        self.poster_a = Poster.objects.create(
            title='Poster A', category='Cinema', base_price=Decimal('299.00'), mrp=Decimal('499.00'),
            stock=50, is_active=True, pricing_mode='SPECIAL',
        )
        self.poster_a.categories.add(self.pcat_cinema)
        PosterSizePricing.objects.create(poster=self.poster_a, size='A4', base_price=Decimal('299.00'), is_enabled=True)

        self.poster_equal = Poster.objects.create(
            title='Poster Equal MRP', category='Literature', base_price=Decimal('199.00'), mrp=Decimal('199.00'),
            stock=50, is_active=True, pricing_mode='SPECIAL',
        )
        self.poster_equal.categories.add(self.pcat_lit)
        PosterSizePricing.objects.create(poster=self.poster_equal, size='A4', base_price=Decimal('199.00'), is_enabled=True)

        self.mcat = MerchandiseCategory.objects.create(name='T-Shirts', slug='t-shirts', is_active=True)
        self.merch_b = MerchandiseProduct.objects.create(
            title='Merchandise B', slug='merch-b', sku='MB-001', category=self.mcat,
            selling_price=Decimal('599.00'), original_price=Decimal('799.00'),
            stock_quantity=30, is_active=True,
        )
        self.merch_b.categories.add(self.mcat)

        self.now = timezone.now()

    def _make_coupon(self, code, **kwargs):
        defaults = {
            'code': code,
            'description': f'Test coupon {code}',
            'discount_type': 'PERCENTAGE',
            'discount_value': Decimal('10.00'),
            'min_order_amount': Decimal('0.00'),
            'min_quantity': 0,
            'max_discount_amount': None,
            'first_order_only': False,
            'product_type_scope': 'ALL',
            'start_date': self.now - timedelta(days=1),
            'expiry_date': self.now + timedelta(days=30),
            'usage_limit': None,
            'per_customer_limit': 5,
            'is_active': True,
        }
        defaults.update(kwargs)
        return Coupon.objects.create(**defaults)

    def test_mrp_selling_price_and_coupon_on_selling_subtotal_only(self):
        # Poster A: MRP 499, Sell 299 (Product disc 200)
        # Merch B:  MRP 799, Sell 599 (Product disc 200)
        # Total MRP = 1298, Selling Subtotal = 898, Product Discount = 400
        # 10% coupon applied on SELLING SUBTOTAL 898 (NOT 1298!) = 89.80
        from apps.site_content.models import StoreSettings
        cfg = StoreSettings.get_solo()
        cfg.free_shipping_threshold = Decimal('0.00')
        cfg.default_shipping_charge = Decimal('69.00')
        cfg.save(update_fields=['free_shipping_threshold', 'default_shipping_charge'])

        self._make_coupon('PEEK10DB', discount_type='PERCENTAGE', discount_value=Decimal('10.00'))

        q = calculate_checkout(
            [
                {'product_type': 'POSTER', 'poster_id': self.poster_a.id, 'size': 'A4', 'quantity': 1},
                {'product_type': 'MERCHANDISE', 'merchandise_product_id': self.merch_b.id, 'quantity': 1},
            ],
            coupon_code='PEEK10DB',
            user=self.user,
        )
        self.assertEqual(q['total_mrp'], Decimal('1298.00'))
        self.assertEqual(q['subtotal'], Decimal('898.00'))
        self.assertEqual(q['product_discount'], Decimal('400.00'))
        self.assertEqual(q['discount'], Decimal('89.80'))
        self.assertEqual(q['total_savings'], Decimal('489.80'))
        self.assertEqual(q['shipping_charge'], Decimal('69.00'))
        self.assertEqual(q['total_amount'], Decimal('898.00') - Decimal('89.80') + Decimal('69.00'))

        res = quote_response(q)
        self.assertEqual(res['total_mrp'], '1298.00')
        self.assertEqual(res['product_discount'], '400.00')
        self.assertEqual(res['total_savings'], '489.80')

    def test_equal_mrp_does_not_fabricate_discount(self):
        q = calculate_checkout(
            [{'product_type': 'POSTER', 'poster_id': self.poster_equal.id, 'size': 'A4', 'quantity': 1}],
            user=self.user,
        )
        self.assertEqual(q['total_mrp'], Decimal('199.00'))
        self.assertEqual(q['subtotal'], Decimal('199.00'))
        self.assertEqual(q['product_discount'], Decimal('0.00'))
        self.assertEqual(q['total_savings'], Decimal('0.00'))

    def test_fixed_max_discount_and_free_shipping_coupons(self):
        self._make_coupon('FLAT100', discount_type='FIXED', discount_value=Decimal('100.00'))
        q_fix = calculate_checkout(
            [{'product_type': 'POSTER', 'poster_id': self.poster_a.id, 'size': 'A4', 'quantity': 1}],
            coupon_code='FLAT100', user=self.user,
        )
        self.assertEqual(q_fix['discount'], Decimal('100.00'))

        self._make_coupon('CAP50', discount_type='PERCENTAGE', discount_value=Decimal('50.00'), max_discount_amount=Decimal('50.00'))
        q_cap = calculate_checkout(
            [{'product_type': 'MERCHANDISE', 'merchandise_product_id': self.merch_b.id, 'quantity': 1}],
            coupon_code='CAP50', user=self.user,
        )
        self.assertEqual(q_cap['discount'], Decimal('50.00'))

        self._make_coupon('FREESHIP', discount_type='FREE_SHIPPING', discount_value=Decimal('0.00'))
        q_fs = calculate_checkout(
            [{'product_type': 'POSTER', 'poster_id': self.poster_a.id, 'size': 'A4', 'quantity': 1}],
            coupon_code='FREESHIP', user=self.user,
        )
        self.assertEqual(q_fs['shipping_charge'], Decimal('0.00'))
        self.assertTrue(q_fs['is_free_shipping'])

    def test_invalid_inactive_expired_min_amount_min_qty_first_order(self):
        self._make_coupon('INACT', is_active=False)
        self._make_coupon('EXPIRED', start_date=self.now - timedelta(days=10), expiry_date=self.now - timedelta(days=1))
        self._make_coupon('FUTURE', start_date=self.now + timedelta(days=2), expiry_date=self.now + timedelta(days=10))
        self._make_coupon('MIN1000', min_order_amount=Decimal('1000.00'))
        self._make_coupon('MINQTY3', min_quantity=3)
        self._make_coupon('FIRSTONLY', first_order_only=True)

        items = [{'product_type': 'POSTER', 'poster_id': self.poster_a.id, 'size': 'A4', 'quantity': 1}]
        for bad_code, exp_err in (
            ('DOESNOTEXIST', 'unsupported_coupon'),
            ('INACT', 'coupon_inactive'),
            ('EXPIRED', 'coupon_expired'),
            ('FUTURE', 'coupon_not_started'),
            ('MIN1000', 'coupon_min_amount'),
            ('MINQTY3', 'coupon_min_quantity'),
        ):
            with self.subTest(code=bad_code):
                with self.assertRaises(CheckoutPricingError) as ctx:
                    calculate_checkout(items, coupon_code=bad_code, user=self.user)
                self.assertEqual(ctx.exception.code, exp_err)

        # First-order passes when user has 0 orders, fails after 1 order
        q_first = calculate_checkout(items, coupon_code='FIRSTONLY', user=self.user)
        self.assertEqual(q_first['discount'], Decimal('29.90'))
        Order.objects.create(
            user=self.user, full_name='A', phone='9876511111', address='X', city='Kol',
            pincode='700001', total_amount=Decimal('299.00'), status='CONFIRMED',
        )
        with self.assertRaises(CheckoutPricingError) as ctx:
            calculate_checkout(items, coupon_code='FIRSTONLY', user=self.user)
        self.assertEqual(ctx.exception.code, 'coupon_first_order_only')

    def test_scope_merchandise_and_m2m_category_restrictions(self):
        # Merchandise-only coupon on mixed cart applies ONLY to merchandise (₹599 * 10% = ₹59.90)
        self._make_coupon('MERCH10', product_type_scope='MERCHANDISE', discount_value=Decimal('10.00'))
        q_m = calculate_checkout(
            [
                {'product_type': 'POSTER', 'poster_id': self.poster_a.id, 'size': 'A4', 'quantity': 1},
                {'product_type': 'MERCHANDISE', 'merchandise_product_id': self.merch_b.id, 'quantity': 1},
            ],
            coupon_code='MERCH10', user=self.user,
        )
        self.assertEqual(q_m['eligible_subtotal'], Decimal('599.00'))
        self.assertEqual(q_m['discount'], Decimal('59.90'))

        # M2M Poster category restriction (Cinema only) ignores Literature poster & Merchandise
        c_cin = self._make_coupon('CINEMA20', discount_value=Decimal('20.00'))
        c_cin.applicable_categories.add(self.pcat_cinema)
        q_c = calculate_checkout(
            [
                {'product_type': 'POSTER', 'poster_id': self.poster_a.id, 'size': 'A4', 'quantity': 1},
                {'product_type': 'POSTER', 'poster_id': self.poster_equal.id, 'size': 'A4', 'quantity': 1},
                {'product_type': 'MERCHANDISE', 'merchandise_product_id': self.merch_b.id, 'quantity': 1},
            ],
            coupon_code='CINEMA20', user=self.user,
        )
        self.assertEqual(q_c['eligible_subtotal'], Decimal('299.00'))
        self.assertEqual(q_c['discount'], Decimal('59.80'))

        # Merchandise category coupon rejects poster-only cart
        c_mcat = self._make_coupon('TEES15', discount_value=Decimal('15.00'))
        c_mcat.applicable_merchandise_categories.add(self.mcat)
        with self.assertRaises(CheckoutPricingError) as ctx:
            calculate_checkout(
                [{'product_type': 'POSTER', 'poster_id': self.poster_a.id, 'size': 'A4', 'quantity': 1}],
                coupon_code='TEES15', user=self.user,
            )
        self.assertEqual(ctx.exception.code, 'coupon_items_not_eligible')

    def test_usage_limit_and_per_customer_limit(self):
        c = self._make_coupon('ONEUSE', usage_limit=1, per_customer_limit=1)
        o = Order.objects.create(
            user=self.user, full_name='A', phone='9876511111', address='X', city='Kol',
            pincode='700001', total_amount=Decimal('299.00'), status='CONFIRMED',
        )
        CouponUsage.objects.create(coupon=c, order=o)
        c.usage_count = 1
        c.save(update_fields=['usage_count'])

        with self.assertRaises(CheckoutPricingError) as ctx:
            calculate_checkout(
                [{'product_type': 'POSTER', 'poster_id': self.poster_a.id, 'size': 'A4', 'quantity': 1}],
                coupon_code='ONEUSE', user=self.user,
            )
        self.assertEqual(ctx.exception.code, 'coupon_limit_reached')

        # Raise global limit, per-customer limit still blocks same customer
        c.usage_limit = 5
        c.save(update_fields=['usage_limit'])
        with self.assertRaises(CheckoutPricingError) as ctx:
            calculate_checkout(
                [{'product_type': 'POSTER', 'poster_id': self.poster_a.id, 'size': 'A4', 'quantity': 1}],
                coupon_code='ONEUSE', user=self.user,
            )
        self.assertEqual(ctx.exception.code, 'coupon_customer_limit_reached')

    def test_historical_order_mrp_snapshot_survives_admin_price_change(self):
        q = calculate_checkout(
            [{'product_type': 'POSTER', 'poster_id': self.poster_a.id, 'size': 'A4', 'quantity': 2}],
            user=self.user,
        )
        order = Order.objects.create(
            user=self.user, full_name='A', phone='9876511111', address='X', city='Kol', pincode='700001',
            total_amount=q['total_amount'], total_mrp=q['total_mrp'],
            product_discount_amount=q['product_discount'], total_savings=q['total_savings'],
        )
        it = q['items'][0]
        oi = OrderItem.objects.create(
            order=order, product_type='POSTER', poster=self.poster_a, poster_title=it['poster_title'],
            size='A4', quantity=2, price=it['unit_price'], mrp_unit_price=it['mrp_unit_price'],
            mrp_subtotal=it['mrp_subtotal'], total_price=it['subtotal'],
        )

        # Admin later hikes MRP & price
        self.poster_a.mrp = Decimal('999.00')
        self.poster_a.base_price = Decimal('799.00')
        self.poster_a.save()

        order.refresh_from_db()
        oi.refresh_from_db()
        self.assertEqual(order.total_mrp, Decimal('998.00'))
        self.assertEqual(order.product_discount_amount, Decimal('400.00'))
        self.assertEqual(oi.mrp_unit_price, Decimal('499.00'))
        self.assertEqual(oi.mrp_subtotal, Decimal('998.00'))
