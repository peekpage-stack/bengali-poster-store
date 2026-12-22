"""
Comprehensive Tests for Dynamic Product Category Management,
Multi-Category Assignment, Bulk Category Actions, Safe Deletion,
and Public Storefront Synchronisation & Filtering.
"""

from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase
from rest_framework import status
from rest_framework.test import APIClient

from apps.accounts.views import get_tokens_for_user
from apps.products.models import Category, Poster

User = get_user_model()


class CategoryManagementTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.admin_user = {'username': 'cat-admin', 'role': 'admin', '_id': 'adm-c1'}
        self.customer = User.objects.create_user(
            email='catbuyer@example.com',
            phone='9876511111',
            password='StrongPassword@123',
            full_name='Category Buyer',
        )
        tokens = get_tokens_for_user(self.customer)
        self.customer_auth = f"Bearer {tokens['access']}"

        self.cat_culture = Category.objects.create(
            name_en='Bengali Culture', name_bn='বাংলা সংস্কৃতি', slug='bengali-culture', is_active=True,
        )
        self.cat_typo = Category.objects.create(
            name_en='Bengali Typography', name_bn='বাংলা টাইপোগ্রাফি', slug='bengali-typography', is_active=True,
        )
        self.cat_hidden = Category.objects.create(
            name_en='Internal Draft', name_bn='খসড়া', slug='internal-draft', is_active=False,
        )

        self.posters = []
        for idx in range(1, 6):
            p = Poster.objects.create(
                title=f'Rabindra Poster {idx}' if idx <= 2 else f'Culture Art {idx}',
                bengali_title=f'পোস্টার {idx}',
                description='Test poster',
                base_price=Decimal('69.00'),
                stock=20,
                is_active=True,
            )
            self.posters.append(p)

    def _admin_context(self):
        def fake_has_perm(self_perm, request, view):
            request.admin_user = self.admin_user
            return True

        return (
            patch('apps.admin_auth.permissions.IsMongoDBAdminAuthenticated.has_permission', fake_has_perm),
            patch('apps.products.views._write_audit'),
            patch('apps.admin_auth.mongo.get_admin_logs_collection'),
        )

    def test_01_admin_create_edit_and_hide_category(self):
        p1, p2, p3 = self._admin_context()
        with p1, p2, p3:
            create = self.client.post(
                '/api/admin-portal/categories/',
                {'name_en': 'Festival Special', 'name_bn': 'উৎসব স্পেশাল', 'is_active': True},
                format='json',
            )
            self.assertEqual(create.status_code, status.HTTP_201_CREATED)
            cid = create.data['id']
            self.assertEqual(create.data['slug'], 'festival-special')

            upd = self.client.patch(
                f'/api/admin-portal/categories/{cid}/',
                {'name_en': 'Durga Puja Special'},
                format='json',
            )
            self.assertEqual(upd.status_code, status.HTTP_200_OK)
            self.assertEqual(upd.data['name_en'], 'Durga Puja Special')

        # Public endpoint returns active categories only (never internal-draft)
        pub = self.client.get('/api/products/public-categories/')
        self.assertEqual(pub.status_code, status.HTTP_200_OK)
        self.assertIn('no-store', pub.headers.get('Cache-Control', '').lower())
        slugs = [c['slug'] for c in pub.data]
        self.assertIn('bengali-culture', slugs)
        self.assertIn('durga-puja-special', slugs)
        self.assertNotIn('internal-draft', slugs)

    def test_02_bulk_assign_replace_add_remove_and_clear_categories(self):
        ids = [p.id for p in self.posters]
        p1, p2, p3 = self._admin_context()
        with p1, p2, p3:
            # 1. Assign all 5 to Bengali Culture
            r_assign = self.client.post(
                '/api/products/manage/bulk-action/',
                {'action': 'assign_category', 'ids': ids, 'category_id': self.cat_culture.id},
                format='json',
            )
            self.assertEqual(r_assign.status_code, status.HTTP_200_OK)
            self.assertEqual(r_assign.data['succeeded_count'], 5)
            self.assertEqual(Poster.objects.filter(categories=self.cat_culture).count(), 5)

            # 2. Add Bengali Typography to first 2 without removing Bengali Culture
            r_add = self.client.post(
                '/api/products/manage/bulk-action/',
                {'action': 'add_category', 'ids': ids[:2], 'category_id': self.cat_typo.id},
                format='json',
            )
            self.assertEqual(r_add.status_code, status.HTTP_200_OK)
            self.assertEqual(self.posters[0].categories.count(), 2)

            # 3. Replace last 2 with Bengali Typography only
            r_replace = self.client.post(
                '/api/products/manage/bulk-action/',
                {'action': 'replace_category', 'ids': ids[3:], 'category_id': self.cat_typo.id},
                format='json',
            )
            self.assertEqual(r_replace.status_code, status.HTTP_200_OK)
            self.assertEqual(list(self.posters[3].categories.values_list('id', flat=True)), [self.cat_typo.id])

            # 4. Remove Bengali Typography from poster 0
            r_remove = self.client.post(
                '/api/products/manage/bulk-action/',
                {'action': 'remove_category', 'ids': [ids[0]], 'category_id': self.cat_typo.id},
                format='json',
            )
            self.assertEqual(r_remove.status_code, status.HTTP_200_OK)
            self.assertEqual(list(self.posters[0].categories.values_list('id', flat=True)), [self.cat_culture.id])

            # 5. Clear categories on poster 4
            r_clear = self.client.post(
                '/api/products/manage/bulk-action/',
                {'action': 'clear_categories', 'ids': [ids[4]]},
                format='json',
            )
            self.assertEqual(r_clear.status_code, status.HTTP_200_OK)
            self.assertEqual(self.posters[4].categories.count(), 0)

    def test_03_delete_category_reassigns_and_never_deletes_products(self):
        self.posters[0].categories.add(self.cat_culture)
        self.posters[0].category_fk = self.cat_culture
        self.posters[0].save()

        p1, p2, p3 = self._admin_context()
        with p1, p2, p3:
            res = self.client.delete(
                f'/api/admin-portal/categories/{self.cat_culture.id}/?reassign_to={self.cat_typo.id}'
            )
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertFalse(Category.objects.filter(pk=self.cat_culture.id).exists())
        # Product must still exist and now belong to Bengali Typography
        self.assertTrue(Poster.objects.filter(pk=self.posters[0].id).exists())
        self.posters[0].refresh_from_db()
        self.assertEqual(self.posters[0].category_fk_id, self.cat_typo.id)
        self.assertTrue(self.posters[0].categories.filter(pk=self.cat_typo.id).exists())

    def test_04_public_search_multi_category_filter_and_pagination(self):
        self.posters[0].categories.add(self.cat_culture, self.cat_typo)
        self.posters[1].categories.add(self.cat_typo)
        self.posters[2].categories.add(self.cat_culture)

        # Combine search="Rabindra" + category=bengali-typography
        r_combo = self.client.get('/api/products/?search=Rabindra&category=bengali-typography')
        self.assertEqual(r_combo.status_code, status.HTTP_200_OK)
        self.assertEqual(r_combo.data['count'], 2)

        # Inactive category returns zero results even if product assigned
        self.posters[3].categories.add(self.cat_hidden)
        r_hidden = self.client.get('/api/products/?category=internal-draft')
        self.assertEqual(r_hidden.status_code, status.HTTP_200_OK)
        self.assertEqual(r_hidden.data['count'], 0)

        # Pagination works with category filter
        r_page = self.client.get('/api/products/?category=bengali-culture&page_size=1&page=1')
        self.assertEqual(r_page.status_code, status.HTTP_200_OK)
        self.assertEqual(len(r_page.data['results']), 1)
        self.assertIsNotNone(r_page.data['next'])

    def test_05_unauthorized_customer_blocked_from_category_mutations(self):
        self.client.credentials(HTTP_AUTHORIZATION=self.customer_auth)
        r1 = self.client.post('/api/admin-portal/categories/', {'name_en': 'Hack', 'name_bn': 'হ্যাক'}, format='json')
        r2 = self.client.delete(f'/api/admin-portal/categories/{self.cat_culture.id}/')
        r3 = self.client.post(
            '/api/products/manage/bulk-action/',
            {'action': 'assign_category', 'ids': [self.posters[0].id], 'category_id': self.cat_culture.id},
            format='json',
        )
        self.assertIn(r1.status_code, (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN))
        self.assertIn(r2.status_code, (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN))
        self.assertIn(r3.status_code, (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN))
