"""
Comprehensive Automated Tests:
1. Dynamic Poster Pricing Engine (Global Pricing Profiles, Quantity Tiers, Framed/Unframed,
   Special Overrides, Profile Isolation, Pricing Versioning, Cost Price Privacy)
2. Merchandise Marketplace (Categories, Hierarchy, Products, Variants, Stock, Pricing, Privacy)
3. Mixed Cart Checkout, Stock Deduction, Cancellation Restoration, Invoices & Unified Homepage API
"""

from decimal import Decimal
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

from apps.products.models import (
    GlobalPricingProfile,
    GlobalPricingProfileTier,
    GlobalPricingSize,
    Poster,
    PosterSizePricing,
)
from apps.products.pricing_profiles_service import (
    create_pricing_profile,
    update_pricing_profile,
)
from apps.products.pricing_service import (
    calculate_cart_pricing,
    calculate_poster_price,
)
from apps.products.pricing_version import get_pricing_version
from apps.orders.models import Order, OrderItem
from apps.orders.services.pricing import CheckoutPricingError, calculate_checkout
from apps.orders.services.documents import get_invoice_data
from apps.orders.services.fulfillment import update_order_fulfillment
from apps.merchandise.models import (
    MerchandiseCategory,
    MerchandiseProduct,
    MerchandiseProductVariant,
)
from apps.merchandise.services import MerchandisePricingError, resolve_merchandise_price
from apps.recycle_bin.models import RecycleBinEntry
from apps.recycle_bin.services import restore_recycle_entry


def _tiny_png(name='test.png'):
    # 1x1 valid PNG bytes
    data = (
        b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01'
        b'\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\xcf\xc0'
        b'\x00\x00\x03\x01\x01\x00\x18\xdd\x8d\xb0\x00\x00\x00\x00IEND\xaeB`\x82'
    )
    return SimpleUploadedFile(name, data, content_type='image/png')


class DynamicPosterPricingEngineTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.default_profile = create_pricing_profile({
            'name': 'Default Global',
            'is_default': True,
            'is_active': True,
            'frame_pricing_mode': 'ADDITIONAL',
            'sizes': [
                {
                    'size_code': 'A4',
                    'name': 'A4',
                    'dimensions': '21 x 29.7 cm',
                    'base_price': '199.00',
                    'frame_price': '400.00',
                    'is_enabled': True,
                    'bulk_discount_enabled': True,
                    'tiers': [
                        {'min_quantity': 1, 'max_quantity': 1, 'price_per_poster': '199.00', 'is_active': True},
                        {'min_quantity': 2, 'max_quantity': 4, 'price_per_poster': '179.00', 'is_active': True},
                        {'min_quantity': 5, 'max_quantity': 9, 'price_per_poster': '139.00', 'is_active': True},
                        {'min_quantity': 10, 'max_quantity': None, 'price_per_poster': '119.00', 'is_active': True},
                    ],
                },
            ],
        })
        self.premium_profile = create_pricing_profile({
            'name': 'Premium Art Profile',
            'is_default': False,
            'is_active': True,
            'frame_pricing_mode': 'ADDITIONAL',
            'sizes': [
                {
                    'size_code': 'A4',
                    'name': 'A4',
                    'dimensions': '21 x 29.7 cm',
                    'base_price': '399.00',
                    'frame_price': '700.00',
                    'is_enabled': True,
                    'bulk_discount_enabled': True,
                    'tiers': [
                        {'min_quantity': 1, 'max_quantity': 2, 'price_per_poster': '399.00', 'is_active': True},
                        {'min_quantity': 3, 'max_quantity': None, 'price_per_poster': '329.00', 'is_active': True},
                    ],
                },
            ],
        })
        self.poster_std = Poster.objects.create(
            title='Standard Poster A',
            base_price=Decimal('199.00'),
            cost_price=Decimal('45.00'),
            stock=50,
            pricing_mode='STANDARD',
            pricing_profile=self.default_profile,
            image=_tiny_png('a.png'),
        )
        PosterSizePricing.objects.create(
            poster=self.poster_std, size='A4', base_price=Decimal('199.00'), is_enabled=True, bulk_discount_enabled=True
        )
        self.poster_prem = Poster.objects.create(
            title='Premium Poster B',
            base_price=Decimal('399.00'),
            cost_price=Decimal('90.00'),
            stock=50,
            pricing_mode='STANDARD',
            pricing_profile=self.premium_profile,
            image=_tiny_png('b.png'),
        )
        PosterSizePricing.objects.create(
            poster=self.poster_prem, size='A4', base_price=Decimal('399.00'), is_enabled=True, bulk_discount_enabled=True
        )
        self.poster_special = Poster.objects.create(
            title='Special Fixed Poster',
            base_price=Decimal('599.00'),
            stock=20,
            pricing_mode='SPECIAL',
            image=_tiny_png('s.png'),
        )
        PosterSizePricing.objects.create(
            poster=self.poster_special, size='A4', base_price=Decimal('599.00'), is_enabled=True, bulk_discount_enabled=False
        )

    def test_quantity_tiers_update_dynamically_for_unframed(self):
        q1 = calculate_poster_price(self.poster_std, 'A4', 1)
        self.assertEqual(q1['unit_price'], Decimal('199.00'))
        self.assertEqual(q1['total_price'], Decimal('199.00'))
        self.assertEqual(q1['savings'], Decimal('0.00'))

        q2 = calculate_poster_price(self.poster_std, 'A4', 2)
        self.assertEqual(q2['unit_price'], Decimal('179.00'))
        self.assertEqual(q2['total_price'], Decimal('358.00'))
        self.assertEqual(q2['savings'], Decimal('40.00'))

        q5 = calculate_poster_price(self.poster_std, 'A4', 5)
        self.assertEqual(q5['unit_price'], Decimal('139.00'))
        self.assertEqual(q5['total_price'], Decimal('695.00'))
        self.assertEqual(q5['savings'], Decimal('300.00'))

        q10 = calculate_poster_price(self.poster_std, 'A4', 10)
        self.assertEqual(q10['unit_price'], Decimal('119.00'))
        self.assertEqual(q10['total_price'], Decimal('1190.00'))

    def test_framed_poster_applies_quantity_tier_plus_frame_charge(self):
        q5_framed = calculate_poster_price(self.poster_std, 'A4', 5, is_framed=True, frame_type='Standard Frame')
        self.assertEqual(q5_framed['poster_unit_price'], Decimal('139.00'))
        self.assertEqual(q5_framed['frame_price'], Decimal('400.00'))
        self.assertEqual(q5_framed['unit_price'], Decimal('539.00'))
        self.assertEqual(q5_framed['total_price'], Decimal('2695.00'))
        self.assertEqual(q5_framed['savings'], Decimal('300.00'))

    def test_profile_isolation_and_non_default_profile_sync(self):
        # Premium poster uses its OWN assigned profile, NOT default profile!
        q1 = calculate_poster_price(self.poster_prem, 'A4', 1)
        self.assertEqual(q1['unit_price'], Decimal('399.00'))
        q3 = calculate_poster_price(self.poster_prem, 'A4', 3)
        self.assertEqual(q3['unit_price'], Decimal('329.00'))

        # Mixed cart with 1 Standard + 1 Premium MUST NOT pool them together
        cart = calculate_cart_pricing([
            {'poster_id': self.poster_std.id, 'size': 'A4', 'quantity': 1},
            {'poster_id': self.poster_prem.id, 'size': 'A4', 'quantity': 1},
        ])
        by_id = {it['poster_id']: it for it in cart['items']}
        self.assertEqual(by_id[self.poster_std.id]['unit_price'], Decimal('199.00'))
        self.assertEqual(by_id[self.poster_prem.id]['unit_price'], Decimal('399.00'))

        # Updating non-default profile bumps pricing_version & reflects immediately
        old_ver = get_pricing_version()
        update_pricing_profile(self.premium_profile, {
            'sizes': [{
                'size_code': 'A4',
                'name': 'A4',
                'base_price': '450.00',
                'frame_price': '750.00',
                'is_enabled': True,
                'bulk_discount_enabled': True,
                'tiers': [{'min_quantity': 1, 'max_quantity': None, 'price_per_poster': '450.00', 'is_active': True}],
            }],
        })
        new_ver = get_pricing_version()
        self.assertNotEqual(old_ver, new_ver)
        q_after = calculate_poster_price(self.poster_prem, 'A4', 1)
        self.assertEqual(q_after['unit_price'], Decimal('450.00'))

    def test_special_override_ignores_global_tiers(self):
        q5 = calculate_poster_price(self.poster_special, 'A4', 5)
        self.assertEqual(q5['unit_price'], Decimal('599.00'))
        self.assertEqual(q5['total_price'], Decimal('2995.00'))
        self.assertEqual(q5['savings'], Decimal('0.00'))

    def test_unified_pricing_endpoint_and_cost_price_hidden(self):
        resp = self.client.post('/api/pricing/calculate/', {
            'poster_id': self.poster_std.id,
            'size': 'A4',
            'quantity': 5,
            'is_framed': True,
        }, format='json')
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data['poster_unit_price'], '139.00')
        self.assertEqual(resp.data['frame_price'], '400.00')
        self.assertEqual(resp.data['total_price'], '2695.00')

        prod_resp = self.client.get(f'/api/products/{self.poster_std.id}/')
        self.assertEqual(prod_resp.status_code, 200)
        self.assertNotIn('cost_price', prod_resp.data)


class MerchandiseAndMixedCartTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = get_user_model().objects.create_user(
            email='buyer@example.com',
            password='StrongPassword123!',
            full_name='Test Buyer',
        )
        self.profile = create_pricing_profile({
            'name': 'Std Profile',
            'is_default': True,
            'is_active': True,
            'frame_pricing_mode': 'ADDITIONAL',
            'sizes': [{
                'size_code': 'A4',
                'base_price': '199.00',
                'frame_price': '300.00',
                'is_enabled': True,
                'bulk_discount_enabled': True,
                'tiers': [
                    {'min_quantity': 1, 'max_quantity': 2, 'price_per_poster': '199.00', 'is_active': True},
                    {'min_quantity': 3, 'max_quantity': None, 'price_per_poster': '149.00', 'is_active': True},
                ],
            }],
        })
        self.poster = Poster.objects.create(
            title='Mixed Cart Poster',
            base_price=Decimal('199.00'),
            stock=20,
            pricing_mode='STANDARD',
            pricing_profile=self.profile,
            is_featured=True,
            image=_tiny_png('mp.png'),
        )
        PosterSizePricing.objects.create(
            poster=self.poster, size='A4', base_price=Decimal('199.00'), is_enabled=True, bulk_discount_enabled=True
        )
        self.cat_clothing = MerchandiseCategory.objects.create(name='Clothing', slug='clothing', is_active=True)
        self.cat_tshirts = MerchandiseCategory.objects.create(
            name='T-Shirts', slug='t-shirts', parent=self.cat_clothing, is_active=True
        )
        self.tshirt = MerchandiseProduct.objects.create(
            title='Bengali Typography Tee',
            slug='bengali-typography-tee',
            sku='TEE-001',
            category=self.cat_tshirts,
            selling_price=Decimal('499.00'),
            original_price=Decimal('699.00'),
            cost_price=Decimal('210.00'),
            has_variants=True,
            variant_options_schema=['Size', 'Colour'],
            is_active=True,
            is_featured=True,
        )
        self.tshirt.categories.add(self.cat_tshirts)
        self.var_m = MerchandiseProductVariant.objects.create(
            product=self.tshirt, sku='TEE-001-M-BLK', options={'Size': 'M', 'Colour': 'Black'},
            price=Decimal('499.00'), stock_quantity=10, is_active=True,
        )
        self.var_xl = MerchandiseProductVariant.objects.create(
            product=self.tshirt, sku='TEE-001-XL-BLK', options={'Size': 'XL', 'Colour': 'Black'},
            price=Decimal('549.00'), stock_quantity=0, is_active=True,
        )

    def test_merchandise_variation_pricing_stock_and_privacy(self):
        # Variant price override works
        q = resolve_merchandise_price(self.tshirt, variant=self.var_m, quantity=2)
        self.assertEqual(q['unit_price'], Decimal('499.00'))
        self.assertEqual(q['total_price'], Decimal('998.00'))
        self.assertEqual(q['savings'], Decimal('400.00'))

        # Out of stock variant blocked
        with self.assertRaises(MerchandisePricingError) as ctx:
            resolve_merchandise_price(self.tshirt, variant=self.var_xl, quantity=1)
        self.assertEqual(ctx.exception.code, 'out_of_stock')

        # Public API hides cost_price
        resp = self.client.get(f'/api/merchandise/products/{self.tshirt.slug}/')
        self.assertEqual(resp.status_code, 200)
        self.assertNotIn('cost_price', resp.data)
        for v in resp.data['variants']:
            self.assertNotIn('cost_price', v)

    def test_mixed_cart_never_mixes_merchandise_into_poster_bulk_pool(self):
        quote = calculate_checkout([
            {'product_type': 'POSTER', 'poster_id': self.poster.id, 'size': 'A4', 'quantity': 2},
            {'product_type': 'MERCHANDISE', 'merchandise_product_id': self.tshirt.id, 'merchandise_variant_id': self.var_m.id, 'quantity': 2},
        ], user=self.user)
        # 2 posters + 2 tees = 4 items total, but poster pool MUST stay 2 (₹199 each, NOT 3+ ₹149 tier!)
        self.assertEqual(quote['product_subtotal'], Decimal('398.00'))
        self.assertEqual(quote['merchandise_subtotal'], Decimal('998.00'))
        self.assertEqual(quote['subtotal'], Decimal('1396.00'))

    def test_unified_homepage_endpoint_returns_both_types(self):
        resp = self.client.get('/api/homepage/products/?limit=4')
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data['featured_posters'][0]['product_type'], 'POSTER')
        self.assertEqual(resp.data['featured_merchandise'][0]['product_type'], 'MERCHANDISE')
        self.assertIn('pricing_version', resp.data)

    def test_invoice_and_recycle_bin_restore_work_for_merchandise(self):
        order = Order.objects.create(
            user=self.user, full_name='Buyer', phone='9876543210',
            address='Test St', city='Kolkata', pincode='700001',
            total_amount=Decimal('568.00'), shipping_charge=Decimal('69.00'),
            status='PENDING', inventory_deducted=True,
        )
        OrderItem.objects.create(
            order=order, product_type='MERCHANDISE', poster=None,
            merchandise_product=self.tshirt, merchandise_variant=self.var_m,
            merchandise_variant_snapshot={'Size': 'M', 'Colour': 'Black'},
            merchandise_sku='TEE-001-M-BLK', poster_title=self.tshirt.title,
            size='M / Black', price=Decimal('499.00'), total_price=Decimal('499.00'), quantity=1,
        )
        inv = get_invoice_data(order)
        self.assertEqual(inv['items'][0]['product_type'], 'MERCHANDISE')
        self.assertEqual(inv['financials']['merchandise_subtotal'], 499.0)

        # Recycle bin soft delete + restore
        self.tshirt.is_archived = True
        self.tshirt.is_active = False
        self.tshirt.save()
        entry = RecycleBinEntry.objects.create(
            item_type='MERCHANDISE_PRODUCT', original_id=str(self.tshirt.id),
            item_name=self.tshirt.title, original_section='Merchandise Products',
            deleted_by='admin', metadata={'was_active': True},
        )
        restore_recycle_entry(entry, 'admin')
        self.tshirt.refresh_from_db()
        self.assertFalse(self.tshirt.is_archived)
        self.assertTrue(self.tshirt.is_active)

        # Order cancellation restores merchandise variant stock
        order.refresh_from_db()
        self.var_m.stock_quantity = 9
        self.var_m.save()
        update_order_fulfillment(order.id, 'admin', {
            'expected_updated_at': order.updated_at,
            'status': 'CANCELLED',
            'cancellation_reason': 'Customer requested cancel',
        })
        self.var_m.refresh_from_db()
        self.assertEqual(self.var_m.stock_quantity, 10)

    def test_total_frame_pricing_mode_and_historical_snapshot_preservation(self):
        total_prof = create_pricing_profile({
            'name': 'Total Frame Profile',
            'is_default': False,
            'is_active': True,
            'frame_pricing_mode': 'TOTAL',
            'sizes': [{
                'size_code': 'A4',
                'base_price': '199.00',
                'frame_price': '749.00',
                'is_enabled': True,
                'bulk_discount_enabled': True,
                'tiers': [{'min_quantity': 1, 'max_quantity': None, 'price_per_poster': '199.00', 'is_active': True}],
            }],
        })
        p = Poster.objects.create(
            title='Total Frame Poster',
            base_price=Decimal('199.00'),
            stock=10,
            pricing_mode='STANDARD',
            pricing_profile=total_prof,
            image=_tiny_png('tf.png'),
        )
        PosterSizePricing.objects.create(poster=p, size='A4', base_price=Decimal('199.00'), is_enabled=True)
        q = calculate_poster_price(p, 'A4', 2, is_framed=True)
        self.assertEqual(q['unit_price'], Decimal('749.00'))
        self.assertEqual(q['total_price'], Decimal('1498.00'))

        # Historical order retains snapshot after admin updates pricing profile
        order = Order.objects.create(
            user=self.user, full_name='Buyer', phone='9876543210',
            address='Test St', city='Kolkata', pincode='700001',
            total_amount=Decimal('1567.00'), shipping_charge=Decimal('69.00'),
            status='CONFIRMED', inventory_deducted=True,
        )
        oi = OrderItem.objects.create(
            order=order, product_type='POSTER', poster=p,
            poster_title=p.title, size='A4', is_framed=True, frame_type='Standard Frame',
            frame_price=Decimal('749.00'), price=Decimal('749.00'),
            regular_unit_price=Decimal('749.00'), total_price=Decimal('1498.00'),
            quantity=2, pricing_profile_id=total_prof.id, pricing_profile_name=total_prof.name,
        )
        update_pricing_profile(total_prof, {
            'sizes': [{
                'size_code': 'A4', 'base_price': '299.00', 'frame_price': '999.00',
                'is_enabled': True, 'bulk_discount_enabled': True,
                'tiers': [{'min_quantity': 1, 'max_quantity': None, 'price_per_poster': '299.00', 'is_active': True}],
            }],
        })
        oi.refresh_from_db()
        self.assertEqual(oi.price, Decimal('749.00'))
        self.assertEqual(oi.total_price, Decimal('1498.00'))


class ReferenceChartAndMerchUploadTests(TestCase):
    """Tests Section 14 (Exact A5/A4/A3 Reference Chart) & Section 15 (Merchandise Upload/SVG/Validation)."""

    def setUp(self):
        self.profile = create_pricing_profile({
            'name': 'PeekPage Reference Chart',
            'is_default': True,
            'is_active': True,
            'frame_pricing_mode': 'ADDITIONAL',
            'sizes': [
                {
                    'size_code': 'A5', 'name': 'A5', 'base_price': '59.00', 'frame_price': '299.00',
                    'is_enabled': True, 'bulk_discount_enabled': True,
                    'tiers': [
                        {'min_quantity': 1, 'max_quantity': 3, 'price_per_poster': '59.00', 'is_active': True},
                        {'min_quantity': 4, 'max_quantity': 6, 'price_per_poster': '49.00', 'is_active': True},
                        {'min_quantity': 7, 'max_quantity': None, 'price_per_poster': '39.00', 'is_active': True},
                    ],
                },
                {
                    'size_code': 'A4', 'name': 'A4', 'base_price': '69.00', 'frame_price': '499.00',
                    'is_enabled': True, 'bulk_discount_enabled': True,
                    'tiers': [
                        {'min_quantity': 1, 'max_quantity': 3, 'price_per_poster': '69.00', 'is_active': True},
                        {'min_quantity': 4, 'max_quantity': 6, 'price_per_poster': '59.00', 'is_active': True},
                        {'min_quantity': 7, 'max_quantity': None, 'price_per_poster': '49.00', 'is_active': True},
                    ],
                },
                {
                    'size_code': 'A3', 'name': 'A3', 'base_price': '149.00', 'frame_price': '999.00',
                    'is_enabled': True, 'bulk_discount_enabled': True,
                    'tiers': [
                        {'min_quantity': 1, 'max_quantity': 3, 'price_per_poster': '149.00', 'is_active': True},
                        {'min_quantity': 4, 'max_quantity': 6, 'price_per_poster': '129.00', 'is_active': True},
                        {'min_quantity': 7, 'max_quantity': None, 'price_per_poster': '109.00', 'is_active': True},
                    ],
                },
            ],
        })
        self.poster = Poster.objects.create(
            title='Chart Test Poster', base_price=Decimal('69.00'), stock=100,
            pricing_mode='STANDARD', pricing_profile=self.profile, image=_tiny_png('ref.png'),
        )
        for sz, bp in (('A5', '59.00'), ('A4', '69.00'), ('A3', '149.00')):
            PosterSizePricing.objects.create(
                poster=self.poster, size=sz, base_price=Decimal(bp),
                is_enabled=True, bulk_discount_enabled=True,
            )
        self.cat = MerchandiseCategory.objects.create(name='Mugs', slug='mugs', is_active=True)

    def _raster_file(self, fmt, name):
        from io import BytesIO
        from PIL import Image
        buf = BytesIO()
        Image.new('RGB', (16, 16), color=(194, 101, 42)).save(buf, format=fmt)
        buf.seek(0)
        mime = {'JPEG': 'image/jpeg', 'PNG': 'image/png', 'WEBP': 'image/webp'}[fmt]
        return SimpleUploadedFile(name, buf.read(), content_type=mime)

    def test_exact_reference_price_chart_matrix_and_size_isolation(self):
        matrix = [
            ('A5', 1, '59.00'), ('A5', 3, '59.00'), ('A5', 4, '49.00'), ('A5', 6, '49.00'), ('A5', 7, '39.00'),
            ('A4', 1, '69.00'), ('A4', 4, '59.00'), ('A4', 7, '49.00'),
            ('A3', 1, '149.00'), ('A3', 4, '129.00'), ('A3', 7, '109.00'),
        ]
        for size, qty, expected in matrix:
            with self.subTest(size=size, qty=qty):
                res = calculate_poster_price(self.poster, size, qty)
                self.assertEqual(res['unit_price'], Decimal(expected))

        # Mixed sizes in one cart MUST NOT cross-pool into each other's bulk tiers
        cart = calculate_cart_pricing([
            {'poster_id': self.poster.id, 'size': 'A5', 'quantity': 2},
            {'poster_id': self.poster.id, 'size': 'A4', 'quantity': 2},
            {'poster_id': self.poster.id, 'size': 'A3', 'quantity': 2},
        ])
        by_sz = {it['size']: it['unit_price'] for it in cart['items']}
        self.assertEqual(by_sz, {'A5': Decimal('59.00'), 'A4': Decimal('69.00'), 'A3': Decimal('149.00')})

    def test_merchandise_upload_formats_svg_security_and_validation(self):
        from django.http import QueryDict
        from django.utils.datastructures import MultiValueDict
        from apps.merchandise.serializers import MerchandiseProductWriteSerializer

        def make_payload(sku, files=None, title='Mug Item', price='299.00', has_variants=False, variants_data=None):
            qd = QueryDict('', mutable=True)
            qd.update({
                'title': title,
                'sku': sku,
                'selling_price': price,
                'stock_quantity': '10',
                'is_active': 'true',
                'has_variants': 'true' if has_variants else 'false',
                'categories': f'[{self.cat.id}]',
            })
            if variants_data is not None:
                import json
                qd['variants_data'] = json.dumps(variants_data)
            if files is not None:
                for f in files:
                    qd.appendlist('uploaded_images', f)
            return qd

        # 1. Without image
        s0 = MerchandiseProductWriteSerializer(data=make_payload('MUG-NOIMG'))
        self.assertTrue(s0.is_valid(), s0.errors)
        s0.save()

        # 2. Single JPEG, PNG, WebP (regression test for _to_plain_dict ListField bug!)
        for fmt, ext in (('JPEG', 'jpg'), ('PNG', 'png'), ('WEBP', 'webp')):
            s = MerchandiseProductWriteSerializer(data=make_payload(f'MUG-{fmt}', [self._raster_file(fmt, f'm.{ext}')]))
            self.assertTrue(s.is_valid(), f'{fmt} failed: {s.errors}')
            prod = s.save()
            self.assertEqual(prod.images.count(), 1)

        # 3. Multiple images
        s_multi = MerchandiseProductWriteSerializer(
            data=make_payload('MUG-MULTI', [self._raster_file('JPEG', '1.jpg'), self._raster_file('PNG', '2.png')])
        )
        self.assertTrue(s_multi.is_valid(), s_multi.errors)
        p_multi = s_multi.save()
        self.assertEqual(p_multi.images.count(), 2)

        # 4. SVG rejected with clear filename-specific security error
        svg_bytes = b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>'
        svg_file = SimpleUploadedFile('evil_logo.svg', svg_bytes, content_type='image/svg+xml')
        s_svg = MerchandiseProductWriteSerializer(data=make_payload('MUG-SVG', [svg_file]))
        self.assertFalse(s_svg.is_valid())
        self.assertIn('evil_logo.svg', str(s_svg.errors))
        self.assertIn('SVG', str(s_svg.errors))

        # 5. Disguised SVG renamed to .png rejected
        fake_png = SimpleUploadedFile('disguised.png', svg_bytes, content_type='image/png')
        s_fake = MerchandiseProductWriteSerializer(data=make_payload('MUG-FAKE', [fake_png]))
        self.assertFalse(s_fake.is_valid())
        self.assertIn('disguised.png', str(s_fake.errors))

        # 6. Duplicate SKU rejected
        s_dup = MerchandiseProductWriteSerializer(data=make_payload('MUG-NOIMG'))
        self.assertFalse(s_dup.is_valid())
        self.assertIn('sku', s_dup.errors)

        # 7. Invalid price rejected
        s_bad_price = MerchandiseProductWriteSerializer(data=make_payload('MUG-NEG', price='-50'))
        self.assertFalse(s_bad_price.is_valid())
        self.assertIn('selling_price', s_bad_price.errors)

        # 8. Missing title rejected
        s_no_title = MerchandiseProductWriteSerializer(data=make_payload('MUG-NOTITLE', title=''))
        self.assertFalse(s_no_title.is_valid())
        self.assertIn('title', s_no_title.errors)

        # 9. With variations
        s_var = MerchandiseProductWriteSerializer(data=make_payload(
            'MUG-VAR', has_variants=True,
            variants_data=[{'sku': 'MUG-VAR-WHT', 'options': {'Colour': 'White'}, 'price': '349.00', 'stock_quantity': 5}],
        ))
        self.assertTrue(s_var.is_valid(), s_var.errors)
        p_var = s_var.save()
        self.assertEqual(p_var.variants.count(), 1)


class UnifiedProductAndWishlistTests(TestCase):
    """Tests Unified Product Listing API, Pagination, Cache Invalidation, and Mixed Wishlist Sync."""

    def setUp(self):
        from django.core.cache import cache
        cache.clear()
        self.profile = create_pricing_profile({
            'name': 'Unified Test Profile',
            'is_default': True,
            'is_active': True,
            'frame_pricing_mode': 'ADDITIONAL',
            'sizes': [
                {
                    'size_code': 'A4', 'name': 'A4', 'base_price': '69.00', 'frame_price': '499.00',
                    'is_enabled': True, 'bulk_discount_enabled': True,
                    'tiers': [
                        {'min_quantity': 1, 'max_quantity': 3, 'price_per_poster': '69.00', 'is_active': True},
                        {'min_quantity': 4, 'max_quantity': None, 'price_per_poster': '59.00', 'is_active': True},
                    ],
                },
            ],
        })
        self.posters = []
        for i in range(3):
            p = Poster.objects.create(
                title=f'Unified Poster {i}', base_price=Decimal('69.00'), cost_price=Decimal('25.00'),
                stock=10, is_active=True, is_featured=True, pricing_profile=self.profile,
                image=_tiny_png(f'up{i}.png'),
            )
            PosterSizePricing.objects.create(poster=p, size='A4', base_price=Decimal('69.00'), is_enabled=True)
            self.posters.append(p)

        self.hidden_poster = Poster.objects.create(
            title='Hidden Poster', base_price=Decimal('99.00'), stock=10, is_active=False, image=_tiny_png('hp.png')
        )

        self.cat = MerchandiseCategory.objects.create(name='Apparel', slug='apparel', is_active=True)
        self.merch = []
        for i in range(3):
            m = MerchandiseProduct.objects.create(
                title=f'Unified Merch {i}', slug=f'unified-merch-{i}', sku=f'UM-{i}',
                category=self.cat, selling_price=Decimal('499.00'), original_price=Decimal('599.00'),
                cost_price=Decimal('180.00'), stock_quantity=8, is_active=True, is_featured=True,
            )
            m.categories.add(self.cat)
            self.merch.append(m)

        self.hidden_merch = MerchandiseProduct.objects.create(
            title='Hidden Merch', slug='hidden-merch', sku='UM-HID',
            category=self.cat, selling_price=Decimal('299.00'), stock_quantity=5, is_active=False,
        )

        from django.contrib.auth import get_user_model
        User = get_user_model()
        self.user1 = User.objects.create_user(email='wl1@example.com', phone='9876543211', password='Password123!')
        self.user2 = User.objects.create_user(email='wl2@example.com', phone='9876543212', password='Password123!')

    def test_unified_product_api_pagination_filters_and_security(self):
        client = APIClient()
        r1 = client.get('/api/products/unified/?page=1&page_size=4', HTTP_HOST='localhost')
        r2 = client.get('/api/products/unified/?page=2&page_size=4', HTTP_HOST='localhost')
        self.assertEqual(r1.status_code, 200)
        self.assertEqual(r2.status_code, 200)
        d1, d2 = r1.json(), r2.json()
        self.assertEqual(d1['count'], 6)
        self.assertEqual(len(d1['results']), 4)
        self.assertEqual(len(d2['results']), 2)
        self.assertIsNotNone(d1['next'])
        self.assertIsNone(d2['next'])

        keys1 = {(x['product_type'], x['id']) for x in d1['results']}
        keys2 = {(x['product_type'], x['id']) for x in d2['results']}
        self.assertEqual(len(keys1 & keys2), 0)
        self.assertEqual({x['product_type'] for x in d1['results'] + d2['results']}, {'poster', 'merchandise'})
        self.assertFalse(any('cost_price' in str(x) for x in d1['results'] + d2['results']))

        # Type filter: poster only
        rp = client.get('/api/products/unified/?product_type=poster', HTTP_HOST='localhost')
        self.assertEqual(rp.status_code, 200)
        self.assertEqual(rp.json()['count'], 3)
        self.assertTrue(all(x['product_type'] == 'poster' for x in rp.json()['results']))

        # Type filter: merchandise only
        rm = client.get('/api/products/unified/?product_type=merchandise', HTTP_HOST='localhost')
        self.assertEqual(rm.status_code, 200)
        self.assertEqual(rm.json()['count'], 3)
        self.assertTrue(all(x['product_type'] == 'merchandise' for x in rm.json()['results']))

    def test_wishlist_crud_isolation_and_guest_sync_merge(self):
        c1 = APIClient()
        c2 = APIClient()
        c1.force_authenticate(user=self.user1)
        c2.force_authenticate(user=self.user2)

        # Unauthenticated blocked
        anon = APIClient()
        self.assertIn(anon.get('/api/auth/wishlist/', HTTP_HOST='localhost').status_code, (401, 403))

        # Add poster & merchandise for user1
        add_p = c1.post('/api/auth/wishlist/', {'product_type': 'poster', 'product_id': self.posters[0].id}, format='json', HTTP_HOST='localhost')
        self.assertEqual(add_p.status_code, 201)
        add_m = c1.post('/api/auth/wishlist/', {'product_type': 'merchandise', 'product_id': self.merch[0].id}, format='json', HTTP_HOST='localhost')
        self.assertEqual(add_m.status_code, 201)

        # Duplicate add returns 200 (idempotent)
        dup_p = c1.post('/api/auth/wishlist/', {'product_type': 'poster', 'product_id': self.posters[0].id}, format='json', HTTP_HOST='localhost')
        self.assertEqual(dup_p.status_code, 200)
        self.assertFalse(dup_p.json()['created'])

        # Status check
        st = c1.get(f'/api/auth/wishlist/status/?product_type=merchandise&product_id={self.merch[0].id}', HTTP_HOST='localhost')
        self.assertEqual(st.status_code, 200)
        self.assertTrue(st.json()['in_wishlist'])

        # User2 CANNOT see or delete user1's wishlist items
        self.assertEqual(c2.get('/api/auth/wishlist/', HTTP_HOST='localhost').json()['count'], 0)
        del_other = c2.delete(f'/api/auth/wishlist/poster/{self.posters[0].id}/', HTTP_HOST='localhost')
        self.assertFalse(del_other.json()['removed'])

        # Guest sync merges new items + deduplicates existing + skips inactive items
        sync = c1.post('/api/auth/wishlist/sync/', {
            'items': [
                {'product_type': 'poster', 'product_id': self.posters[0].id},  # duplicate
                {'product_type': 'poster', 'product_id': self.posters[1].id},  # new
                {'product_type': 'poster', 'product_id': self.hidden_poster.id},  # inactive -> skipped
                {'product_type': 'merchandise', 'product_id': self.merch[0].id},  # duplicate
                {'product_type': 'merchandise', 'product_id': self.merch[1].id},  # new
                {'product_type': 'merchandise', 'product_id': self.hidden_merch.id},  # inactive -> skipped
            ]
        }, format='json', HTTP_HOST='localhost')
        self.assertEqual(sync.status_code, 200)
        sd = sync.json()
        self.assertTrue(sd['synced'])
        self.assertEqual(sd['added_count'], 2)
        self.assertEqual(sd['count'], 4)

        # Delete works for owner
        rem = c1.delete(f'/api/auth/wishlist/merchandise/{self.merch[0].id}/', HTTP_HOST='localhost')
        self.assertTrue(rem.json()['removed'])
        self.assertEqual(c1.get('/api/auth/wishlist/', HTTP_HOST='localhost').json()['count'], 3)

    def test_homepage_cache_and_version_invalidation(self):
        from apps.merchandise.unified_views import bump_catalog_version
        from apps.products.pricing_version import bump_pricing_version

        client = APIClient()
        r1 = client.get('/api/homepage/products/?limit=8', HTTP_HOST='localhost')
        self.assertEqual(r1.status_code, 200)
        v1 = r1.json()['catalog_version']
        p1 = r1.json()['pricing_version']
        self.assertIn('featured_products', r1.json())
        self.assertIn('latest_posters', r1.json())

        bump_catalog_version()
        r2 = client.get('/api/homepage/products/?limit=8', HTTP_HOST='localhost')
        self.assertNotEqual(r2.json()['catalog_version'], v1)

        bump_pricing_version()
        r3 = client.get('/api/homepage/products/?limit=8', HTTP_HOST='localhost')
        self.assertNotEqual(r3.json()['pricing_version'], p1)
