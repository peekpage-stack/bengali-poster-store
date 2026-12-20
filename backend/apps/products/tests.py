from io import BytesIO

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase, TestCase, override_settings
from PIL import Image

from unittest.mock import Mock, patch
from rest_framework.test import APIRequestFactory
from apps.products.models import Poster, poster_image_upload_to
from apps.products.serializers import PosterSerializer
from apps.products.views import (
    AdminPosterDuplicateView,
    AdminPosterArchiveView,
    AdminPosterRemoveImageView,
    AdminPosterCsvExportView,
    AdminPosterBulkStatusView,
)


class PosterActionApiTests(TestCase):
    def setUp(self):
        self.factory = APIRequestFactory()
        self.admin_user = {'username': 'test-admin', 'role': 'admin'}
        self.perm_patcher = patch(
            'apps.admin_auth.permissions.IsMongoDBAdminAuthenticated.has_permission',
            return_value=True,
        )
        self.perm_patcher.start()
        self.addCleanup(self.perm_patcher.stop)

    def test_duplicate_view(self):
        fake_poster = Mock(
            id=1,
            title='Mahanagar',
            bengali_title='মহানগর',
            description='Ray masterpiece',
            description_bn='সত্যজিৎ রায়',
            sku='PST-MAH-001',
            tags='classic, film',
            category='Classic Cinema',
            category_fk=None,
            image=None,
            image_alt='Poster alt',
            base_price='450.00',
            mrp='700.00',
            cost_price='150.00',
            stock=10,
            low_stock_threshold=5,
        )
        fake_copy = Mock(
            id=2,
            title='Mahanagar (Copy)',
            bengali_title='মহানগর',
            description='Ray masterpiece',
            description_bn='সত্যজিৎ রায়',
            sku='',
            tags='classic, film',
            category='Classic Cinema',
            category_display='Classic Cinema (সত্যজিৎ, ঋত্বিক, মৃণাল)',
            category_fk=None,
            image=None,
            image_url=None,
            image_alt='Poster alt',
            base_price='450.00',
            mrp='700.00',
            cost_price='150.00',
            discount_pct=36,
            stock=0,
            low_stock_threshold=5,
            is_active=False,
            is_archived=False,
            is_featured=False,
            is_new_arrival=False,
            is_best_seller=False,
            created_at=None,
            updated_at=None,
            collection_items=Mock(all=Mock(return_value=[])),
        )
        with patch('apps.products.views.Poster.objects.get', return_value=fake_poster):
            with patch('apps.products.views.Poster.objects.create', return_value=fake_copy):
                with patch('apps.products.views._write_audit'):
                    request = self.factory.post('/api/products/manage/1/duplicate/')
                    request.admin_user = self.admin_user
                    view = AdminPosterDuplicateView.as_view()
                    response = view(request, pk=1)
                    self.assertEqual(response.status_code, 201)
                    self.assertEqual(response.data['title'], 'Mahanagar (Copy)')
                    self.assertEqual(response.data['stock'], 0)
                    self.assertFalse(response.data['is_active'])

    def test_archive_and_activate_views(self):
        fake_poster = Mock(id=1, title='Pather Panchali', is_archived=False, is_active=True)
        with patch('apps.products.views.Poster.objects.select_for_update') as select_for_update:
            select_for_update.return_value.get.return_value = fake_poster
            with patch('apps.products.views._write_audit'):
                # Archive
                request = self.factory.post('/api/products/manage/1/archive/')
                request.admin_user = self.admin_user
                view = AdminPosterArchiveView.as_view()
                response = view(request, pk=1, action='archive')
                self.assertEqual(response.status_code, 200)
                self.assertTrue(fake_poster.is_archived)
                self.assertFalse(fake_poster.is_active)

                # Activate
                request2 = self.factory.post('/api/products/manage/1/activate/')
                request2.admin_user = self.admin_user
                response2 = view(request2, pk=1, action='activate')
                self.assertEqual(response2.status_code, 200)
                self.assertFalse(fake_poster.is_archived)
                self.assertTrue(fake_poster.is_active)

    def test_remove_image_view(self):
        fake_poster = Mock(id=1, title='Charulata', image='posters/img.jpg')
        with patch('apps.products.views.Poster.objects.get', return_value=fake_poster):
            with patch('apps.products.views._write_audit'):
                request = self.factory.delete('/api/products/manage/1/image/')
                request.admin_user = self.admin_user
                view = AdminPosterRemoveImageView.as_view()
                response = view(request, pk=1)
                self.assertEqual(response.status_code, 200)
                self.assertIsNone(fake_poster.image)

    def test_bulk_status_view(self):
        with patch('apps.products.views.Poster.objects.filter') as mock_filter:
            mock_filter.return_value.update.return_value = 3
            with patch('apps.products.views._write_audit'):
                request = self.factory.patch('/api/products/manage/bulk-status/', {'ids': [1, 2, 3], 'is_active': False}, format='json')
                request.admin_user = self.admin_user
                view = AdminPosterBulkStatusView.as_view()
                response = view(request)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.data['updated'], 3)

    def test_csv_export_view(self):
        mock_qs = [
            {
                'id': 1,
                'title': 'Jalsaghar',
                'bengali_title': 'জলসাঘর',
                'sku': 'PST-JAL-001',
                'category': 'Classic Cinema',
                'base_price': '350.00',
                'mrp': '500.00',
                'cost_price': '100.00',
                'stock': 12,
                'low_stock_threshold': 5,
                'is_active': True,
                'is_archived': False,
                'is_featured': True,
                'is_new_arrival': False,
                'is_best_seller': False,
                'tags': 'music, ray',
                'created_at': '2026-11-29',
                'updated_at': '2026-11-29',
            }
        ]
        with patch('apps.products.views.Poster.objects.filter') as mock_filter:
            mock_filter.return_value.order_by.return_value.values.return_value = mock_qs
            request = self.factory.get('/api/products/manage/export.csv')
            request.admin_user = self.admin_user
            view = AdminPosterCsvExportView.as_view()
            response = view(request)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response['Content-Type'], 'text/csv; charset=utf-8')
            content = response.content.decode('utf-8')
            self.assertIn('Jalsaghar', content)
            self.assertIn('PST-JAL-001', content)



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

    def test_extended_fields_validation_and_discount_calculation(self):
        upload = image_upload()
        data = {
            'title': 'Apur Sansar',
            'bengali_title': 'অপুর সংসার',
            'description': 'Classic film poster',
            'description_bn': 'সত্যজিৎ রায়ের অনবদ্য সৃষ্টি',
            'sku': 'PST-APU-001',
            'tags': 'satyajit ray, cinema, vintage',
            'category': 'Classic Cinema',
            'base_price': '300.00',
            'mrp': '600.00',
            'cost_price': '120.00',
            'stock': 15,
            'low_stock_threshold': 5,
            'is_active': True,
            'is_featured': True,
            'is_new_arrival': False,
            'is_best_seller': True,
            'image': upload,
        }
        serializer = PosterSerializer(data=data)
        self.assertTrue(serializer.is_valid(), serializer.errors)
        instance = Poster(**serializer.validated_data)
        instance.image = upload
        output_serializer = PosterSerializer(instance)
        # 600 - 300 = 50% off
        self.assertEqual(output_serializer.data['discount_pct'], 50)
        self.assertEqual(output_serializer.data['sku'], 'PST-APU-001')
        self.assertEqual(output_serializer.data['bengali_title'], 'অপুর সংসার')
        self.assertTrue(output_serializer.data['is_featured'])
        self.assertTrue(output_serializer.data['is_best_seller'])

    def test_invalid_mrp_or_cost_price_rejected(self):
        upload = image_upload()
        serializer = PosterSerializer(data={
            'title': 'Test Poster',
            'base_price': '100.00',
            'mrp': '-50.00',
            'cost_price': '0.00',
            'stock': 5,
            'image': upload,
        })
        self.assertFalse(serializer.is_valid())
        self.assertIn('mrp', serializer.errors)
        self.assertIn('cost_price', serializer.errors)
