import io
from decimal import Decimal

from PIL import Image
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from rest_framework.test import APIClient

from apps.products.models import Category, Collection, CollectionItem, Poster


def _img(name='p.png', color='blue'):
    buf = io.BytesIO()
    Image.new('RGB', (80, 120), color).save(buf, format='PNG')
    return SimpleUploadedFile(name, buf.getvalue(), content_type='image/png')


class ShopHomeCollectionIntegrationTests(TestCase):
    def setUp(self):
        self.cat_cinema = Category.objects.create(name_en='Cinema Classics', slug='cinema-classics', is_active=True)
        self.cat_lit = Category.objects.create(name_en='Literature Art', slug='literature-art', is_active=True)

        self.p1 = Poster.objects.create(title='Ray Classic', base_price=Decimal('200.00'), stock=10, image=_img('r.png'), is_active=True)
        self.p1.categories.add(self.cat_cinema)
        self.p2 = Poster.objects.create(title='Tagore Verse', base_price=Decimal('300.00'), stock=10, image=_img('t.png', 'red'), is_active=True)
        self.p2.categories.add(self.cat_lit)

        self.featured_col = Collection.objects.create(
            name_en='Satyajit Ray Tribute Bundle',
            name_bn='সত্যজিৎ ট্রিবিউট বান্ডেল',
            slug='satyajit-ray-tribute-bundle',
            is_active=True,
            is_featured=True,
            show_on_home=True,
            is_bundle=True,
            bundle_price=Decimal('400.00'),
        )
        CollectionItem.objects.create(collection=self.featured_col, poster=self.p1, display_order=0)
        CollectionItem.objects.create(collection=self.featured_col, poster=self.p2, display_order=1)

        self.non_featured_col = Collection.objects.create(
            name_en='Literary Mini Pack',
            name_bn='সাহিত্য প্যাক',
            slug='literary-mini-pack',
            is_active=True,
            is_featured=False,
            show_on_home=False,
            is_bundle=True,
            bundle_price=Decimal('250.00'),
        )
        CollectionItem.objects.create(collection=self.non_featured_col, poster=self.p2, display_order=0)

        self.disabled_col = Collection.objects.create(
            name_en='Hidden Draft Bundle',
            name_bn='গোপন বান্ডেল',
            slug='hidden-draft-bundle',
            is_active=False,
            is_featured=True,
            show_on_home=True,
            is_bundle=True,
            bundle_price=Decimal('199.00'),
        )

    def test_public_collection_filters_search_sort_and_visibility(self):
        client = APIClient()

        # Featured + Home excludes non-featured and inactive collections
        res_home = client.get('/api/products/public-collections/?featured=true&home=true&bundle_only=true')
        self.assertEqual(res_home.status_code, 200)
        slugs_home = [c['slug'] for c in res_home.data['results']]
        self.assertEqual(slugs_home, ['satyajit-ray-tribute-bundle'])
        item = res_home.data['results'][0]
        self.assertEqual(item['discount_amount'], '100.00')
        self.assertEqual(item['discount_pct'], 20)
        self.assertIn('cinema-classics', item['categories'])
        self.assertEqual(len(item['included_titles']), 2)

        # Search works on collection name and included poster title
        res_search = client.get('/api/products/public-collections/?search=Satyajit')
        self.assertEqual([c['slug'] for c in res_search.data['results']], ['satyajit-ray-tribute-bundle'])

        # Category filter matches included poster's category
        res_cat = client.get('/api/products/public-collections/?category=cinema-classics')
        self.assertEqual([c['slug'] for c in res_cat.data['results']], ['satyajit-ray-tribute-bundle'])

        # Price sort low->high puts Literary Mini Pack (250) before Satyajit (400)
        res_sort = client.get('/api/products/public-collections/?ordering=price')
        self.assertEqual(
            [c['slug'] for c in res_sort.data['results']],
            ['literary-mini-pack', 'satyajit-ray-tribute-bundle'],
        )

        # Disabled collection returns 404 on detail endpoint
        self.assertEqual(client.get('/api/products/public-collections/hidden-draft-bundle/').status_code, 404)

        # Disabling featured collection removes it from Home & Shop immediately
        self.featured_col.is_active = False
        self.featured_col.save()
        res_after = client.get('/api/products/public-collections/?featured=true&home=true&bundle_only=true')
        self.assertEqual(res_after.data['results'], [])
