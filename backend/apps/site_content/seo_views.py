"""
Technical SEO, AEO & Crawler-Friendly Prerendering Views
-------------------------------------------------------
Serves dynamically from PostgreSQL (zero hardcoded products):
- GET /sitemap.xml      Dynamic XML sitemap for indexable public pages
- GET /robots.txt       Crawler directives + sitemap reference
- GET /llms.txt         Clean Markdown summary for AI assistants / answer engines
- GET /seo/render/      Semantic HTML + meta tags + JSON-LD for crawler prerendering
                        (configured in Nginx for search/social bots on product/public URLs)

Security guarantees:
- Excludes inactive, archived, or unpublished products and draft content blocks.
- Excludes all admin, MongoDB auth, customer private account, cart, checkout,
  order, and internal API routes.
- Never emits fake reviews, fake ratings, secrets, or internal identifiers.
"""

import html
import json
import re
from xml.sax.saxutils import escape as xml_escape

from django.conf import settings
from django.http import Http404, HttpResponse
from django.utils import timezone
from django.views.decorators.cache import cache_control

from apps.products.models import Category, Poster
from apps.site_content.models import SiteContent, SocialMediaLink, StoreSettings


PUBLIC_STATIC_PAGES = [
    ('/', '1.0', 'daily'),
    ('/shop', '0.9', 'daily'),
    ('/collections', '0.8', 'weekly'),
    ('/about-us', '0.7', 'monthly'),
    ('/contact-us', '0.7', 'monthly'),
    ('/shipping-policy', '0.6', 'monthly'),
    ('/return-refund-policy', '0.6', 'monthly'),
    ('/privacy-policy', '0.5', 'monthly'),
    ('/terms-and-conditions', '0.5', 'monthly'),
    ('/faqs', '0.7', 'monthly'),
]

ROBOTS_DISALLOW_PATHS = [
    '/api/',
    '/django-admin/',
    '/admin/',
    '/account',
    '/cart',
    '/checkout',
    '/my-orders',
    '/order-confirmation',
    '/order-tracking',
    '/wishlist',
    '/login',
    '/register',
    '/forgot-password',
    '/reset-password',
]


def _public_base_url(request):
    configured = str(getattr(settings, 'CUSTOMER_FRONTEND_URL', '') or '').strip().rstrip('/')
    if configured:
        return configured
    return f"{request.scheme}://{request.get_host()}".rstrip('/')


def _absolute_media_url(request, image_field):
    if not image_field:
        return ''
    try:
        url = image_field.url
    except ValueError:
        return ''
    if not url:
        return ''
    if url.startswith('http://') or url.startswith('https://'):
        return url
    return request.build_absolute_uri(url)


def _safe_json_ld(data):
    return json.dumps(data, ensure_ascii=False).replace('</', '<\\/')


def _clean_text(text, max_len=160):
    compact = re.sub(r'\s+', ' ', str(text or '')).strip()
    if len(compact) <= max_len:
        return compact
    return compact[: max_len - 1].rsplit(' ', 1)[0].rstrip('.,;:') + '…'


def _product_alt_text(poster):
    alt = str(getattr(poster, 'image_alt', '') or '').strip()
    if alt:
        return alt
    return f"{poster.title} – Bengali poster print by PeekPage"


def _poster_public_price(poster):
    """Returns authoritative lowest available INR selling price string (2 decimals)."""
    try:
        from apps.products.pricing_service import get_poster_pricing_summary
        summary = get_poster_pricing_summary(poster)
        sizes = summary.get('sizes') or []
        prices = [float(s.get('base_price')) for s in sizes if s.get('base_price') is not None]
        if prices:
            return f"{min(prices):.2f}"
    except Exception:
        pass
    return f"{poster.base_price:.2f}"


@cache_control(public=True, max_age=300)
def sitemap_xml(request):
    """GET /sitemap.xml - Dynamically generated XML sitemap from PostgreSQL."""
    base_url = _public_base_url(request)
    seen = set()
    entries = []

    def add_entry(path, priority='0.5', changefreq='weekly', lastmod=None):
        clean_path = path if path.startswith('/') else f'/{path}'
        loc = f"{base_url}{clean_path}"
        if loc in seen:
            return
        seen.add(loc)
        lastmod_str = lastmod.strftime('%Y-%m-%d') if lastmod else None
        entries.append((loc, priority, changefreq, lastmod_str))

    # Map SiteContent updated_at to matching policy pages when available
    content_dates = dict(
        SiteContent.objects.filter(is_published=True).values_list('key', 'updated_at')
    )
    key_map = {
        '/about-us': 'about_us',
        '/contact-us': 'contact_us',
        '/shipping-policy': 'shipping_policy',
        '/return-refund-policy': 'return_refund_policy',
        '/privacy-policy': 'privacy_policy',
        '/terms-and-conditions': 'terms_and_conditions',
    }
    for path, priority, changefreq in PUBLIC_STATIC_PAGES:
        lastmod = content_dates.get(key_map.get(path))
        add_entry(path, priority=priority, changefreq=changefreq, lastmod=lastmod)

    # Active dynamic categories (only indexable category landing pages)
    for cat in Category.objects.filter(is_active=True).order_by('display_order', 'name_en'):
        add_entry(
            f'/collections/{cat.slug}',
            priority='0.8',
            changefreq='weekly',
            lastmod=getattr(cat, 'updated_at', None),
        )

    # Active, non-archived posters ONLY
    posters = Poster.objects.filter(is_active=True, is_archived=False).order_by('-updated_at')
    for poster in posters:
        add_entry(
            f'/product/{poster.pk}',
            priority='0.9',
            changefreq='weekly',
            lastmod=poster.updated_at,
        )

    xml_lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
    ]
    for loc, priority, changefreq, lastmod_str in entries:
        xml_lines.append('  <url>')
        xml_lines.append(f'    <loc>{xml_escape(loc)}</loc>')
        if lastmod_str:
            xml_lines.append(f'    <lastmod>{xml_escape(lastmod_str)}</lastmod>')
        xml_lines.append(f'    <changefreq>{xml_escape(changefreq)}</changefreq>')
        xml_lines.append(f'    <priority>{xml_escape(priority)}</priority>')
        xml_lines.append('  </url>')
    xml_lines.append('</urlset>')

    return HttpResponse('\n'.join(xml_lines), content_type='application/xml; charset=utf-8')


@cache_control(public=True, max_age=3600)
def robots_txt(request):
    """GET /robots.txt - Allows public storefront & assets; disallows private routes."""
    base_url = _public_base_url(request)
    lines = [
        'User-agent: *',
        'Allow: /',
        'Allow: /assets/',
        'Allow: /posters/',
        'Allow: /logo.png',
        'Allow: /logo-square.png',
    ]
    for path in ROBOTS_DISALLOW_PATHS:
        lines.append(f'Disallow: {path}')
    lines.append('')
    lines.append(f'Sitemap: {base_url}/sitemap.xml')
    return HttpResponse('\n'.join(lines) + '\n', content_type='text/plain; charset=utf-8')


@cache_control(public=True, max_age=600)
def llms_txt(request):
    """GET /llms.txt - Machine-readable Markdown overview for AI search engines."""
    base_url = _public_base_url(request)
    store = StoreSettings.get_solo()
    categories = list(Category.objects.filter(is_active=True).order_by('display_order', 'name_en')[:30])
    social_links = list(SocialMediaLink.objects.filter(is_active=True).order_by('display_order'))

    from apps.site_content.shipping import build_shipping_information, get_shipping_config
    shipping_line = build_shipping_information(get_shipping_config(store_cfg=store))

    lines = [
        f'# {store.store_name or "PeekPage"}',
        '',
        '> PeekPage is an independently operated Bengali poster e-commerce store in India offering curated Bengali art, culture, typography, and cinema posters in sizes such as A5, A4, and A3 with transparent INR pricing and mixed-design bulk discounts.',
        '',
        '## Official Information',
        f'- Website: {base_url}/',
        f'- Business Address: {store.store_address}',
        f'- Support Email: {store.contact_email}',
        f'- Support Hours: {store.business_hours or "24 hours a day, 7 days a week"}',
        f'- Currency: {store.currency_code} ({store.currency_symbol})',
        f'- Shipping: {shipping_line} The expected delivery date is confirmed and communicated after order confirmation.',
    ]
    if store.whatsapp_number:
        lines.append(f'- WhatsApp: {store.whatsapp_number}')
    for s in social_links:
        if s.platform.lower() != 'whatsapp':
            lines.append(f'- {s.platform.title()}: {s.url}')

    lines.extend([
        '',
        '## Key Public Pages',
        f'- [Home]({base_url}/)',
        f'- [Shop All Bengali Posters]({base_url}/shop)',
        f'- [Collections & Categories]({base_url}/collections)',
        f'- [About Us]({base_url}/about-us)',
        f'- [Contact Us]({base_url}/contact-us)',
        f'- [FAQs]({base_url}/faqs)',
        '',
        '## Policies',
        f'- [Shipping & Delivery Policy]({base_url}/shipping-policy)',
        f'- [Return, Refund & Exchange Policy]({base_url}/return-refund-policy)',
        f'- [Privacy Policy]({base_url}/privacy-policy)',
        f'- [Terms & Conditions]({base_url}/terms-and-conditions)',
    ])

    if categories:
        lines.extend(['', '## Active Product Categories'])
        for cat in categories:
            desc = _clean_text(cat.description, 120)
            suffix = f': {desc}' if desc else ''
            lines.append(f'- [{cat.name_en}]({base_url}/collections/{cat.slug}){suffix}')

    lines.extend([
        '',
        '## Technical Discovery',
        f'- [XML Sitemap]({base_url}/sitemap.xml)',
        f'- [Robots Policy]({base_url}/robots.txt)',
    ])

    return HttpResponse('\n'.join(lines) + '\n', content_type='text/plain; charset=utf-8')


def _organization_json_ld(base_url, store, social_links):
    same_as = [s.url for s in social_links if s.url.startswith('https://')]
    data = {
        '@context': 'https://schema.org',
        '@type': 'Organization',
        'name': 'PeekPage',
        'url': f'{base_url}/',
        'logo': f'{base_url}/logo.png',
        'description': (
            'PeekPage is a Bengali poster e-commerce store selling Bengali art, '
            'culture, typography, and cinema posters across India.'
        ),
        'email': store.contact_email or 'peekpagewebsite@gmail.com',
        'address': {
            '@type': 'PostalAddress',
            'streetAddress': 'Grand Trunk Road',
            'addressLocality': 'Rishra',
            'addressRegion': 'West Bengal',
            'postalCode': '712248',
            'addressCountry': 'IN',
        },
        'contactPoint': [
            {
                '@type': 'ContactPoint',
                'contactType': 'customer support',
                'email': store.contact_email or 'peekpagewebsite@gmail.com',
                'telephone': store.contact_phone or '+91 8697876239',
                'availableLanguage': ['English', 'Bengali'],
                'areaServed': 'IN',
            }
        ],
    }
    if same_as:
        data['sameAs'] = same_as
    return data


def _render_html_doc(*, title, description, canonical_url, og_image='', og_type='website', robots='index, follow', schemas=None, body_html=''):
    schema_tags = '\n    '.join(
        f'<script type="application/ld+json">{_safe_json_ld(s)}</script>'
        for s in (schemas or [])
    )
    img_meta = ''
    if og_image:
        esc_img = html.escape(og_image, quote=True)
        img_meta = (
            f'\n    <meta property="og:image" content="{esc_img}" />'
            f'\n    <meta name="twitter:image" content="{esc_img}" />'
        )
    return f"""<!doctype html>
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <title>{html.escape(title)}</title>
    <meta name="description" content="{html.escape(description, quote=True)}" />
    <meta name="robots" content="{html.escape(robots, quote=True)}" />
    <link rel="canonical" href="{html.escape(canonical_url, quote=True)}" />
    <meta property="og:site_name" content="PeekPage" />
    <meta property="og:type" content="{html.escape(og_type, quote=True)}" />
    <meta property="og:title" content="{html.escape(title, quote=True)}" />
    <meta property="og:description" content="{html.escape(description, quote=True)}" />
    <meta property="og:url" content="{html.escape(canonical_url, quote=True)}" />{img_meta}
    <meta name="twitter:card" content="{'summary_large_image' if og_image else 'summary'}" />
    <meta name="twitter:title" content="{html.escape(title, quote=True)}" />
    <meta name="twitter:description" content="{html.escape(description, quote=True)}" />
    {schema_tags}
  </head>
  <body>
    <main>{body_html}</main>
  </body>
</html>
"""


@cache_control(public=True, max_age=300)
def seo_prerender_view(request):
    """
    GET /seo/render/?path=/product/1
    Returns lightweight, valid semantic HTML with exact metadata and JSON-LD
    for search/social crawlers routed by Nginx. Never exposes private/unpublished data.
    """
    raw_path = str(request.GET.get('path') or '/').strip()
    if not raw_path.startswith('/'):
        raw_path = f'/{raw_path}'
    path = raw_path.split('?', 1)[0].rstrip('/') or '/'
    base_url = _public_base_url(request)
    store = StoreSettings.get_solo()
    social_links = list(SocialMediaLink.objects.filter(is_active=True).order_by('display_order'))

    # 1. Individual Product Page
    product_match = re.fullmatch(r'/product/(\d+)', path)
    if product_match:
        poster = Poster.objects.filter(
            pk=int(product_match.group(1)),
            is_active=True,
            is_archived=False,
        ).first()
        if not poster:
            raise Http404('Product not found')
        canonical = f'{base_url}/product/{poster.pk}'
        image_url = _absolute_media_url(request, poster.image)
        price_str = _poster_public_price(poster)
        availability = 'https://schema.org/InStock' if poster.stock > 0 else 'https://schema.org/OutOfStock'
        description = _clean_text(
            poster.description
            or f'Shop {poster.title} at PeekPage. Explore Bengali poster art and culture posters with flat ₹69 shipping across India.',
            160,
        )
        title = f'{poster.title} | Bengali Poster Online – PeekPage'
        product_schema = {
            '@context': 'https://schema.org',
            '@type': 'Product',
            'name': poster.title,
            'description': description,
            'url': canonical,
            'brand': {'@type': 'Brand', 'name': 'PeekPage'},
            'offers': {
                '@type': 'Offer',
                'url': canonical,
                'priceCurrency': 'INR',
                'price': price_str,
                'availability': availability,
                'itemCondition': 'https://schema.org/NewCondition',
            },
        }
        if image_url:
            product_schema['image'] = [image_url]
        if poster.sku:
            product_schema['sku'] = poster.sku
        breadcrumb = {
            '@context': 'https://schema.org',
            '@type': 'BreadcrumbList',
            'itemListElement': [
                {'@type': 'ListItem', 'position': 1, 'name': 'Home', 'item': f'{base_url}/'},
                {'@type': 'ListItem', 'position': 2, 'name': 'Shop Posters', 'item': f'{base_url}/shop'},
                {'@type': 'ListItem', 'position': 3, 'name': poster.title, 'item': canonical},
            ],
        }
        img_tag = f'<img src="{html.escape(image_url, quote=True)}" alt="{html.escape(_product_alt_text(poster), quote=True)}" />' if image_url else ''
        body = (
            f'<h1>{html.escape(poster.title)}</h1>'
            f'{img_tag}'
            f'<p>{html.escape(description)}</p>'
            f'<p>Price: ₹{html.escape(price_str)} INR | Availability: {"In stock" if poster.stock > 0 else "Out of stock"}</p>'
        )
        return HttpResponse(
            _render_html_doc(
                title=title,
                description=description,
                canonical_url=canonical,
                og_image=image_url,
                og_type='product',
                schemas=[product_schema, breadcrumb],
                body_html=body,
            ),
            content_type='text/html; charset=utf-8',
        )

    # 2. Category / Collection Detail Page
    cat_match = re.fullmatch(r'/collections/([A-Za-z0-9_-]+)', path)
    if cat_match:
        cat = Category.objects.filter(slug=cat_match.group(1), is_active=True).first()
        if not cat:
            raise Http404('Collection not found')
        canonical = f'{base_url}/collections/{cat.slug}'
        title = f'{cat.name_en} Posters | PeekPage'
        description = _clean_text(
            cat.description
            or f'Explore {cat.name_en} Bengali posters at PeekPage. Flat ₹69 shipping across India.',
            160,
        )
        breadcrumb = {
            '@context': 'https://schema.org',
            '@type': 'BreadcrumbList',
            'itemListElement': [
                {'@type': 'ListItem', 'position': 1, 'name': 'Home', 'item': f'{base_url}/'},
                {'@type': 'ListItem', 'position': 2, 'name': 'Collections', 'item': f'{base_url}/collections'},
                {'@type': 'ListItem', 'position': 3, 'name': cat.name_en, 'item': canonical},
            ],
        }
        return HttpResponse(
            _render_html_doc(
                title=title,
                description=description,
                canonical_url=canonical,
                schemas=[breadcrumb],
                body_html=f'<h1>{html.escape(cat.name_en)}</h1><p>{html.escape(description)}</p>',
            ),
            content_type='text/html; charset=utf-8',
        )

    # 3. Private / non-indexable paths
    for private_prefix in ROBOTS_DISALLOW_PATHS:
        if path == private_prefix.rstrip('/') or path.startswith(private_prefix):
            return HttpResponse(
                _render_html_doc(
                    title='PeekPage',
                    description='Private customer or administrative page.',
                    canonical_url=f'{base_url}{path}',
                    robots='noindex, nofollow',
                    body_html='<p>This page is not indexed by search engines.</p>',
                ),
                content_type='text/html; charset=utf-8',
            )

    # 4. Homepage & Known Public Static Pages
    static_meta = {
        '/': (
            'PeekPage – Bengali Posters Online | Shop Beautiful Bengali Art',
            'Discover beautiful Bengali posters at PeekPage. Explore unique Bengali artwork, typography, cultural designs, and decorative posters for your home.',
            [_organization_json_ld(base_url, store, social_links)],
        ),
        '/shop': (
            'Shop Bengali Posters Online | PeekPage',
            'Browse all active Bengali posters at PeekPage with transparent INR pricing, A5/A4/A3 sizes, mixed-design bulk discounts, and flat ₹69 India-wide shipping.',
            [],
        ),
        '/collections': (
            'Bengali Poster Collections & Categories | PeekPage',
            'Explore PeekPage collections across Bengali typography, cinema, culture, art, and more.',
            [],
        ),
        '/about-us': (
            'About Us | PeekPage',
            'Learn about PeekPage, an independently operated Bengali poster store based in Rishra, West Bengal, India.',
            [],
        ),
        '/contact-us': (
            'Contact Us | PeekPage',
            'Contact PeekPage 24/7 customer support at peekpagewebsite@gmail.com, WhatsApp (+91 8697876239), or Instagram (@peekpage_).',
            [],
        ),
        '/shipping-policy': (
            'Shipping & Delivery Policy | PeekPage',
            'Flat ₹69 shipping across India. Expected delivery date is confirmed and communicated after order confirmation.',
            [],
        ),
        '/return-refund-policy': (
            'Return, Refund & Exchange Policy | PeekPage',
            '5-day damage reporting guidance, unboxing video checklist, replacement remedy, and pre-dispatch cancellation details for PeekPage.',
            [],
        ),
        '/privacy-policy': (
            'Privacy Policy | PeekPage',
            'How PeekPage collects, uses, and protects customer data, marketing preferences, password hashes, and payment information.',
            [],
        ),
        '/terms-and-conditions': (
            'Terms & Conditions | PeekPage',
            'Terms and conditions governing browsing, pricing, ordering, shipping, and customer support on PeekPage.',
            [],
        ),
        '/faqs': (
            'Frequently Asked Questions | PeekPage',
            'Answers to common questions about PeekPage shipping charges, bulk discounts, cancellations, replacements, and customer privacy.',
            [],
        ),
    }

    if path not in static_meta:
        raise Http404('Page not found')

    title, description, schemas = static_meta[path]
    canonical = f'{base_url}{path}'
    return HttpResponse(
        _render_html_doc(
            title=title,
            description=description,
            canonical_url=canonical,
            og_image=f'{base_url}/logo.png',
            schemas=schemas,
            body_html=f'<h1>{html.escape(title)}</h1><p>{html.escape(description)}</p>',
        ),
        content_type='text/html; charset=utf-8',
    )
