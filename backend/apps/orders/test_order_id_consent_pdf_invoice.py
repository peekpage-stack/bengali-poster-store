"""
Comprehensive Tests for:
1. Unique, immutable public Order ID generation (PP-YYYY-NNNNNN) + lookup by order_number.
2. Mandatory Purchase Consent exact wording snapshot + immutability.
3. Server-validated database Coupon validation & billing breakdown (product_subtotal + bundle_subtotal).
4. Non-GST ReportLab PDF invoice generation (multi-page, bundle details, historical price preservation, exact seller info).
5. Invoice ownership security (IDOR protection — 404 for another customer).
"""

import io
from datetime import timedelta
from decimal import Decimal

from PIL import Image
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.orders.models import EXACT_PURCHASE_CONSENT_TEXT, Order, OrderTermsAcceptance
from apps.orders.services.documents import get_invoice_data
from apps.orders.services.pdf_invoice import generate_invoice_pdf_bytes
from apps.products.models import Collection, CollectionItem, Poster
from apps.promotions.models import Coupon
from apps.site_content.models import StoreSettings


def _img(name='p.png', color='crimson'):
    buf = io.BytesIO()
    Image.new('RGB', (80, 120), color).save(buf, format='PNG')
    return SimpleUploadedFile(name, buf.getvalue(), content_type='image/png')


class OrderIdConsentCouponInvoiceTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.user_a = User.objects.create_user(
            email='alice_inv@example.com',
            phone='9876500001',
            password='StrongPassword123!',
            full_name='Alice Customer',
        )
        self.user_b = User.objects.create_user(
            email='bob_inv@example.com',
            phone='9876500002',
            password='StrongPassword123!',
            full_name='Bob Customer',
        )
        store = StoreSettings.get_solo()
        store.default_shipping_charge = Decimal('69.00')
        store.free_shipping_threshold = Decimal('0.00')
        store.save()

        self.p1 = Poster.objects.create(
            title='Vintage Tram Poster',
            bengali_title='পুরনো ট্রাম',
            base_price=Decimal('200.00'),
            stock=50,
            image=_img('tram.png'),
            is_active=True,
            pricing_mode='SPECIAL',
        )
        self.p2 = Poster.objects.create(
            title='Coffee House Print',
            bengali_title='কফি হাউস',
            base_price=Decimal('300.00'),
            stock=50,
            image=_img('coffee.png', 'brown'),
            is_active=True,
            pricing_mode='SPECIAL',
        )
        self.bundle = Collection.objects.create(
            name_en='Kolkata Heritage Bundle',
            name_bn='কলকাতা হেরিটেজ বান্ডেল',
            slug='kolkata-heritage-bundle',
            is_active=True,
            is_bundle=True,
            bundle_price=Decimal('420.00'),
            allow_unframed=True,
            allow_framed=False,
        )
        CollectionItem.objects.create(collection=self.bundle, poster=self.p1, display_order=0)
        CollectionItem.objects.create(collection=self.bundle, poster=self.p2, display_order=1)

        now = timezone.now()
        self.valid_coupon = Coupon.objects.create(
            code='ARTFEST50',
            discount_type='FIXED',
            discount_value=Decimal('50.00'),
            min_order_amount=Decimal('300.00'),
            start_date=now - timedelta(days=1),
            expiry_date=now + timedelta(days=7),
            is_active=True,
        )
        self.expired_coupon = Coupon.objects.create(
            code='OLDEXPIRED',
            discount_type='PERCENTAGE',
            discount_value=Decimal('20.00'),
            min_order_amount=Decimal('0.00'),
            start_date=now - timedelta(days=10),
            expiry_date=now - timedelta(days=1),
            is_active=True,
        )

    def _place_order(self, client, items, key, coupon_code='', terms_accepted=True):
        preview = client.post('/api/orders/checkout/preview/', {
            'items': items,
            'coupon_code': coupon_code,
        }, format='json')
        if preview.status_code != 200:
            return preview, None
        res = client.post('/api/orders/checkout/', {
            'full_name': 'Alice Customer',
            'phone': '9876500001',
            'address': 'Grand Trunk Road, Rishra',
            'city': 'Rishra',
            'state': 'West Bengal',
            'pincode': '712248',
            'coupon_code': coupon_code,
            'expected_total': preview.data['total_amount'],
            'terms_accepted': terms_accepted,
            'items': items,
        }, format='json', HTTP_IDEMPOTENCY_KEY=key)
        return preview, res

    def test_unique_immutable_order_numbers_and_exact_consent_snapshot(self):
        client = APIClient()
        client.force_authenticate(user=self.user_a)

        items = [{'poster_id': self.p1.id, 'size': 'A4', 'frame_type': 'None', 'mat_type': 'none', 'quantity': 1}]
        _, r1 = self._place_order(client, items, 'ord-seq-0001')
        _, r2 = self._place_order(client, items, 'ord-seq-0002')
        self.assertEqual(r1.status_code, 201)
        self.assertEqual(r2.status_code, 201)

        num1 = r1.data['order_number']
        num2 = r2.data['order_number']
        self.assertRegex(num1, r'^PP-\d{4}-\d{6}$')
        self.assertRegex(num2, r'^PP-\d{4}-\d{6}$')
        self.assertNotEqual(num1, num2)

        # Immutable order_number guard
        order1 = Order.objects.get(pk=r1.data['id'])
        order1.order_number = 'PP-TAMPERED'
        order1.save()
        order1.refresh_from_db()
        self.assertEqual(order1.order_number, num1)

        # Exact purchase consent wording saved & immutable
        consent = order1.terms_acceptance
        self.assertTrue(consent.purchase_consent_accepted)
        self.assertEqual(consent.consent_text, EXACT_PURCHASE_CONSENT_TEXT)
        consent.consent_text = 'Altered text'
        with self.assertRaises(ValidationError):
            consent.save()

        # Fetch order by public order_number
        detail = client.get(f'/api/orders/my-orders/{num1}/')
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.data['order_number'], num1)

    def test_coupon_validation_and_billing_breakdown_with_bundle(self):
        client = APIClient()
        client.force_authenticate(user=self.user_a)

        items = [
            {'poster_id': self.p1.id, 'size': 'A4', 'frame_type': 'None', 'mat_type': 'none', 'quantity': 1},
            {'bundle_collection_id': self.bundle.id, 'is_bundle': True, 'size': 'A4', 'is_framed': False, 'frame_type': 'None', 'mat_type': 'none', 'quantity': 1},
        ]

        # Min order amount check (before customer consumes per-customer limit)
        small_item = [{'poster_id': self.p1.id, 'size': 'A4', 'frame_type': 'None', 'mat_type': 'none', 'quantity': 1}]
        p_min, _ = self._place_order(client, small_item, 'coup-min-0001', coupon_code='ARTFEST50')
        self.assertEqual(p_min.status_code, 400)
        self.assertEqual(p_min.data['code'], 'coupon_min_amount')

        # Expired coupon rejected
        p_exp, _ = self._place_order(client, items, 'coup-exp-0001', coupon_code='OLDEXPIRED')
        self.assertEqual(p_exp.status_code, 400)
        self.assertEqual(p_exp.data['code'], 'coupon_expired')

        # Valid DB coupon
        p_ok, r_ok = self._place_order(client, items, 'coup-ok-0001', coupon_code='ARTFEST50')
        self.assertEqual(p_ok.status_code, 200)
        self.assertEqual(p_ok.data['product_subtotal'], '200.00')
        self.assertEqual(p_ok.data['bundle_subtotal'], '420.00')
        self.assertEqual(p_ok.data['discount'], '50.00')
        self.assertEqual(p_ok.data['shipping_charge'], '69.00')
        self.assertEqual(p_ok.data['total_amount'], '639.00')  # 200 + 420 - 50 + 69
        self.assertEqual(r_ok.status_code, 201)

        # Reusing same coupon hits per-customer limit
        p_limit, _ = self._place_order(client, items, 'coup-lim-0001', coupon_code='ARTFEST50')
        self.assertEqual(p_limit.status_code, 400)
        self.assertEqual(p_limit.data['code'], 'coupon_customer_limit_reached')

    def test_pdf_invoice_generation_ownership_and_snapshot_integrity(self):
        client_a = APIClient()
        client_a.force_authenticate(user=self.user_a)

        items = [
            {'poster_id': self.p1.id, 'size': 'A4', 'frame_type': 'None', 'mat_type': 'none', 'quantity': 1},
            {'bundle_collection_id': self.bundle.id, 'is_bundle': True, 'size': 'A4', 'is_framed': False, 'frame_type': 'None', 'mat_type': 'none', 'quantity': 1},
        ]
        _, res = self._place_order(client_a, items, 'inv-pdf-0001', coupon_code='ARTFEST50')
        self.assertEqual(res.status_code, 201)
        order_num = res.data['order_number']
        order_pk = res.data['id']

        # Change current product price — historical invoice MUST keep original price!
        self.p1.base_price = Decimal('999.00')
        self.p1.save()

        pdf_res = client_a.get(f'/api/orders/my-orders/{order_num}/invoice/?format=pdf')
        self.assertEqual(pdf_res.status_code, 200)
        self.assertEqual(pdf_res['Content-Type'], 'application/pdf')
        self.assertIn(f'PeekPage_Invoice_{order_num}.pdf', pdf_res['Content-Disposition'])
        self.assertTrue(pdf_res.content.startswith(b'%PDF-'))

        # Verify JSON invoice data preserves exact historical total, non-GST seller details & immutable invoice_number
        inv_json = client_a.get(f'/api/orders/my-orders/{order_num}/invoice/').data
        self.assertFalse(inv_json['is_gst_invoice'])
        self.assertEqual(inv_json['seller']['address'], 'Grand Trunk Road, Rishra 712248, West Bengal, India')
        self.assertEqual(inv_json['seller']['support_email'], 'peekpagewebsite@gmail.com')
        self.assertEqual(inv_json['seller']['gstin'], '')
        self.assertEqual(inv_json['financials']['grand_total'], 639.0)
        first_inv_no = inv_json['invoice_number']

        inv_json_2 = client_a.get(f'/api/orders/my-orders/{order_num}/invoice/').data
        self.assertEqual(inv_json_2['invoice_number'], first_inv_no)

        # Customer B MUST be denied (404) by both pk and order_number
        client_b = APIClient()
        client_b.force_authenticate(user=self.user_b)
        self.assertEqual(client_b.get(f'/api/orders/my-orders/{order_pk}/invoice/?format=pdf').status_code, 404)
        self.assertEqual(client_b.get(f'/api/orders/my-orders/{order_num}/invoice/?format=pdf').status_code, 404)

        # Multi-page PDF stress test (25 items)
        order = Order.objects.get(pk=order_pk)
        data = get_invoice_data(order)
        data['items'] = [
            {**data['items'][0], 'title': f'Extended Archival Bengali Poster Item Number {i} With A Very Long Title To Verify Proper Wrapping'}
            for i in range(25)
        ]
        multi_pdf = generate_invoice_pdf_bytes(data)
        self.assertTrue(multi_pdf.startswith(b'%PDF-'))
        self.assertGreater(len(multi_pdf), 3000)
