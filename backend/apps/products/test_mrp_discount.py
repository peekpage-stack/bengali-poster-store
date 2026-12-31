"""
Mandatory Exact MRP Discount Calculation Test Suite
---------------------------------------------------
Verifies EVERY required edge case using Django Decimal ROUND_HALF_UP arithmetic
and confirms consistency across PosterSerializer, MerchandiseProductPublicSerializer,
and UnifiedProductListView normalization.
"""

from decimal import Decimal
from django.test import SimpleTestCase, TestCase

from apps.merchandise.models import MerchandiseCategory, MerchandiseProduct
from apps.merchandise.serializers import MerchandiseProductPublicSerializer
from apps.merchandise.unified_views import _normalize_merchandise, _normalize_poster
from apps.products.models import Poster
from apps.products.serializers import PosterSerializer
from utils.discount import calculate_mrp_discount


class MandatoryMrpDiscountFormulaTests(SimpleTestCase):
    def test_mandatory_table_cases(self):
        cases = [
            # (mrp, selling, allow_free, exp_has, exp_amt, exp_pct, exp_invalid)
            ('999.00', '80.00', True, True, Decimal('919.00'), 92, False),
            ('999.00', '499.00', True, True, Decimal('500.00'), 50, False),
            ('500.00', '400.00', True, True, Decimal('100.00'), 20, False),
            ('299.00', '299.00', True, False, Decimal('0.00'), 0, False),
            ('999.00', '0.00', True, True, Decimal('999.00'), 100, False),
            ('999.00', '0.00', False, False, Decimal('0.00'), 0, False),
            ('0.00', '0.00', True, False, Decimal('0.00'), 0, False),
            ('999.00', '1099.00', True, False, Decimal('0.00'), 0, True),
            (None, '199.00', True, False, Decimal('0.00'), 0, False),
            ('0.00', '199.00', True, False, Decimal('0.00'), 0, False),
        ]
        for mrp, sell, allow_free, exp_has, exp_amt, exp_pct, exp_inv in cases:
            with self.subTest(mrp=mrp, sell=sell, allow_free=allow_free):
                res = calculate_mrp_discount(mrp, sell, allow_free=allow_free)
                self.assertEqual(res['has_discount'], exp_has)
                self.assertEqual(res['discount_amount'], exp_amt)
                self.assertEqual(res['discount_percentage'], exp_pct)
                self.assertEqual(res['is_invalid_pricing'], exp_inv)

    def test_exact_999_vs_80_percentage_precision(self):
        res = calculate_mrp_discount(Decimal('999.00'), Decimal('80.00'))
        self.assertEqual(res['discount_amount'], Decimal('919.00'))
        self.assertEqual(res['discount_percentage_exact'], Decimal('91.9920'))
        self.assertEqual(res['discount_percentage'], 92)
        self.assertTrue(res['has_discount'])
        self.assertFalse(res['is_invalid_pricing'])

    def test_unified_normalizers_flag_invalid_and_match_92_off(self):
        p_ok = _normalize_poster({'id': 1, 'title': 'P', 'mrp': '999.00', 'starting_price': '80.00', 'base_price': '80.00', 'stock': 5})
        self.assertEqual(p_ok['discount_percentage'], 92)
        self.assertEqual(p_ok['discount_amount'], 919.0)
        self.assertFalse(p_ok['pricing_invalid'])

        p_inv = _normalize_poster({'id': 2, 'title': 'P2', 'mrp': '999.00', 'starting_price': '1099.00', 'base_price': '1099.00', 'stock': 5})
        self.assertEqual(p_inv['discount_percentage'], 0)
        self.assertEqual(p_inv['discount_amount'], 0.0)
        self.assertTrue(p_inv['pricing_invalid'])

        m_ok = _normalize_merchandise({'id': 3, 'title': 'M', 'original_price': '999.00', 'selling_price': '80.00', 'effective_stock': 5})
        self.assertEqual(m_ok['discount_percentage'], 92)
        self.assertEqual(m_ok['discount_amount'], 919.0)
        self.assertFalse(m_ok['pricing_invalid'])

        m_free = _normalize_merchandise({'id': 4, 'title': 'MF', 'original_price': '999.00', 'selling_price': '0.00', 'effective_stock': 5})
        self.assertEqual(m_free['discount_percentage'], 100)
        self.assertEqual(m_free['discount_amount'], 999.0)


class SerializerMrpDiscountTests(TestCase):
    def test_poster_and_merch_serializers_use_decimal_discount(self):
        poster = Poster.objects.create(title='Exact 92', mrp=Decimal('999.00'), base_price=Decimal('80.00'), stock=10)
        self.assertEqual(PosterSerializer(poster).data['discount_pct'], 92)

        poster_inv = Poster.objects.create(title='Inv', mrp=Decimal('999.00'), base_price=Decimal('1099.00'), stock=10)
        self.assertIsNone(PosterSerializer(poster_inv).data['discount_pct'])

        cat = MerchandiseCategory.objects.create(name='Test', slug='test-disc')
        merch = MerchandiseProduct.objects.create(
            title='Merch 92', slug='merch-92', sku='M92', category=cat,
            original_price=Decimal('999.00'), selling_price=Decimal('80.00'), stock_quantity=5,
        )
        self.assertEqual(MerchandiseProductPublicSerializer(merch).data['discount_pct'], 92)

        # Merch equal MRP -> None (no badge)
        merch_eq = MerchandiseProduct.objects.create(
            title='Merch Equal', slug='merch-eq', sku='MEQ', category=cat,
            original_price=Decimal('299.00'), selling_price=Decimal('299.00'), stock_quantity=5,
        )
        self.assertIsNone(MerchandiseProductPublicSerializer(merch_eq).data['discount_pct'])

        # Merch invalid pricing (selling > MRP) -> None (never negative discount!)
        merch_inv = MerchandiseProduct.objects.create(
            title='Merch Inv', slug='merch-inv', sku='MINV', category=cat,
            original_price=Decimal('999.00'), selling_price=Decimal('1099.00'), stock_quantity=5,
        )
        self.assertIsNone(MerchandiseProductPublicSerializer(merch_inv).data['discount_pct'])
