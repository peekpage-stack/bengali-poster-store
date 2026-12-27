from datetime import timedelta
from decimal import Decimal
from io import BytesIO
from PIL import Image

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.orders.models import Order
from apps.products.models import (
    Collection,
    CollectionItem,
    Poster,
    PosterSizePricing,
    ProductMaterial,
)
from apps.products.pricing_profiles_service import (
    build_poster_purchase_options,
    ensure_default_profile_seeded,
    resolve_single_line_price,
)
from apps.site_content.models import Announcement, PromotionalBanner, SiteSetting


def make_img(name='img.png', color=(194, 101, 42)):
    buf = BytesIO()
    Image.new('RGB', (40, 60), color=color).save(buf, format='PNG')
    buf.seek(0)
    return SimpleUploadedFile(name, buf.read(), content_type='image/png')


class CollectionFramedAndContentTests(TestCase):
    def setUp(self):
        self.profile = ensure_default_profile_seeded()
        self.mat_default = ProductMaterial.objects.create(name='Default 250GSM Matte')
        self.mat_col = ProductMaterial.objects.create(name='Collection Cotton Rag 350GSM')
        self.poster = Poster.objects.create(
            title='Charulata Test',
            bengali_title='চারুলতা',
            description='Normal product description.',
            category='Classic Cinema',
            base_price=Decimal('69.00'),
            stock=20,
            image=make_img('normal.png'),
            framed_image=make_img('framed.png', color=(58, 48, 42)),
            pricing_profile=self.profile,
            allow_framed=True,
            allow_unframed=True,
            is_active=True,
        )
        self.poster.materials.add(self.mat_default)
        PosterSizePricing.objects.create(poster=self.poster, size='A5', base_price=Decimal('59.00'), is_enabled=True)
        PosterSizePricing.objects.create(poster=self.poster, size='A4', base_price=Decimal('69.00'), is_enabled=True)
        PosterSizePricing.objects.create(poster=self.poster, size='A3', base_price=Decimal('149.00'), is_enabled=True)

        self.customer = User.objects.create_user(
            email='colbuyer@example.com',
            phone='9876543222',
            password='StrongPassword123!',
            full_name='Collection Buyer',
        )
        self.client = APIClient()
        self.public_client = APIClient()

    def test_collection_custom_sizes_materials_description_and_checkout(self):
        col = Collection.objects.create(
            name_en='Premium Poster Collection',
            name_bn='প্রিমিয়াম কালেকশন',
            slug='premium-poster-collection',
            is_active=True,
        )
        ci = CollectionItem.objects.create(
            collection=col,
            poster=self.poster,
            custom_description='Museum-grade collector edition description.',
            custom_size_prices={
                'A5': {'is_enabled': True, 'unframed': '199.00', 'framed': '399.00', 'allow_unframed': True, 'allow_framed': True},
                'A4': {'is_enabled': True, 'unframed': '299.00', 'framed': '699.00', 'allow_unframed': True, 'allow_framed': True},
                'A3': {'is_enabled': False},
            },
        )
        ci.custom_materials.add(self.mat_col)

        # Normal product pricing & description remain unchanged
        normal_opts = build_poster_purchase_options(self.poster)
        a4_normal = next(s for s in normal_opts['sizes'] if s['size'] == 'A4')
        self.assertEqual(a4_normal['unframed_price'], '69.00')
        self.assertEqual(normal_opts['collection_description'], '')

        # Collection context returns custom description, materials, and disabled A3
        col_opts = build_poster_purchase_options(self.poster, collection_slug_or_id=col.slug)
        self.assertEqual(col_opts['collection_description'], 'Museum-grade collector edition description.')
        self.assertEqual([m['name'] for m in col_opts['collection_materials']], ['Collection Cotton Rag 350GSM'])
        size_codes = [s['size'] for s in col_opts['sizes']]
        self.assertIn('A4', size_codes)
        self.assertNotIn('A3', size_codes)

        # Checkout inside collection uses ₹699.00 for framed A4 + framed image + snapshots
        self.client.force_authenticate(self.customer)
        preview = self.client.post('/api/orders/checkout/preview/', {
            'items': [{
                'poster_id': self.poster.id,
                'size': 'A4',
                'is_framed': True,
                'collection_id': col.id,
                'quantity': 1,
            }],
        }, format='json')
        self.assertEqual(preview.status_code, 200, preview.content)
        self.assertEqual(preview.json()['items'][0]['unit_price'], '699.00')
        total = preview.json()['total_amount']

        create_resp = self.client.post(
            '/api/orders/checkout/',
            {
                'full_name': 'Collection Buyer',
                'phone': '9876543222',
                'address': '10 College Street',
                'city': 'Kolkata',
                'state': 'West Bengal',
                'pincode': '700073',
                'expected_total': total,
                'terms_accepted': True,
                'items': [{
                    'poster_id': self.poster.id,
                    'size': 'A4',
                    'is_framed': True,
                    'collection_id': col.id,
                    'quantity': 1,
                }],
            },
            format='json',
            HTTP_IDEMPOTENCY_KEY='col-idem-key-987654',
        )
        self.assertEqual(create_resp.status_code, 201, create_resp.content)
        item = Order.objects.get(pk=create_resp.json()['id']).items.first()
        self.assertEqual(item.price, Decimal('699.00'))
        self.assertEqual(item.collection_description_snapshot, 'Museum-grade collector edition description.')
        self.assertIn('Collection Cotton Rag 350GSM', item.materials_snapshot)
        self.assertIn('framed', item.selected_image_url)

    def test_framed_image_serialization_and_fallback(self):
        resp = self.public_client.get(f'/api/products/{self.poster.id}/')
        self.assertEqual(resp.status_code, 200)
        self.assertIsNotNone(resp.json()['image_url'])
        self.assertIsNotNone(resp.json()['framed_image_url'])
        self.assertNotEqual(resp.json()['image_url'], resp.json()['framed_image_url'])

        # Poster without framed_image falls back to normal image on resolve
        no_frame_poster = Poster.objects.create(
            title='Fallback Poster',
            category='Classic Cinema',
            base_price=Decimal('69.00'),
            stock=5,
            image=make_img('only_normal.png'),
            pricing_profile=self.profile,
            is_active=True,
        )
        PosterSizePricing.objects.create(poster=no_frame_poster, size='A4', base_price=Decimal('69.00'), is_enabled=True)
        resolved = resolve_single_line_price(no_frame_poster, size='A4', is_framed=True)
        self.assertEqual(resolved['selected_image_url'], no_frame_poster.image.url)

    def test_announcements_snippets_and_maintenance_notices(self):
        now = timezone.now()
        SiteSetting.objects.create(name='announcement_note', value='Legacy snippet announcement live!')
        Announcement.objects.create(
            title='Scheduled Maintenance',
            content='PeekPage will undergo brief maintenance.',
            announcement_type='MAINTENANCE',
            display_location='MAINTENANCE_BANNER',
            is_active=True,
            priority=10,
            scheduled_window_text='Sun 2:00 AM – 3:00 AM IST',
        )
        Announcement.objects.create(
            title='Expired Notice',
            content='Should not display.',
            is_active=True,
            end_at=now - timedelta(hours=1),
        )
        Announcement.objects.create(
            title='Inactive Notice',
            content='Hidden.',
            is_active=False,
        )

        resp = self.public_client.get('/api/site-content/announcements/')
        self.assertEqual(resp.status_code, 200)
        titles = [a['title'] for a in resp.json()['announcements']]
        self.assertIn('Scheduled Maintenance', titles)
        self.assertNotIn('Expired Notice', titles)
        self.assertNotIn('Inactive Notice', titles)
        snippet_vals = [s['content'] for s in resp.json()['snippets']]
        self.assertIn('Legacy snippet announcement live!', snippet_vals)

    def test_promotional_banners_timer_expiry_and_priority(self):
        now = timezone.now()
        PromotionalBanner.objects.create(
            promo_text='LOW PRIORITY OFFER',
            display_location='TOP_BAR',
            is_active=True,
            priority=1,
        )
        PromotionalBanner.objects.create(
            promo_text='HIGH PRIORITY FLASH SALE',
            display_location='TOP_BAR',
            is_active=True,
            priority=50,
            timer_enabled=True,
            expires_at=now + timedelta(hours=4),
            hide_when_expired=True,
        )
        PromotionalBanner.objects.create(
            promo_text='EXPIRED OFFER',
            display_location='TOP_BAR',
            is_active=True,
            priority=100,
            timer_enabled=True,
            expires_at=now - timedelta(minutes=5),
            hide_when_expired=True,
        )

        resp = self.public_client.get('/api/site-content/promotional-banners/?location=TOP_BAR')
        self.assertEqual(resp.status_code, 200)
        texts = [b['promo_text'] for b in resp.json()['banners']]
        self.assertEqual(texts, ['HIGH PRIORITY FLASH SALE', 'LOW PRIORITY OFFER'])
        self.assertNotIn('EXPIRED OFFER', texts)
        self.assertIn('server_time', resp.json())
