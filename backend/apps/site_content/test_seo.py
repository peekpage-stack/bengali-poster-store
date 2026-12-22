"""
Tests for dynamic Technical SEO, AEO, JSON-LD Structured Data,
and crawler-friendly HTML prerendering views.
"""

import json
import re
import xml.etree.ElementTree as ET
from datetime import date
from decimal import Decimal

from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from apps.products.models import Category, Poster
from apps.site_content.models import SiteContent, SocialMediaLink, StoreSettings


@override_settings(CUSTOMER_FRONTEND_URL='https://peekpage.in')
class TechnicalSeoAndAeoTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        store = StoreSettings.get_solo()
        store.store_name = 'PeekPage'
        store.contact_email = 'peekpagewebsite@gmail.com'
        store.contact_phone = '+91 8697876239'
        store.whatsapp_number = 'https://wa.me/8697876239'
        store.store_address = 'Grand Trunk Road, Rishra 712248, West Bengal, India'
        store.default_shipping_charge = Decimal('69.00')
        store.save()

        SocialMediaLink.objects.create(
            platform='instagram',
            url='https://www.instagram.com/peekpage_/',
            is_active=True,
        )
        self.active_cat = Category.objects.create(
            name_en='Bengali Typography',
            slug='bengali-typography',
            description='Expressive Bengali lettering posters.',
            is_active=True,
        )
        self.inactive_cat = Category.objects.create(
            name_en='Hidden Category',
            slug='hidden-category',
            is_active=False,
        )
        self.active_poster = Poster.objects.create(
            title='Rabindra Typography Poster',
            description='A classic Bengali typography poster celebrating poetry.',
            sku='PKP-001',
            image='posters/sample.jpg',
            image_alt='Bengali typography poster featuring traditional lettering',
            base_price=Decimal('69.00'),
            stock=12,
            is_active=True,
            is_archived=False,
        )
        self.out_of_stock_poster = Poster.objects.create(
            title='Sold Out Poster',
            base_price=Decimal('149.00'),
            stock=0,
            is_active=True,
            is_archived=False,
        )
        self.inactive_poster = Poster.objects.create(
            title='Draft Unpublished Poster',
            base_price=Decimal('99.00'),
            stock=5,
            is_active=False,
            is_archived=False,
        )
        self.archived_poster = Poster.objects.create(
            title='Archived Poster',
            base_price=Decimal('99.00'),
            stock=5,
            is_active=True,
            is_archived=True,
        )
        SiteContent.objects.create(
            key='terms_and_conditions',
            title_en='Terms & Conditions',
            content_en='Official terms.',
            is_published=True,
            effective_date=date(2026, 12, 22),
        )

    def test_sitemap_xml_valid_dynamic_and_excludes_private_or_unpublished(self):
        resp = self.client.get('/sitemap.xml')
        self.assertEqual(resp.status_code, 200)
        self.assertIn('application/xml', resp['Content-Type'])
        body = resp.content.decode('utf-8')

        root = ET.fromstring(body)
        ns = {'s': 'http://www.sitemaps.org/schemas/sitemap/0.9'}
        locs = [el.text for el in root.findall('.//s:loc', ns)]
        self.assertEqual(len(locs), len(set(locs)), 'Sitemap must not contain duplicate URLs')

        # Included
        self.assertIn('https://peekpage.in/', locs)
        self.assertIn('https://peekpage.in/shop', locs)
        self.assertIn('https://peekpage.in/privacy-policy', locs)
        self.assertIn('https://peekpage.in/terms-and-conditions', locs)
        self.assertIn('https://peekpage.in/collections/bengali-typography', locs)
        self.assertIn(f'https://peekpage.in/product/{self.active_poster.pk}', locs)

        # Excluded
        self.assertNotIn('https://peekpage.in/collections/hidden-category', locs)
        self.assertNotIn(f'https://peekpage.in/product/{self.inactive_poster.pk}', locs)
        self.assertNotIn(f'https://peekpage.in/product/{self.archived_poster.pk}', locs)
        for forbidden in ('/admin', '/api/', '/login', '/register', '/checkout', '/cart', '/account', '?'):
            self.assertFalse(any(forbidden in loc for loc in locs), f'Forbidden path {forbidden} in sitemap')

    def test_robots_txt_allows_public_and_disallows_private(self):
        resp = self.client.get('/robots.txt')
        self.assertEqual(resp.status_code, 200)
        body = resp.content.decode('utf-8')
        self.assertIn('User-agent: *', body)
        self.assertIn('Allow: /', body)
        self.assertIn('Disallow: /api/', body)
        self.assertIn('Disallow: /admin/', body)
        self.assertIn('Disallow: /account', body)
        self.assertIn('Disallow: /checkout', body)
        self.assertIn('Disallow: /cart', body)
        self.assertIn('Sitemap: https://peekpage.in/sitemap.xml', body)

    def test_llms_txt_contains_public_info_without_secrets(self):
        resp = self.client.get('/llms.txt')
        self.assertEqual(resp.status_code, 200)
        body = resp.content.decode('utf-8')
        self.assertIn('# PeekPage', body)
        self.assertIn('peekpagewebsite@gmail.com', body)
        self.assertIn('Bengali Typography', body)
        self.assertIn('https://peekpage.in/sitemap.xml', body)
        for leak in ('mongodb', 'secret', 'password', '/api/admin-portal', 'jwt'):
            self.assertNotIn(leak, body.lower())

    def test_seo_prerender_product_json_ld_and_security(self):
        # Active in-stock product
        resp = self.client.get(f'/seo/render/?path=/product/{self.active_poster.pk}')
        self.assertEqual(resp.status_code, 200)
        body = resp.content.decode('utf-8')
        self.assertIn('Rabindra Typography Poster | Bengali Poster Online – PeekPage', body)
        self.assertIn(f'<link rel="canonical" href="https://peekpage.in/product/{self.active_poster.pk}" />', body)
        scripts = re.findall(r'<script type="application/ld\+json">(.*?)</script>', body, flags=re.S)
        self.assertGreaterEqual(len(scripts), 2)
        schemas = [json.loads(s) for s in scripts]
        product_schema = next(s for s in schemas if s.get('@type') == 'Product')
        self.assertEqual(product_schema['brand']['name'], 'PeekPage')
        self.assertEqual(product_schema['sku'], 'PKP-001')
        self.assertEqual(product_schema['offers']['priceCurrency'], 'INR')
        self.assertEqual(product_schema['offers']['availability'], 'https://schema.org/InStock')
        # Zero fake ratings/reviews!
        self.assertNotIn('aggregateRating', product_schema)
        self.assertNotIn('review', product_schema)

        # Out-of-stock maps to OutOfStock
        oos = self.client.get(f'/seo/render/?path=/product/{self.out_of_stock_poster.pk}')
        self.assertEqual(oos.status_code, 200)
        self.assertIn('https://schema.org/OutOfStock', oos.content.decode('utf-8'))

        # Unpublished and archived products MUST return 404
        self.assertEqual(self.client.get(f'/seo/render/?path=/product/{self.inactive_poster.pk}').status_code, 404)
        self.assertEqual(self.client.get(f'/seo/render/?path=/product/{self.archived_poster.pk}').status_code, 404)

        # Private routes return noindex, nofollow
        priv = self.client.get('/seo/render/?path=/checkout')
        self.assertEqual(priv.status_code, 200)
        self.assertIn('noindex, nofollow', priv.content.decode('utf-8'))

    def test_seo_prerender_homepage_organization_schema(self):
        resp = self.client.get('/seo/render/?path=/')
        self.assertEqual(resp.status_code, 200)
        body = resp.content.decode('utf-8')
        scripts = re.findall(r'<script type="application/ld\+json">(.*?)</script>', body, flags=re.S)
        org = next(json.loads(s) for s in scripts if '"Organization"' in s)
        self.assertEqual(org['name'], 'PeekPage')
        self.assertEqual(org['email'], 'peekpagewebsite@gmail.com')
        self.assertIn('https://www.instagram.com/peekpage_/', org['sameAs'])
