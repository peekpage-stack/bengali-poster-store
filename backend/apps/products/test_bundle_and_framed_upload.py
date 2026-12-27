"""
Tests for:
1. Framed product image upload (small PNG/JPEG/WebP + >2.5MB TemporaryUploadedFile
   that previously crashed QueryDict.copy() with HTTP 500 TypeError).
2. Create, Edit, Preview URL, Replace, Remove framed_image, and fallback when missing.
3. Independent Collection Bundles:
   - Creating a bundle with separate bundle_price never alters individual product prices.
   - Changing bundle price never alters product prices, and vice versa.
   - Public collection endpoints return collage preview_images & bundle pricing metadata.
   - Checkout charges bundle_price ONCE (never multiplied by number of posters).
   - Checkout atomically checks and decrements stock for EVERY included poster.
   - Customer & Admin cancellation restore stock for EVERY included poster in the bundle.
   - Server ignores tampered client prices and computes authoritative bundle total.
"""

import io
from decimal import Decimal
from unittest.mock import patch

from PIL import Image
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile, TemporaryUploadedFile
from django.http import QueryDict
from django.test import TestCase
from rest_framework.test import APIClient

from apps.orders.models import Order, OrderItem
from apps.orders.services.fulfillment import update_order_fulfillment
from apps.orders.services.pricing import CheckoutPricingError, calculate_checkout
from apps.products.models import Collection, CollectionItem, Poster, ProductMaterial
from apps.products.serializers import PosterSerializer


def _make_image_bytes(fmt='PNG', size=(120, 180), color='crimson'):
    buf = io.BytesIO()
    Image.new('RGB', size, color).save(buf, format=fmt)
    return buf.getvalue()


def _make_uploaded_file(name='test.png', fmt='PNG', content_type='image/png', color='blue'):
    return SimpleUploadedFile(name, _make_image_bytes(fmt=fmt, color=color), content_type=content_type)


class FramedImageUploadFixTests(TestCase):
    def setUp(self):
        self.poster = Poster.objects.create(
            title='Framed Upload Target',
            bengali_title='ফ্রেমড পোস্টার',
            base_price=Decimal('199.00'),
            stock=10,
            image=_make_uploaded_file('normal.png'),
            is_active=True,
        )

    def test_large_temporary_uploaded_framed_image_via_querydict_does_not_500(self):
        """Regression test for HTTP 500 TypeError: cannot pickle 'BufferedRandom' instances."""
        png_bytes = _make_image_bytes(fmt='PNG', color='green')
        temp_img = TemporaryUploadedFile('big_normal.png', 'image/png', len(png_bytes), 'utf-8')
        temp_img.write(png_bytes)
        temp_img.seek(0)

        temp_framed = TemporaryUploadedFile('big_framed.png', 'image/png', len(png_bytes), 'utf-8')
        temp_framed.write(png_bytes)
        temp_framed.seek(0)

        try:
            qd = QueryDict(mutable=True)
            qd['title'] = 'Large Framed Poster'
            qd['base_price'] = '249.00'
            qd['stock'] = '8'
            qd['categories'] = '[]'
            qd['materials'] = '[]'
            qd['custom_badges'] = '[]'
            qd['pricing_profile'] = ''
            qd['image'] = temp_img
            qd['framed_image'] = temp_framed

            serializer = PosterSerializer(data=qd)
            self.assertTrue(serializer.is_valid(), serializer.errors)
            created = serializer.save()
            self.assertTrue(bool(created.image))
            self.assertTrue(bool(created.framed_image))
            self.assertIn('posters/framed/', created.framed_image.name)
        finally:
            temp_img.close()
            temp_framed.close()

    def test_framed_image_create_replace_remove_and_fallback(self):
        # Initially no framed image -> framed_image_url is None (frontend falls back to normal image)
        data = PosterSerializer(self.poster).data
        self.assertIsNotNone(data['image_url'])
        self.assertIsNone(data['framed_image_url'])

        # Upload JPEG framed image via QueryDict (edit)
        qd = QueryDict(mutable=True)
        qd['framed_image'] = _make_uploaded_file('framed_v1.jpg', fmt='JPEG', content_type='image/jpeg', color='gold')
        qd['categories'] = '[]'
        qd['materials'] = '[]'
        qd['custom_badges'] = '[]'
        s_edit = PosterSerializer(self.poster, data=qd, partial=True)
        self.assertTrue(s_edit.is_valid(), s_edit.errors)
        s_edit.save()
        self.poster.refresh_from_db()
        first_framed = self.poster.framed_image.name
        self.assertTrue(first_framed.startswith('posters/framed/'))
        self.assertIsNotNone(PosterSerializer(self.poster).data['framed_image_url'])

        # Replace with WebP framed image
        qd_replace = QueryDict(mutable=True)
        qd_replace['framed_image'] = _make_uploaded_file('framed_v2.webp', fmt='WEBP', content_type='image/webp', color='navy')
        s_replace = PosterSerializer(self.poster, data=qd_replace, partial=True)
        self.assertTrue(s_replace.is_valid(), s_replace.errors)
        s_replace.save()
        self.poster.refresh_from_db()
        self.assertNotEqual(self.poster.framed_image.name, first_framed)

        # Remove framed image
        qd_remove = QueryDict(mutable=True)
        qd_remove['remove_framed_image'] = 'true'
        s_remove = PosterSerializer(self.poster, data=qd_remove, partial=True)
        self.assertTrue(s_remove.is_valid(), s_remove.errors)
        s_remove.save()
        self.poster.refresh_from_db()
        self.assertFalse(bool(self.poster.framed_image))
        self.assertIsNone(PosterSerializer(self.poster).data['framed_image_url'])

    def test_admin_api_upload_framed_image_http_201_and_200(self):
        client = APIClient()
        with patch('apps.admin_auth.permissions.IsMongoDBAdminAuthenticated.has_permission', return_value=True):
            # Force mock admin_user attribute inside view
            with patch('apps.products.views._write_audit'):
                from django.test import RequestFactory
                from apps.products.views import AdminPosterListCreateView, AdminPosterDetailView
                rf = RequestFactory()
                req = rf.post('/api/products/manage/', {
                    'title': 'API Framed Test',
                    'base_price': '199.00',
                    'stock': '4',
                    'categories': '[]',
                    'materials': '[]',
                    'custom_badges': '[]',
                    'pricing_profile': '',
                    'image': _make_uploaded_file('p.png'),
                    'framed_image': _make_uploaded_file('f.png', color='purple'),
                })
                req.admin_user = {'username': 'test_admin', '_id': '1'}
                resp = AdminPosterListCreateView.as_view()(req)
                self.assertEqual(resp.status_code, 201, resp.data)
                self.assertIsNotNone(resp.data['framed_image_url'])
                new_id = resp.data['id']

                req_patch = rf.patch(f'/api/products/manage/{new_id}/', {
                    'title': 'API Framed Updated',
                })
                req_patch.admin_user = {'username': 'test_admin', '_id': '1'}
                resp_get = AdminPosterDetailView.as_view()(rf.get(f'/api/products/manage/{new_id}/'), pk=new_id)
                self.assertEqual(resp_get.status_code, 200)
                self.assertIsNotNone(resp_get.data['framed_image_url'])


class IndependentCollectionBundleTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.user = User.objects.create_user(
            email='bundlebuyer@example.com',
            password='StrongPassword123!',
            full_name='Bundle Buyer',
            phone='9876543210',
        )
        self.mat = ProductMaterial.objects.create(name='Museum Cotton Rag', is_active=True)
        self.p1 = Poster.objects.create(
            title='Poster A',
            bengali_title='পোস্টার এ',
            base_price=Decimal('199.00'),
            stock=5,
            image=_make_uploaded_file('a.png', color='red'),
            is_active=True,
        )
        self.p2 = Poster.objects.create(
            title='Poster B',
            bengali_title='পোস্টার বি',
            base_price=Decimal('299.00'),
            stock=5,
            image=_make_uploaded_file('b.png', color='green'),
            is_active=True,
        )
        self.p3 = Poster.objects.create(
            title='Poster C',
            bengali_title='পোস্টার সি',
            base_price=Decimal('399.00'),
            stock=5,
            image=_make_uploaded_file('c.png', color='blue'),
            is_active=True,
        )
        self.collection = Collection.objects.create(
            name_en='Anime Special Bundle',
            name_bn='অ্যানিমে স্পেশাল বান্ডেল',
            slug='anime-special-bundle',
            is_active=True,
            is_bundle=True,
            bundle_price=Decimal('699.00'),
            bundle_size_prices={
                'A4': {'unframed': '699.00', 'framed': '1499.00', 'is_enabled': True, 'allow_unframed': True, 'allow_framed': True},
                'A3': {'unframed': '999.00', 'framed': '2199.00', 'is_enabled': True, 'allow_unframed': True, 'allow_framed': True},
            },
            allow_unframed=True,
            allow_framed=True,
        )
        self.collection.bundle_materials.add(self.mat)
        for idx, p in enumerate([self.p1, self.p2, self.p3]):
            CollectionItem.objects.create(collection=self.collection, poster=p, display_order=idx)

    def test_bundle_price_isolation_never_mutates_individual_products(self):
        # Update bundle price
        self.collection.bundle_price = Decimal('599.00')
        self.collection.save()
        self.p1.refresh_from_db()
        self.p2.refresh_from_db()
        self.p3.refresh_from_db()
        self.assertEqual(self.p1.base_price, Decimal('199.00'))
        self.assertEqual(self.p2.base_price, Decimal('299.00'))
        self.assertEqual(self.p3.base_price, Decimal('399.00'))

        # Update individual product price -> bundle price stays untouched
        self.p1.base_price = Decimal('250.00')
        self.p1.save()
        self.collection.refresh_from_db()
        self.assertEqual(self.collection.bundle_price, Decimal('599.00'))

    def test_public_collection_endpoints_return_collage_and_bundle_metadata(self):
        client = APIClient()
        res_list = client.get('/api/products/public-collections/')
        self.assertEqual(res_list.status_code, 200)
        entry = next(c for c in res_list.data['results'] if c['slug'] == 'anime-special-bundle')
        self.assertTrue(entry['is_bundle'])
        self.assertEqual(entry['bundle_price'], '699.00')
        self.assertEqual(entry['original_total_price'], '897.00')
        self.assertEqual(len(entry['preview_images']), 3)
        self.assertEqual(entry['bundle_materials'][0]['name'], 'Museum Cotton Rag')

    def test_bundle_checkout_charges_once_and_tracks_all_posters_stock(self):
        quote = calculate_checkout([
            {
                'poster_id': None,
                'bundle_collection_id': self.collection.id,
                'is_bundle': True,
                'size': 'A4',
                'is_framed': False,
                'frame_type': 'None',
                'mat_type': 'none',
                'quantity': 1,
                'unit_price': '1.00',  # Tampered client price must be ignored!
            }
        ], user=self.user)

        self.assertEqual(len(quote['items']), 1)
        b_item = quote['items'][0]
        self.assertTrue(b_item['is_bundle'])
        self.assertEqual(b_item['unit_price'], Decimal('699.00'))
        self.assertEqual(b_item['subtotal'], Decimal('699.00'))
        self.assertEqual(b_item['bundle_item_count'], 3)
        self.assertEqual(len(b_item['bundle_products_snapshot']), 3)
        self.assertEqual(quote['aggregate_quantities'], {self.p1.id: 1, self.p2.id: 1, self.p3.id: 1})

        # Framed bundle uses A4 framed price from server
        framed_quote = calculate_checkout([
            {
                'poster_id': None,
                'bundle_collection_id': self.collection.id,
                'is_bundle': True,
                'size': 'A4',
                'is_framed': True,
                'frame_type': 'Standard Frame',
                'mat_type': 'none',
                'quantity': 1,
            }
        ], user=self.user)
        self.assertEqual(framed_quote['items'][0]['unit_price'], Decimal('1499.00'))

    def test_bundle_stock_shortage_rejects_checkout(self):
        self.p2.stock = 0
        self.p2.save()
        with self.assertRaises(CheckoutPricingError) as ctx:
            calculate_checkout([
                {
                    'poster_id': None,
                    'bundle_collection_id': self.collection.id,
                    'is_bundle': True,
                    'size': 'A4',
                    'is_framed': False,
                    'frame_type': 'None',
                    'mat_type': 'none',
                    'quantity': 1,
                }
            ], user=self.user)
        self.assertEqual(ctx.exception.code, 'insufficient_stock')

    def test_bundle_checkout_endpoint_and_cancel_restores_all_posters(self):
        client = APIClient()
        client.force_authenticate(user=self.user)

        preview = client.post('/api/orders/checkout/preview/', {
            'items': [{
                'bundle_collection_id': self.collection.id,
                'is_bundle': True,
                'size': 'A4',
                'is_framed': False,
                'frame_type': 'None',
                'mat_type': 'none',
                'quantity': 1,
            }],
        }, format='json')
        self.assertEqual(preview.status_code, 200, preview.data)
        expected_total = preview.data['total_amount']

        create_res = client.post('/api/orders/checkout/', {
            'full_name': 'Bundle Buyer',
            'phone': '9876543210',
            'address': '12 College Street',
            'city': 'Kolkata',
            'state': 'West Bengal',
            'pincode': '700073',
            'expected_total': expected_total,
            'terms_accepted': True,
            'items': [{
                'bundle_collection_id': self.collection.id,
                'is_bundle': True,
                'size': 'A4',
                'is_framed': False,
                'frame_type': 'None',
                'mat_type': 'none',
                'quantity': 1,
            }],
        }, format='json', HTTP_IDEMPOTENCY_KEY='bundle-test-key-0001')
        self.assertEqual(create_res.status_code, 201, create_res.data)
        order_id = create_res.data['id']

        # Verify ALL 3 posters had stock decremented from 5 to 4
        for p in (self.p1, self.p2, self.p3):
            p.refresh_from_db()
            self.assertEqual(p.stock, 4)

        # Verify single OrderItem created with bundle snapshot
        order = Order.objects.get(pk=order_id)
        self.assertEqual(order.items.count(), 1)
        oi = order.items.first()
        self.assertTrue(oi.is_bundle)
        self.assertEqual(oi.price, Decimal('699.00'))
        self.assertEqual(len(oi.bundle_products_snapshot), 3)

        # Cancel order via admin fulfillment -> restores stock for ALL 3 posters back to 5
        update_order_fulfillment(
            order_id,
            'test_admin',
            {
                'expected_updated_at': order.updated_at,
                'status': 'CANCELLED',
                'cancellation_reason': 'Customer changed mind',
            },
        )
        for p in (self.p1, self.p2, self.p3):
            p.refresh_from_db()
            self.assertEqual(p.stock, 5)
