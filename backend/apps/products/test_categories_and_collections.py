"""
Tests for Categories and Collections Management API
--------------------------------------------------
Verifies Category & Collection CRUD, slug auto-generation,
dynamic product count, rule-based product assignment sync,
and undo action logging.
"""

from unittest.mock import Mock, patch
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIRequestFactory
from apps.products.models import Category, Collection, CollectionItem, Poster
from apps.products.serializers import (
    CategorySerializer,
    CategoryCreateUpdateSerializer,
    CollectionSerializer,
    CollectionCreateUpdateSerializer,
)
from apps.products.views import (
    CategoryListCreateView,
    CategoryDetailView,
    CollectionListCreateView,
    CollectionDetailView,
    CollectionSyncRuleView,
)


class MockItemsQuerySet(list):
    def delete(self):
        pass

    def count(self):
        return len(self)

    def all(self):
        return self

    def values_list(self, *args, **kwargs):
        return [getattr(i, 'poster_id', getattr(getattr(i, 'poster', None), 'id', None)) for i in self]

    def values(self, *fields):
        return [
            {field: getattr(item, field, None) for field in fields}
            for item in self
        ]


class CategoryAndCollectionTests(TestCase):
    def setUp(self):
        self.factory = APIRequestFactory()
        self.admin_user = {'username': 'superadmin', 'role': 'admin'}
        self.perm_patcher = patch(
            'apps.admin_auth.permissions.IsMongoDBAdminAuthenticated.has_permission',
            return_value=True,
        )
        self.perm_patcher.start()
        self.addCleanup(self.perm_patcher.stop)

        # Prevent serializer uniqueness checks from reaching the database.
        self.qs_exists_patcher = patch('rest_framework.validators.qs_exists', return_value=False)
        self.qs_exists_patcher.start()
        self.addCleanup(self.qs_exists_patcher.stop)

    # -------------------------------------------------------------
    # Category API Tests
    # -------------------------------------------------------------
    def test_category_serializer_dynamic_product_count(self):
        fake_posters = Mock()
        fake_posters.filter.return_value.count.return_value = 14
        fake_category = Mock(
            id=1,
            name_en='Classic Cinema',
            name_bn='ক্লাসিক সিনেমা',
            slug='classic-cinema',
            description='Golden era of Bengali cinema',
            thumbnail=None,
            display_order=1,
            is_active=True,
            created_at=timezone.now(),
            updated_at=timezone.now(),
            posters=fake_posters,
        )
        serializer = CategorySerializer(fake_category)
        self.assertEqual(serializer.data['name_en'], 'Classic Cinema')
        self.assertEqual(serializer.data['name_bn'], 'ক্লাসিক সিনেমা')
        self.assertEqual(serializer.data['product_count'], 14)
        self.assertIsNone(serializer.data['thumbnail_url'])

    def test_category_create_update_serializer_auto_slug(self):
        data = {
            'name_en': 'Vintage Kolkata',
            'name_bn': 'ভিন্টেজ কলকাতা',
            'description': 'Tramways and colonial architecture',
            'display_order': 3,
            'is_active': True,
        }
        serializer = CategoryCreateUpdateSerializer(data=data)
        self.assertTrue(serializer.is_valid(), serializer.errors)
        self.assertEqual(serializer.validated_data['slug'], 'vintage-kolkata')

    def test_category_create_with_auto_slug(self):
        fake_created = Mock(
            id=10,
            name_en='Vintage Kolkata',
            name_bn='ভিন্টেজ কলকাতা',
            slug='vintage-kolkata',
            description='Tramways and old colonial prints',
            thumbnail=None,
            display_order=3,
            is_active=True,
            created_at=timezone.now(),
            updated_at=timezone.now(),
            posters=Mock(filter=Mock(return_value=Mock(count=Mock(return_value=0)))),
        )
        with patch.object(Category.objects, 'create', return_value=fake_created):
            request = self.factory.post('/api/admin-portal/categories/', {
                'name_en': 'Vintage Kolkata',
                'name_bn': 'ভিন্টেজ কলকাতা',
                'description': 'Tramways and old colonial prints',
                'display_order': 3,
                'is_active': True,
            }, format='json')
            request.admin_user = self.admin_user
            view = CategoryListCreateView.as_view()
            with patch('apps.admin_auth.mongo.get_admin_logs_collection'):
                response = view(request)
                self.assertEqual(response.status_code, 201)
                self.assertEqual(response.data['name_en'], 'Vintage Kolkata')
                self.assertEqual(response.data['slug'], 'vintage-kolkata')

    def test_category_delete_creates_undo_action(self):
        fake_cat = Mock(
            id=7,
            name_en='To Delete',
            name_bn='মুছুন',
            slug='to-delete',
            description='temporary',
            display_order=9,
            is_active=True,
            created_at=timezone.now(),
            updated_at=timezone.now(),
            posters=Mock(values_list=Mock(return_value=[])),
        )
        fake_cat.delete = Mock()

        with patch.object(CategoryDetailView, 'get_object', return_value=fake_cat):
            with patch('apps.undo.models.UndoAction.objects.create') as mock_undo:
                with patch('apps.admin_auth.mongo.get_admin_logs_collection'):
                    request = self.factory.delete('/api/admin-portal/categories/7/')
                    request.admin_user = self.admin_user
                    view = CategoryDetailView.as_view()
                    response = view(request, pk=7)
                    self.assertEqual(response.status_code, 200)
                    self.assertIn('undo_action_id', response.data)
                    mock_undo.assert_called_once()
                    self.assertEqual(mock_undo.call_args[1]['action_type'], 'CATEGORY_DELETE')
                    fake_cat.delete.assert_called_once()

    # -------------------------------------------------------------
    # Collection API Tests
    # -------------------------------------------------------------
    def test_collection_serializer_rule_and_items(self):
        fake_item = Mock(
            id=1,
            poster=Mock(
                id=101,
                title='Charulata',
                bengali_title='চারুলতা',
                image=None,
                image_url='http://test/charulata.jpg',
                base_price='500.00',
                stock=20,
            ),
            display_order=0,
        )
        fake_items_qs = MockItemsQuerySet([fake_item])
        fake_collection = Mock(
            id=1,
            name_en='Satyajit Ray Essentials',
            name_bn='সত্যজিৎ রায় বিশেষ',
            slug='satyajit-ray-essentials',
            description='Selected masterpieces',
            rule_type='BEST_SELLERS',
            rule_value='',
            display_order=1,
            is_active=True,
            created_at=timezone.now(),
            updated_at=timezone.now(),
            items=fake_items_qs,
        )
        serializer = CollectionSerializer(fake_collection)
        self.assertEqual(serializer.data['name_en'], 'Satyajit Ray Essentials')
        self.assertEqual(serializer.data['rule_type'], 'BEST_SELLERS')
        self.assertEqual(serializer.data['items_count'], 1)
        self.assertEqual(serializer.data['items'][0]['poster_title'], 'Charulata')

    def test_collection_create_with_rule(self):
        fake_created = Mock(
            id=5,
            name_en='Festival Special',
            name_bn='উৎসব স্পেশাল',
            slug='festival-special',
            description='Puja posters',
            rule_type='FESTIVAL_SPECIAL',
            rule_value='',
            display_order=1,
            is_active=True,
            created_at=timezone.now(),
            updated_at=timezone.now(),
            items=MockItemsQuerySet([]),
        )
        with patch.object(Collection.objects, 'create', return_value=fake_created):
            request = self.factory.post('/api/admin-portal/collections/', {
                'name_en': 'Festival Special',
                'name_bn': 'উৎসব স্পেশাল',
                'rule_type': 'FESTIVAL_SPECIAL',
            }, format='json')
            request.admin_user = self.admin_user
            view = CollectionListCreateView.as_view()
            with patch('apps.admin_auth.mongo.get_admin_logs_collection'):
                response = view(request)
                self.assertEqual(response.status_code, 201)
                self.assertEqual(response.data['rule_type'], 'FESTIVAL_SPECIAL')

    def test_collection_delete_creates_undo_action(self):
        fake_col = Mock(
            id=9,
            name_en='Collection Delete',
            name_bn='কালেকশন মুছুন',
            slug='collection-delete',
            description='temporary',
            rule_type='MANUAL',
            rule_value='',
            display_order=0,
            is_active=True,
            created_at=timezone.now(),
            updated_at=timezone.now(),
            items=MockItemsQuerySet([Mock(poster_id=1), Mock(poster_id=2)]),
        )
        fake_col.delete = Mock()

        with patch.object(CollectionDetailView, 'get_object', return_value=fake_col):
            with patch('apps.undo.models.UndoAction.objects.create') as mock_undo:
                with patch('apps.admin_auth.mongo.get_admin_logs_collection'):
                    request = self.factory.delete('/api/admin-portal/collections/9/')
                    request.admin_user = self.admin_user
                    view = CollectionDetailView.as_view()
                    response = view(request, pk=9)
                    self.assertEqual(response.status_code, 200)
                    self.assertIn('undo_action_id', response.data)
                    mock_undo.assert_called_once()
                    self.assertEqual(mock_undo.call_args[1]['action_type'], 'COLLECTION_DELETE')
                    fake_col.delete.assert_called_once()

    def test_collection_sync_rule_best_sellers(self):
        fake_collection = Mock(
            id=3,
            name_en='Top Sellers',
            name_bn='টপ সেলার',
            slug='top-sellers',
            description='',
            rule_type='BEST_SELLERS',
            rule_value='',
            display_order=1,
            is_active=True,
            created_at=timezone.now(),
            updated_at=timezone.now(),
        )

        fake_poster = Mock(
            id=55,
            title='Nayak',
            bengali_title='নায়ক',
            image=None,
            image_url=None,
            base_price='499.00',
            stock=15,
            is_best_seller=True,
        )
        fake_item = Mock(
            id=1,
            poster=fake_poster,
            display_order=0,
        )
        fake_items_qs = MockItemsQuerySet([fake_item])
        fake_collection.items = fake_items_qs

        matched_qs = Mock()
        matched_qs.filter.return_value.order_by.return_value = [fake_poster]

        with patch.object(Collection.objects, 'get', return_value=fake_collection):
            with patch.object(Poster.objects, 'filter', return_value=matched_qs):
                with patch.object(CollectionItem.objects, 'create') as mock_item_create:
                    request = self.factory.post('/api/admin-portal/collections/3/sync/')
                    request.admin_user = self.admin_user
                    view = CollectionSyncRuleView.as_view()
                    response = view(request, pk=3)
                    self.assertEqual(response.status_code, 200)
                    self.assertEqual(response.data['synced_count'], 1)
                    mock_item_create.assert_called_once()
