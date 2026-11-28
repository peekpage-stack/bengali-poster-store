from io import BytesIO

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase, override_settings
from PIL import Image

from apps.products.models import Poster, poster_image_upload_to
from apps.products.serializers import PosterSerializer


def image_upload(*, image_format='PNG', size=(2, 2), name='poster.png'):
    output = BytesIO()
    Image.new('RGB', size, color=(20, 40, 60)).save(output, format=image_format)
    return SimpleUploadedFile(
        name,
        output.getvalue(),
        content_type='image/png',
    )


class PosterUploadValidationTests(SimpleTestCase):
    def serializer(self, upload):
        return PosterSerializer(data={
            'title': 'পরীক্ষার পোস্টার',
            'base_price': '100.00',
            'stock': 2,
            'image': upload,
        })

    def test_accepts_valid_supported_image_content(self):
        serializer = self.serializer(image_upload())

        self.assertTrue(serializer.is_valid(), serializer.errors)

    def test_rejects_image_above_configured_byte_limit(self):
        with override_settings(MAX_PRODUCT_IMAGE_BYTES=32):
            serializer = self.serializer(image_upload())
            self.assertFalse(serializer.is_valid())
            self.assertIn('image', serializer.errors)

    def test_rejects_image_above_configured_pixel_limit(self):
        with override_settings(MAX_PRODUCT_IMAGE_PIXELS=3):
            serializer = self.serializer(image_upload(size=(2, 2)))
            self.assertFalse(serializer.is_valid())
            self.assertIn('image', serializer.errors)

    def test_rejects_malformed_image_even_when_extension_is_allowed(self):
        serializer = self.serializer(SimpleUploadedFile(
            'looks-like-image.jpg',
            b'not an image',
            content_type='image/jpeg',
        ))

        self.assertFalse(serializer.is_valid())
        self.assertIn('image', serializer.errors)

    def test_rejects_unsupported_actual_image_format(self):
        upload = image_upload(image_format='GIF', name='poster.gif')
        serializer = self.serializer(upload)

        self.assertFalse(serializer.is_valid())
        self.assertIn('image', serializer.errors)

    def test_storage_extension_comes_from_image_content_not_filename(self):
        poster = Poster(image=image_upload(name='untrusted.jpg'))

        path = poster_image_upload_to(poster, 'untrusted.jpg')

        self.assertRegex(path, r'^posters/[0-9a-f]{32}\.png$')
