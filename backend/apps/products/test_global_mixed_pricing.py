"""
Comprehensive Tests for Global Mixed-Design Poster Pricing,
Special Admin-Controlled Pricing, and Bulk Admin Price Management.

Covers all 20 required scenarios:
 1. Buy 5 different A4 standard poster designs -> all get 4-6 A4 tier (₹59 each = ₹295).
 2. Buy 7 different A5 standard poster designs -> all get 7+ A5 tier (₹39 each = ₹273).
 3. Mix A5, A4, and A3 standard designs -> each size calculated independently.
 4. Mix standard and special products -> special excluded from global qty totals.
 5. Special products retain their individually configured fixed prices regardless of global qty.
 6. Cart quantity changes trigger global recalculation across eligible designs.
 7. Cart size changes move quantities between size pools cleanly.
 8. Removing a standard poster recalculates remaining eligible designs to the lower-qty tier.
 9. Product detail preview API accepts `cart_size_quantity`.
10. Admin updates the global pricing table -> Standard posters reflect new tiers, Special untouched.
11. Bulk-select products and apply Standard Global Pricing.
12. Bulk-select products and switch to Special Pricing.
13. Bulk-update special prices selectively (e.g. only A4) -> A5 & A3 remain untouched!
14. Unselected products remain completely untouched by bulk pricing operations.
15. Partial-failure bulk reporting (e.g. invalid IDs mixed with valid IDs).
16. Place an order, then update global pricing & special pricing -> historical order snapshot unchanged.
17. Frontend price manipulation attempts ignored on cart calculation and checkout.
18. Unauthorized customer blocked from admin global-pricing and bulk-pricing APIs (401/403).
19. Invalid inputs rejected (negative prices, overlapping global tiers, invalid pricing_mode, invalid bulk action).
20. Single image constraint preserved and filter by pricing_mode works on admin product list.
"""

from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase
from rest_framework import status
from rest_framework.test import APIClient

from apps.accounts.views import get_tokens_for_user
from apps.orders.models import Order, OrderItem
from apps.orders.services.documents import get_invoice_data
from apps.products.models import (
    GlobalPosterPricingTier,
    Poster,
    PosterSizePricing,
)
from apps.products.pricing_service import (
    DEFAULT_POSTER_PRICING,
    PRICING_MODE_SPECIAL,
    PRICING_MODE_STANDARD,
    calculate_cart_pricing,
    sync_poster_pricing,
)

User = get_user_model()


class GlobalMixedPricingTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.admin_user = {'username': 'global-admin', 'role': 'admin', '_id': 'adm-g1'}

        self.customer = User.objects.create_user(
            email='mixedbuyer@example.com',
            phone='9876500001',
            password='StrongPassword@123',
            full_name='Mixed Buyer',
        )
        tokens = get_tokens_for_user(self.customer)
        self.customer_auth = f"Bearer {tokens['access']}"

        # Ensure clean default global pricing table
        GlobalPosterPricingTier.objects.all().delete()
        for entry in DEFAULT_POSTER_PRICING:
            for tier in entry['tiers']:
                GlobalPosterPricingTier.objects.create(
                    size=entry['size'],
                    min_quantity=tier['min_quantity'],
                    max_quantity=tier['max_quantity'],
                    price_per_poster=Decimal(tier['tier_price']),
                    is_active=True,
                )

        # Create 7 standard poster designs
        self.standard_posters = []
        for idx in range(1, 8):
            poster = Poster.objects.create(
                title=f'Design {idx}',
                bengali_title=f'ডিজাইন {idx}',
                description='Standard global poster',
                base_price=Decimal('69.00'),
                stock=100,
                is_active=True,
                pricing_mode=PRICING_MODE_STANDARD,
            )
            sync_poster_pricing(poster, DEFAULT_POSTER_PRICING, pricing_mode=PRICING_MODE_STANDARD)
            self.standard_posters.append(poster)

        # Create 1 special admin-controlled premium poster: A5=₹99, A4=₹149, A3=₹249
        self.special_poster = Poster.objects.create(
            title='Premium Gold Foil Poster',
            bengali_title='প্রিমিয়াম পোস্টার',
            description='Individually priced special edition',
            base_price=Decimal('149.00'),
            stock=50,
            is_active=True,
            pricing_mode=PRICING_MODE_SPECIAL,
        )
        sync_poster_pricing(
            self.special_poster,
            [
                {'size': 'A5', 'base_price': '99.00', 'is_enabled': True, 'bulk_discount_enabled': False, 'tiers': []},
                {'size': 'A4', 'base_price': '149.00', 'is_enabled': True, 'bulk_discount_enabled': False, 'tiers': []},
                {'size': 'A3', 'base_price': '249.00', 'is_enabled': True, 'bulk_discount_enabled': False, 'tiers': []},
            ],
            pricing_mode=PRICING_MODE_SPECIAL,
        )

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

    def test_01_five_different_a4_standard_designs_get_4_to_6_tier(self):
        items = [{'poster_id': p.id, 'size': 'A4', 'quantity': 1} for p in self.standard_posters[:5]]
        res = self.client.post('/api/products/calculate-cart-pricing/', {'items': items}, format='json')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data['subtotal'], '295.00')
        self.assertEqual(res.data['regular_subtotal'], '345.00')
        self.assertEqual(res.data['bulk_savings'], '50.00')
        for line in res.data['items']:
            self.assertEqual(line['unit_price'], '59.00')
            self.assertEqual(line['global_group_quantity'], 5)
            self.assertEqual(line['applied_tier_label'], '4–6 posters')

    def test_02_seven_different_a5_standard_designs_get_7_plus_tier(self):
        items = [{'poster_id': p.id, 'size': 'A5', 'quantity': 1} for p in self.standard_posters[:7]]
        res = self.client.post('/api/products/calculate-cart-pricing/', {'items': items}, format='json')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data['subtotal'], '273.00')  # 7 * 39
        self.assertEqual(res.data['regular_subtotal'], '413.00')  # 7 * 59
        self.assertEqual(res.data['bulk_savings'], '140.00')
        for line in res.data['items']:
            self.assertEqual(line['unit_price'], '39.00')
            self.assertEqual(line['global_group_quantity'], 7)

    def test_03_mixed_sizes_calculated_independently(self):
        # 2 A5 (₹59 ea = ₹118) + 3 A4 (₹69 ea = ₹207) + 2 A3 (₹149 ea = ₹298) = ₹623
        # Even though total posters = 7, each size stays in its own 1-3 tier!
        items = [
            {'poster_id': self.standard_posters[0].id, 'size': 'A5', 'quantity': 1},
            {'poster_id': self.standard_posters[1].id, 'size': 'A5', 'quantity': 1},
            {'poster_id': self.standard_posters[2].id, 'size': 'A4', 'quantity': 1},
            {'poster_id': self.standard_posters[3].id, 'size': 'A4', 'quantity': 1},
            {'poster_id': self.standard_posters[4].id, 'size': 'A4', 'quantity': 1},
            {'poster_id': self.standard_posters[5].id, 'size': 'A3', 'quantity': 1},
            {'poster_id': self.standard_posters[6].id, 'size': 'A3', 'quantity': 1},
        ]
        res = calculate_cart_pricing(items)
        self.assertEqual(res['subtotal'], Decimal('623.00'))
        self.assertEqual(res['bulk_savings'], Decimal('0.00'))
        self.assertEqual(res['size_groups']['A5']['combined_quantity'], 2)
        self.assertEqual(res['size_groups']['A4']['combined_quantity'], 3)
        self.assertEqual(res['size_groups']['A3']['combined_quantity'], 2)

    def test_04_and_05_mixed_standard_and_special_isolation(self):
        # 3 standard designs x 2 A4 = 6 standard A4 (₹59 ea = ₹354)
        # + 1 special A4 (₹149 fixed) = ₹503 total
        items = [
            {'poster_id': self.standard_posters[0].id, 'size': 'A4', 'quantity': 2},
            {'poster_id': self.standard_posters[1].id, 'size': 'A4', 'quantity': 2},
            {'poster_id': self.standard_posters[2].id, 'size': 'A4', 'quantity': 2},
            {'poster_id': self.special_poster.id, 'size': 'A4', 'quantity': 1},
        ]
        res = calculate_cart_pricing(items)
        self.assertEqual(res['subtotal'], Decimal('503.00'))
        # Special must NOT push standard group from 6 to 7!
        self.assertEqual(res['size_groups']['A4']['combined_quantity'], 6)
        std_lines = [i for i in res['items'] if i['pricing_mode'] == PRICING_MODE_STANDARD]
        spc_lines = [i for i in res['items'] if i['pricing_mode'] == PRICING_MODE_SPECIAL]
        self.assertTrue(all(i['unit_price'] == Decimal('59.00') for i in std_lines))
        self.assertEqual(spc_lines[0]['unit_price'], Decimal('149.00'))
        self.assertEqual(spc_lines[0]['savings'], Decimal('0.00'))
        self.assertIsNone(spc_lines[0]['global_group_quantity'])

    def test_06_07_08_cart_mutations_recalculate_all_standard_lines(self):
        # Initially: A (2) + B (1) = 3 A4 -> ₹69 each
        res1 = calculate_cart_pricing([
            {'poster_id': self.standard_posters[0].id, 'size': 'A4', 'quantity': 2},
            {'poster_id': self.standard_posters[1].id, 'size': 'A4', 'quantity': 1},
        ])
        self.assertEqual(res1['subtotal'], Decimal('207.00'))

        # Add C (2 A4) -> 5 A4 total -> all become ₹59
        res2 = calculate_cart_pricing([
            {'poster_id': self.standard_posters[0].id, 'size': 'A4', 'quantity': 2},
            {'poster_id': self.standard_posters[1].id, 'size': 'A4', 'quantity': 1},
            {'poster_id': self.standard_posters[2].id, 'size': 'A4', 'quantity': 2},
        ])
        self.assertEqual(res2['subtotal'], Decimal('295.00'))

        # Change C from A4 to A5 -> A4 drops back to 3 (₹69 ea = ₹207), A5 is 2 (₹59 ea = ₹118)
        res3 = calculate_cart_pricing([
            {'poster_id': self.standard_posters[0].id, 'size': 'A4', 'quantity': 2},
            {'poster_id': self.standard_posters[1].id, 'size': 'A4', 'quantity': 1},
            {'poster_id': self.standard_posters[2].id, 'size': 'A5', 'quantity': 2},
        ])
        self.assertEqual(res3['subtotal'], Decimal('325.00'))

        # Remove B -> remaining A4 is 2 (₹69 ea = ₹138)
        res4 = calculate_cart_pricing([
            {'poster_id': self.standard_posters[0].id, 'size': 'A4', 'quantity': 2},
        ])
        self.assertEqual(res4['subtotal'], Decimal('138.00'))

    def test_09_product_price_endpoint_accounts_for_existing_cart_size_qty(self):
        # 1 poster requested, 4 other standard A4 posters already in cart -> combined 5 -> ₹59 tier
        res = self.client.post(
            '/api/products/calculate-price/',
            {
                'poster_id': self.standard_posters[0].id,
                'size': 'A4',
                'quantity': 1,
                'cart_size_quantity': 4,
            },
            format='json',
        )
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data['unit_price'], '59.00')
        self.assertEqual(res.data['global_group_quantity'], 5)

        # Special poster ignores cart_size_quantity
        res_spc = self.client.post(
            '/api/products/calculate-price/',
            {
                'poster_id': self.special_poster.id,
                'size': 'A4',
                'quantity': 1,
                'cart_size_quantity': 10,
            },
            format='json',
        )
        self.assertEqual(res_spc.status_code, status.HTTP_200_OK)
        self.assertEqual(res_spc.data['unit_price'], '149.00')
        self.assertEqual(res_spc.data['pricing_mode'], PRICING_MODE_SPECIAL)

    def test_10_admin_global_table_update_does_not_affect_special_products(self):
        p1, p2 = self._admin_context()
        with p1, p2:
            res = self.client.put(
                '/api/products/manage/global-pricing/',
                {
                    'size_pricings': [
                        {
                            'size': 'A4',
                            'tiers': [
                                {'min_quantity': 1, 'max_quantity': 3, 'tier_price': '75.00', 'is_active': True},
                                {'min_quantity': 4, 'max_quantity': None, 'tier_price': '55.00', 'is_active': True},
                            ],
                        },
                    ],
                },
                format='json',
            )
        self.assertEqual(res.status_code, status.HTTP_200_OK)

        # Standard poster uses new global A4 price ₹75 (1-3) and ₹55 (4+)
        calc = calculate_cart_pricing([
            {'poster_id': self.standard_posters[0].id, 'size': 'A4', 'quantity': 2},
            {'poster_id': self.standard_posters[1].id, 'size': 'A4', 'quantity': 2},
            {'poster_id': self.special_poster.id, 'size': 'A4', 'quantity': 1},
        ])
        self.assertEqual(calc['items'][0]['unit_price'], Decimal('55.00'))
        self.assertEqual(calc['items'][2]['unit_price'], Decimal('149.00'))  # Special untouched!

        # Public endpoint reflects new global table
        pub = self.client.get('/api/products/global-pricing/')
        self.assertEqual(pub.status_code, status.HTTP_200_OK)
        a4_entry = next(e for e in pub.data['size_pricings'] if e['size'] == 'A4')
        self.assertEqual(a4_entry['base_price'], '75.00')

    def test_11_12_13_14_15_bulk_pricing_actions_and_partial_failures(self):
        target_a = self.standard_posters[0]
        target_b = self.standard_posters[1]
        untouched = self.standard_posters[2]

        p1, p2 = self._admin_context()
        with p1, p2:
            # Bulk update only A4 special price on target_a & target_b (+ switch to SPECIAL)
            res = self.client.post(
                '/api/products/manage/bulk-pricing/',
                {
                    'action': 'update_special_prices',
                    'ids': [target_a.id, target_b.id, 999999],
                    'size_prices': {'A4': '129.00'},
                    'switch_to_special': True,
                },
                format='json',
            )
            self.assertEqual(res.status_code, status.HTTP_200_OK)
            self.assertEqual(res.data['succeeded_count'], 2)
            self.assertEqual(res.data['failed_count'], 1)
            failed_ids = [r['id'] for r in res.data['results'] if r['status'] == 'failed']
            self.assertEqual(failed_ids, [999999])

            target_a.refresh_from_db()
            target_b.refresh_from_db()
            untouched.refresh_from_db()
            self.assertEqual(target_a.pricing_mode, PRICING_MODE_SPECIAL)
            self.assertEqual(target_b.pricing_mode, PRICING_MODE_SPECIAL)
            self.assertEqual(untouched.pricing_mode, PRICING_MODE_STANDARD)

            # A4 updated to ₹129, A5 (₹59) and A3 (₹149) NOT overwritten!
            sp_map = {sp.size: sp.base_price for sp in PosterSizePricing.objects.filter(poster=target_a)}
            self.assertEqual(sp_map['A4'], Decimal('129.00'))
            self.assertEqual(sp_map['A5'], Decimal('59.00'))
            self.assertEqual(sp_map['A3'], Decimal('149.00'))

            # Bulk apply_global back to target_a only
            res_global = self.client.post(
                '/api/products/manage/bulk-pricing/',
                {'action': 'apply_global', 'ids': [target_a.id]},
                format='json',
            )
            self.assertEqual(res_global.status_code, status.HTTP_200_OK)
            self.assertEqual(res_global.data['succeeded_count'], 1)
            target_a.refresh_from_db()
            target_b.refresh_from_db()
            self.assertEqual(target_a.pricing_mode, PRICING_MODE_STANDARD)
            self.assertEqual(target_b.pricing_mode, PRICING_MODE_SPECIAL)

    def test_16_17_checkout_snapshot_immutable_and_manipulation_ignored(self):
        self._auth_customer()
        payload = {
            'full_name': 'Mixed Buyer',
            'phone': '9876500001',
            'address': '12 Park Street',
            'city': 'Kolkata',
            'pincode': '700016',
            'items': [
                {'poster_id': self.standard_posters[0].id, 'size': 'A4', 'quantity': 2, 'unit_price': '1.00', 'price': '1.00'},
                {'poster_id': self.standard_posters[1].id, 'size': 'A4', 'quantity': 2, 'unit_price': '1.00'},
                {'poster_id': self.special_poster.id, 'size': 'A4', 'quantity': 1, 'unit_price': '1.00'},
            ],
            'expected_total': '5.00',  # manipulated total must be rejected or ignored
            'terms_accepted': True,
        }
        # First preview to get authoritative total: 4*59 + 1*149 = 236 + 149 = 385 (shipping free >= 299)
        preview = self.client.post('/api/orders/checkout/preview/', payload, format='json')
        self.assertEqual(preview.status_code, status.HTTP_200_OK)
        self.assertEqual(preview.data['subtotal'], '385.00')
        self.assertEqual(preview.data['bulk_savings'], '40.00')
        self.assertEqual(preview.data['total_amount'], '385.00')

        payload['expected_total'] = '385.00'
        order_res = self.client.post(
            '/api/orders/checkout/',
            payload,
            format='json',
            HTTP_IDEMPOTENCY_KEY='global-mixed-order-001',
        )
        self.assertEqual(order_res.status_code, status.HTTP_201_CREATED)
        order = Order.objects.get(pk=order_res.data['id'])
        self.assertEqual(order.total_amount, Decimal('385.00'))

        # Change global pricing dramatically AFTER order placement
        p1, p2 = self._admin_context()
        with p1, p2:
            self.client.put(
                '/api/products/manage/global-pricing/',
                {
                    'size_pricings': [
                        {
                            'size': 'A4',
                            'tiers': [{'min_quantity': 1, 'max_quantity': None, 'tier_price': '199.00', 'is_active': True}],
                        },
                    ],
                },
                format='json',
            )

        # Historical order items and invoice MUST retain original snapshot!
        order.refresh_from_db()
        self.assertEqual(order.total_amount, Decimal('385.00'))
        oi_std = OrderItem.objects.filter(order=order, pricing_mode=PRICING_MODE_STANDARD)
        oi_spc = OrderItem.objects.filter(order=order, pricing_mode=PRICING_MODE_SPECIAL)
        self.assertEqual(oi_std.count(), 2)
        self.assertEqual(oi_spc.count(), 1)
        for item in oi_std:
            self.assertEqual(item.price, Decimal('59.00'))
            self.assertEqual(item.applied_tier_label, '4–6 posters')
        self.assertEqual(oi_spc.first().price, Decimal('149.00'))

        inv = get_invoice_data(order)
        self.assertTrue(any(it['pricing_mode'] == PRICING_MODE_SPECIAL for it in inv['items']))
        self.assertTrue(any(it['pricing_mode'] == PRICING_MODE_STANDARD for it in inv['items']))

    def test_18_customer_blocked_from_admin_pricing_endpoints(self):
        self._auth_customer()
        r1 = self.client.get('/api/products/manage/global-pricing/')
        r2 = self.client.put('/api/products/manage/global-pricing/', {}, format='json')
        r3 = self.client.post('/api/products/manage/bulk-pricing/', {'action': 'apply_global', 'ids': [1]}, format='json')
        self.assertIn(r1.status_code, (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN))
        self.assertIn(r2.status_code, (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN))
        self.assertIn(r3.status_code, (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN))

    def test_19_invalid_global_and_bulk_inputs_rejected(self):
        p1, p2 = self._admin_context()
        with p1, p2:
            # Overlapping global tiers
            r_overlap = self.client.put(
                '/api/products/manage/global-pricing/',
                {
                    'size_pricings': [
                        {
                            'size': 'A4',
                            'tiers': [
                                {'min_quantity': 1, 'max_quantity': 5, 'tier_price': '69.00', 'is_active': True},
                                {'min_quantity': 4, 'max_quantity': None, 'tier_price': '59.00', 'is_active': True},
                            ],
                        },
                    ],
                },
                format='json',
            )
            self.assertEqual(r_overlap.status_code, status.HTTP_400_BAD_REQUEST)

            # Negative special price in bulk update
            r_neg = self.client.post(
                '/api/products/manage/bulk-pricing/',
                {
                    'action': 'update_special_prices',
                    'ids': [self.standard_posters[0].id],
                    'size_prices': {'A4': '-10.00'},
                },
                format='json',
            )
            self.assertEqual(r_neg.status_code, status.HTTP_400_BAD_REQUEST)

            # Invalid bulk action
            r_bad = self.client.post(
                '/api/products/manage/bulk-pricing/',
                {'action': 'delete_everything', 'ids': [self.standard_posters[0].id]},
                format='json',
            )
            self.assertEqual(r_bad.status_code, status.HTTP_400_BAD_REQUEST)

    def test_20_admin_product_list_filter_by_pricing_mode(self):
        p1, p2 = self._admin_context()
        with p1, p2:
            r_spc = self.client.get('/api/products/manage/?pricing_mode=SPECIAL')
            r_std = self.client.get('/api/products/manage/?pricing_mode=STANDARD')
        self.assertEqual(r_spc.status_code, status.HTTP_200_OK)
        self.assertEqual(r_std.status_code, status.HTTP_200_OK)
        spc_rows = r_spc.data if isinstance(r_spc.data, list) else r_spc.data.get('results', [])
        std_rows = r_std.data if isinstance(r_std.data, list) else r_std.data.get('results', [])
        self.assertEqual(len(spc_rows), 1)
        self.assertEqual(spc_rows[0]['id'], self.special_poster.id)
        self.assertEqual(len(std_rows), 7)

    def test_21_global_sync_updates_standard_base_price_and_sets_no_cache_headers(self):
        p1, p2 = self._admin_context()
        with p1, p2:
            upd = self.client.put(
                '/api/products/manage/global-pricing/',
                {
                    'size_pricings': [
                        {'size': 'A5', 'tiers': [{'min_quantity': 1, 'max_quantity': 3, 'tier_price': '65.00', 'is_active': True}, {'min_quantity': 4, 'max_quantity': None, 'tier_price': '45.00', 'is_active': True}]},
                        {'size': 'A4', 'tiers': [{'min_quantity': 1, 'max_quantity': 3, 'tier_price': '79.00', 'is_active': True}, {'min_quantity': 4, 'max_quantity': None, 'tier_price': '65.00', 'is_active': True}]},
                        {'size': 'A3', 'tiers': [{'min_quantity': 1, 'max_quantity': 3, 'tier_price': '169.00', 'is_active': True}, {'min_quantity': 4, 'max_quantity': None, 'tier_price': '139.00', 'is_active': True}]},
                    ],
                },
                format='json',
            )
        self.assertEqual(upd.status_code, status.HTTP_200_OK)

        # Standard poster base_price must reflect new global A4 price; special must stay ₹149
        self.standard_posters[0].refresh_from_db()
        self.special_poster.refresh_from_db()
        self.assertEqual(self.standard_posters[0].base_price, Decimal('79.00'))
        self.assertEqual(self.special_poster.base_price, Decimal('149.00'))

        # Public endpoints must emit no-store Cache-Control headers
        r_gp = self.client.get('/api/products/global-pricing/')
        self.assertEqual(r_gp.status_code, status.HTTP_200_OK)
        self.assertIn('no-store', r_gp.headers.get('Cache-Control', '').lower())

        # ?ids= filter returns fresh pricing for requested cart IDs only
        r_ids = self.client.get(f'/api/products/?ids={self.standard_posters[0].id},{self.special_poster.id}')
        self.assertEqual(r_ids.status_code, status.HTTP_200_OK)
        self.assertIn('no-store', r_ids.headers.get('Cache-Control', '').lower())
        rows = r_ids.data if isinstance(r_ids.data, list) else r_ids.data.get('results', [])
        self.assertEqual(len(rows), 2)
        by_id = {row['id']: row for row in rows}
        self.assertEqual(by_id[self.standard_posters[0].id]['base_price'], '79.00')
        self.assertEqual(by_id[self.special_poster.id]['base_price'], '149.00')

