from decimal import Decimal
from io import BytesIO
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from PIL import Image
from rest_framework.test import APIClient

from apps.products.models import Poster, PosterSizePricing


def _make_img(name, color=(194, 101, 42)):
    buf = BytesIO()
    Image.new('RGB', (40, 54), color=color).save(buf, format='PNG')
    return SimpleUploadedFile(name, buf.getvalue(), content_type='image/png')


@override_settings(ALLOWED_HOSTS=['testserver', 'api.peekpage.local'])
class QuickViewPurchaseOptionsImageTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.poster_with_frame = Poster.objects.create(
            title='Framed Test Poster',
            category='Classic Cinema',
            base_price=Decimal('99.00'),
            stock=10,
            image=_make_img('unframed.png', (10, 20, 30)),
            framed_image=_make_img('framed.png', (200, 150, 50)),
            allow_framed=True,
            allow_unframed=True,
            is_active=True,
        )
        PosterSizePricing.objects.create(
            poster=self.poster_with_frame,
            size='A4',
            base_price=Decimal('99.00'),
            is_enabled=True,
        )
        self.poster_no_frame = Poster.objects.create(
            title='Unframed Only Preview Poster',
            category='Classic Cinema',
            base_price=Decimal('79.00'),
            stock=10,
            image=_make_img('only_unframed.png', (50, 60, 70)),
            allow_framed=True,
            allow_unframed=True,
            is_active=True,
        )
        PosterSizePricing.objects.create(
            poster=self.poster_no_frame,
            size='A4',
            base_price=Decimal('79.00'),
            is_enabled=True,
        )

    def test_purchase_options_returns_absolute_unframed_and_framed_urls(self):
        resp = self.client.get(
            f'/api/products/{self.poster_with_frame.id}/purchase-options/',
            HTTP_HOST='api.peekpage.local',
        )
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.data['image_url'].startswith('http://api.peekpage.local/media/'))
        self.assertTrue(resp.data['framed_image_url'].startswith('http://api.peekpage.local/media/'))
        self.assertNotEqual(resp.data['image_url'], resp.data['framed_image_url'])
        self.assertIn('/posters/framed/', resp.data['framed_image_url'])

    def test_purchase_options_missing_framed_image_returns_empty_string_not_unframed(self):
        resp = self.client.get(
            f'/api/products/{self.poster_no_frame.id}/purchase-options/',
            HTTP_HOST='api.peekpage.local',
        )
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.data['image_url'].startswith('http://api.peekpage.local/media/'))
        self.assertEqual(resp.data['framed_image_url'], '')
