"""
Comprehensive Tests for Dynamic Poster Pricing & Bulk Discount Management
-------------------------------------------------------------------------
Tests all 12 scenarios + validation/security edge cases:
1. Admin creates a new product with A5, A4, A3 default pricing.
2. Admin modifies A5 price via dedicated pricing endpoint.
3. Admin configures arbitrary custom tiers (1-3, 4-6, 7-10, 11-20, 21+).
4. Customer quotes / purchases 1 poster.
5. Customer quotes / purchases 4 posters (and 5 posters savings check).
6. Customer quotes / purchases 7 posters.
7. Customer selects different sizes (A5, A4, A3) and disabled size rejection.
8. Multiple poster products / sizes in single checkout.
9. Checkout preview + order placement flow.
10. Price manipulation attempts (fake price/unit_price/expected_total).
11. Admin changes product price AFTER an order has been placed.
12. Existing order retains original historical pricing snapshot.
13. Tier validation: overlaps, negative prices, min_qty < 1, unusual pricing warning & confirmation.
14. Unauthorised customer access to admin pricing endpoints is rejected.
15. Purchase mode flags (bulk-only minimum quantity, bulk discounts disabled).
"""

import json
from decimal import Decimal
from io import BytesIO
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from PIL import Image
from rest_framework import status
from rest_framework.test import APIClient

from apps.accounts.views import get_tokens_for_user
from apps.orders.models import Order, OrderItem
from apps.orders.services.documents import get_invoice_data
from apps.products.models import Poster, PosterPricingTier, PosterSizePricing
from apps.products.pricing_service import (
    DEFAULT_POSTER_PRICING,
    PricingValidationError,
    calculate_poster_price,
    sync_poster_pricing,
    validate_size_pricings_payload,
)

User = get_user_model()


def make_test_image(name='poster.png'):
    buf = BytesIO()
    Image.new('RGB', (40, 60), color=(180, 75, 45)).save(buf, format='PNG')
    return SimpleUploadedFile(name, buf.getvalue(), content_type='image/png')


class DynamicPosterPricingTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.admin_user = {'username': 'pricing-admin', 'role': 'admin', '_id': 'adm-1'}

        self.customer = User.objects.create_user(
            email='buyer@example.com',
            phone='9876543210',
            password='StrongPassword@123',
            full_name='Art Buyer',
        )
        tokens = get_tokens_for_user(self.customer)
        self.customer_auth = f"Bearer {tokens['access']}"

        self.poster = Poster.objects.create(
            title='Bengali Art Poster',
            bengali_title='বাংলা শিল্প পোস্টার',
            description='Heritage print',
            base_price=Decimal('69.00'),
            stock=200,
            is_active=True,
        )
        sync_poster_pricing(self.poster, DEFAULT_POSTER_PRICING)

    def _auth_customer(self):
        self.client.credentials(HTTP_AUTHORIZATION=self.customer_auth)

    def _admin_context(self):
        def fake_has_perm(self_perm, request, view):
            request.admin_user = self.admin_user
            return True

        return (
            patch('apps.admin_auth.permissions.IsMongoDBAdminAuthenticated.has_permission', fake_has_perm),
            patch('apps.products.views._write_audit'),
        )

    def _place_order(self, items, expected_total, key, coupon_code=''):
        self._auth_customer()
        return self.client.post(
            '/api/orders/checkout/',
            {
                'full_name': 'Art Buyer',
                'phone': '9876543210',
                'address': '12 College Street, West Bengal',
                'city': 'Kolkata',
                'pincode': '700073',
                'coupon_code': coupon_code,
                'expected_total': f'{Decimal(str(expected_total)):.2f}',
                'terms_accepted': True,
                'items': items,
            },
            format='json',
            HTTP_IDEMPOTENCY_KEY=key,
        )

    def test_01_admin_creates_product_with_a5_a4_a3_pricing(self):
        p1, p2 = self._admin_context()
        with p1, p2:
            resp = self.client.post(
                '/api/products/manage/',
                {
                    'title': 'Ray Classic',
                    'base_price': '69.00',
                    'stock': 50,
                    'image': make_test_image('ray.png'),
                    'size_pricings': json.dumps(DEFAULT_POSTER_PRICING),
                },
                format='multipart',
            )
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED, resp.data)
        self.assertEqual(resp.data['available_sizes'], ['A5', 'A4', 'A3'])
        prices = {entry['size']: entry['base_price'] for entry in resp.data['size_pricings']}
        self.assertEqual(prices, {'A5': '59.00', 'A4': '69.00', 'A3': '149.00'})
        self.assertEqual(resp.data['starting_price'], '59.00')

    def test_02_admin_changes_a5_price(self):
        updated = json.loads(json.dumps(DEFAULT_POSTER_PRICING))
        updated[0]['base_price'] = '75.00'
        updated[0]['tiers'][0]['tier_price'] = '75.00'

        p1, p2 = self._admin_context()
        with p1, p2:
            resp = self.client.put(
                f'/api/products/manage/{self.poster.id}/pricing/',
                {'pricing_mode': 'SPECIAL', 'size_pricings': updated},
                format='json',
            )
        self.assertEqual(resp.status_code, status.HTTP_200_OK, resp.data)
        a5 = next(e for e in resp.data['size_pricings'] if e['size'] == 'A5')
        self.assertEqual(a5['base_price'], '75.00')

        quote = calculate_poster_price(self.poster.id, 'A5', 1)
        self.assertEqual(quote['unit_price'], Decimal('75.00'))

    def test_03_admin_adds_custom_quantity_tiers(self):
        custom = [
            {
                'size': 'A4',
                'base_price': '100.00',
                'is_enabled': True,
                'bulk_discount_enabled': True,
                'tiers': [
                    {'min_quantity': 1, 'max_quantity': 3, 'tier_price': '100.00', 'is_active': True},
                    {'min_quantity': 4, 'max_quantity': 6, 'tier_price': '90.00', 'is_active': True},
                    {'min_quantity': 7, 'max_quantity': 10, 'tier_price': '80.00', 'is_active': True},
                    {'min_quantity': 11, 'max_quantity': 20, 'tier_price': '70.00', 'is_active': True},
                    {'min_quantity': 21, 'max_quantity': None, 'tier_price': '60.00', 'is_active': True},
                ],
            }
        ]
        p1, p2 = self._admin_context()
        with p1, p2:
            resp = self.client.put(
                '/api/products/manage/global-pricing/',
                {'size_pricings': custom},
                format='json',
            )
        self.assertEqual(resp.status_code, status.HTTP_200_OK, resp.data)

        expected = [(2, '100.00'), (5, '90.00'), (8, '80.00'), (15, '70.00'), (25, '60.00')]
        for qty, unit in expected:
            q = calculate_poster_price(self.poster.id, 'A4', qty)
            self.assertEqual(q['unit_price'], Decimal(unit), f'qty={qty}')
            self.assertEqual(q['total_price'], Decimal(unit) * qty, f'qty={qty}')

    def test_04_05_06_default_tier_calculations_and_next_tier_hint(self):
        # 1 poster A5 -> ₹59
        r1 = self.client.post('/api/products/calculate-price/', {'poster_id': self.poster.id, 'size': 'A5', 'quantity': 1}, format='json')
        self.assertEqual(r1.status_code, 200)
        self.assertEqual(r1.data['unit_price'], '59.00')
        self.assertEqual(r1.data['total_price'], '59.00')
        self.assertEqual(r1.data['savings'], '0.00')
        self.assertEqual(r1.data['next_tier']['quantity_needed'], 3)
        self.assertEqual(r1.data['next_tier']['tier_price'], '49.00')

        # 4 posters A5 -> ₹49 each = ₹196, save ₹40
        r4 = self.client.post('/api/products/calculate-price/', {'poster_id': self.poster.id, 'size': 'A5', 'quantity': 4}, format='json')
        self.assertEqual(r4.data['unit_price'], '49.00')
        self.assertEqual(r4.data['total_price'], '196.00')
        self.assertEqual(r4.data['savings'], '40.00')
        self.assertEqual(r4.data['next_tier']['quantity_needed'], 3)

        # 5 posters A5 -> ₹49 each = ₹245, save ₹50 (matches prompt example)
        r5 = self.client.post('/api/products/calculate-price/', {'poster_id': self.poster.id, 'size': 'A5', 'quantity': 5}, format='json')
        self.assertEqual(r5.data['unit_price'], '49.00')
        self.assertEqual(r5.data['total_price'], '245.00')
        self.assertEqual(r5.data['savings'], '50.00')
        self.assertEqual(r5.data['applied_tier_label'], '4–6 posters')

        # 7 posters A5 -> ₹39 each = ₹273, save ₹140
        r7 = self.client.post('/api/products/calculate-price/', {'poster_id': self.poster.id, 'size': 'A5', 'quantity': 7}, format='json')
        self.assertEqual(r7.data['unit_price'], '39.00')
        self.assertEqual(r7.data['total_price'], '273.00')
        self.assertEqual(r7.data['savings'], '140.00')
        self.assertIsNone(r7.data['next_tier'])

    def test_07_different_sizes_and_disabled_size_rejected(self):
        self.assertEqual(calculate_poster_price(self.poster.id, 'A5', 1)['unit_price'], Decimal('59.00'))
        self.assertEqual(calculate_poster_price(self.poster.id, 'A4', 1)['unit_price'], Decimal('69.00'))
        self.assertEqual(calculate_poster_price(self.poster.id, 'A3', 1)['unit_price'], Decimal('149.00'))
        self.assertEqual(calculate_poster_price(self.poster.id, 'A3', 7)['unit_price'], Decimal('109.00'))

        # Disable A3
        PosterSizePricing.objects.filter(poster=self.poster, size='A3').update(is_enabled=False)
        resp = self.client.post('/api/products/calculate-price/', {'poster_id': self.poster.id, 'size': 'A3', 'quantity': 1}, format='json')
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)

    def test_08_09_multiple_products_and_sizes_checkout(self):
        poster2 = Poster.objects.create(
            title='Second Poster',
            base_price=Decimal('69.00'),
            stock=100,
            is_active=True,
        )
        sync_poster_pricing(poster2, DEFAULT_POSTER_PRICING)

        items = [
            {'poster_id': self.poster.id, 'size': 'A5', 'frame_type': 'None', 'mat_type': 'none', 'quantity': 5},  # 5 * 49 = 245 (save 50)
            {'poster_id': poster2.id, 'size': 'A3', 'frame_type': 'None', 'mat_type': 'none', 'quantity': 4},      # 4 * 129 = 516 (save 80)
        ]
        self._auth_customer()
        preview = self.client.post('/api/orders/checkout/preview/', {'items': items, 'coupon_code': ''}, format='json')
        self.assertEqual(preview.status_code, status.HTTP_200_OK, preview.data)
        self.assertEqual(preview.data['subtotal'], '761.00')
        self.assertEqual(preview.data['bulk_savings'], '130.00')
        self.assertEqual(preview.data['shipping_charge'], '0.00')
        self.assertEqual(preview.data['total_amount'], '761.00')

        order_resp = self._place_order(items, '761.00', 'dyn-pricing-multi-01')
        self.assertEqual(order_resp.status_code, status.HTTP_201_CREATED, order_resp.data)
        self.assertEqual(order_resp.data['total_amount'], '761.00')

    def test_10_price_manipulation_blocked(self):
        tampered_items = [
            {
                'poster_id': self.poster.id,
                'size': 'A5',
                'frame_type': 'None',
                'mat_type': 'none',
                'quantity': 5,
                'price': '1.00',
                'unit_price': '1.00',
                'total': '5.00',
            }
        ]
        self._auth_customer()
        preview = self.client.post('/api/orders/checkout/preview/', {'items': tampered_items, 'coupon_code': ''}, format='json')
        self.assertEqual(preview.status_code, 200)
        # Backend completely ignores tampered price and computes 5 * 49 = 245.00 (+ 49 shipping = 294.00)
        self.assertEqual(preview.data['items'][0]['unit_price'], '49.00')
        self.assertEqual(preview.data['subtotal'], '245.00')
        self.assertEqual(preview.data['total_amount'], '294.00')

        # Attempting checkout with manipulated expected_total fails with 409 price_changed
        bad_checkout = self._place_order(tampered_items, '5.00', 'dyn-pricing-tamper-01')
        self.assertEqual(bad_checkout.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(bad_checkout.data['code'], 'price_changed')
        self.assertEqual(Order.objects.count(), 0)

    def test_11_12_historical_order_retains_snapshot_after_price_change(self):
        items = [
            {'poster_id': self.poster.id, 'size': 'A5', 'frame_type': 'None', 'mat_type': 'none', 'quantity': 5},
        ]
        # 5 * 49 = 245 + 49 shipping = 294
        order_resp = self._place_order(items, '294.00', 'dyn-pricing-hist-01')
        self.assertEqual(order_resp.status_code, status.HTTP_201_CREATED, order_resp.data)
        order_id = order_resp.data['id']

        # Admin triples A5 prices after order placement
        updated = json.loads(json.dumps(DEFAULT_POSTER_PRICING))
        updated[0]['base_price'] = '199.00'
        updated[0]['tiers'] = [
            {'min_quantity': 1, 'max_quantity': 3, 'tier_price': '199.00', 'is_active': True},
            {'min_quantity': 4, 'max_quantity': None, 'tier_price': '179.00', 'is_active': True},
        ]
        p1, p2 = self._admin_context()
        with p1, p2:
            upd = self.client.put('/api/products/manage/global-pricing/', {'size_pricings': updated}, format='json')
        self.assertEqual(upd.status_code, status.HTTP_200_OK)

        # Existing order MUST keep its original snapshot
        item = OrderItem.objects.get(order_id=order_id)
        self.assertEqual(item.size, 'A5')
        self.assertEqual(item.regular_unit_price, Decimal('59.00'))
        self.assertEqual(item.price, Decimal('49.00'))
        self.assertEqual(item.applied_tier_label, '4–6 posters')
        self.assertEqual(item.discount_amount, Decimal('50.00'))
        self.assertEqual(item.total_price, Decimal('245.00'))

        # Invoice also uses snapshot
        invoice = get_invoice_data(Order.objects.get(pk=order_id))
        self.assertEqual(invoice['items'][0]['unit_price'], 49.0)
        self.assertEqual(invoice['items'][0]['line_total'], 245.0)
        self.assertEqual(invoice['items'][0]['applied_tier_label'], '4–6 posters')
        self.assertEqual(invoice['items'][0]['bulk_savings'], 50.0)

        # New order uses new price (5 * 179 = 895, free shipping >= 299)
        new_quote = self.client.post('/api/products/calculate-price/', {'poster_id': self.poster.id, 'size': 'A5', 'quantity': 5}, format='json')
        self.assertEqual(new_quote.data['unit_price'], '179.00')
        self.assertEqual(new_quote.data['total_price'], '895.00')

    def test_13_validation_overlaps_negative_min_qty_and_unusual_pricing(self):
        # Overlapping ranges
        with self.assertRaises(PricingValidationError) as ctx:
            validate_size_pricings_payload([{
                'size': 'A4', 'base_price': '69.00', 'is_enabled': True, 'bulk_discount_enabled': True,
                'tiers': [
                    {'min_quantity': 1, 'max_quantity': 5, 'tier_price': '69.00', 'is_active': True},
                    {'min_quantity': 5, 'max_quantity': 10, 'tier_price': '59.00', 'is_active': True},
                ],
            }])
        self.assertIn('overlap', ctx.exception.detail.lower())

        # Negative price
        with self.assertRaises(PricingValidationError):
            validate_size_pricings_payload([{
                'size': 'A4', 'base_price': '69.00', 'is_enabled': True, 'bulk_discount_enabled': True,
                'tiers': [{'min_quantity': 1, 'max_quantity': 3, 'tier_price': '-5.00', 'is_active': True}],
            }])

        # min_quantity < 1
        with self.assertRaises(PricingValidationError):
            validate_size_pricings_payload([{
                'size': 'A4', 'base_price': '69.00', 'is_enabled': True, 'bulk_discount_enabled': True,
                'tiers': [{'min_quantity': 0, 'max_quantity': 3, 'tier_price': '69.00', 'is_active': True}],
            }])

        # Unusual pricing warning without confirmation
        unusual = [{
            'size': 'A4', 'base_price': '69.00', 'is_enabled': True, 'bulk_discount_enabled': True,
            'tiers': [
                {'min_quantity': 1, 'max_quantity': 3, 'tier_price': '69.00', 'is_active': True},
                {'min_quantity': 4, 'max_quantity': None, 'tier_price': '89.00', 'is_active': True},
            ],
        }]
        with self.assertRaises(PricingValidationError) as ctx:
            validate_size_pricings_payload(unusual, confirm_unusual_pricing=False)
        self.assertEqual(ctx.exception.code, 'unusual_pricing_warning')

        # Succeeds when explicitly confirmed
        normalized, warnings = validate_size_pricings_payload(unusual, confirm_unusual_pricing=True)
        self.assertEqual(len(normalized), 1)
        self.assertEqual(len(warnings), 1)

    def test_14_unauthorised_customer_cannot_modify_pricing(self):
        self._auth_customer()
        resp = self.client.put(
            f'/api/products/manage/{self.poster.id}/pricing/',
            {'size_pricings': DEFAULT_POSTER_PRICING},
            format='json',
        )
        self.assertIn(resp.status_code, (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN))

        defaults_resp = self.client.get('/api/products/manage/pricing-defaults/')
        self.assertIn(defaults_resp.status_code, (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN))

    def test_15_purchase_mode_and_disable_bulk_discounts(self):
        # Disable bulk discounts -> 7 posters charged at regular A5 price ₹59
        self.poster.bulk_discount_enabled = False
        self.poster.save(update_fields=['bulk_discount_enabled'])
        q = calculate_poster_price(self.poster.id, 'A5', 7)
        self.assertEqual(q['unit_price'], Decimal('59.00'))
        self.assertEqual(q['savings'], Decimal('0.00'))
        self.assertFalse(q['bulk_discount_applied'])

        # Bulk-only purchase mode -> quantity 1 rejected
        self.poster.bulk_discount_enabled = True
        self.poster.allow_individual_purchase = False
        self.poster.allow_bulk_purchase = True
        self.poster.save(update_fields=['bulk_discount_enabled', 'allow_individual_purchase', 'allow_bulk_purchase'])

        resp = self.client.post('/api/products/calculate-price/', {'poster_id': self.poster.id, 'size': 'A5', 'quantity': 1}, format='json')
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(resp.data['code'], 'bulk_minimum_required')

        # Quantity 4 succeeds
        resp_ok = self.client.post('/api/products/calculate-price/', {'poster_id': self.poster.id, 'size': 'A5', 'quantity': 4}, format='json')
        self.assertEqual(resp_ok.status_code, status.HTTP_200_OK)
        self.assertEqual(resp_ok.data['unit_price'], '49.00')
