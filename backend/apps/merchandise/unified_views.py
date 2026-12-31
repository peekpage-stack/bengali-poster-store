"""
Unified Product Listing API & Optimized Cached Homepage Discovery
-----------------------------------------------------------------
1. Exposes GET /api/products/unified/ returning BOTH posters and merchandise
   in a single normalized, paginated, filterable, cache-accelerated schema.
2. Replaces repetitive per-poster profile DB lookups with a shared request-scoped
   profile map + versioned public cache invalidated automatically on any admin
   product, merchandise, category, collection, or pricing mutation.
3. Never caches customer-specific or sensitive fields (cost_price strictly omitted).
"""

import hashlib
import time
from decimal import Decimal

from django.core.cache import cache
from django.db.models import Count, IntegerField, Q, Sum, Value
from django.db.models.functions import Coalesce
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.products.models import Category, Collection, GlobalPricingProfile, Poster
from apps.products.pricing_profiles_service import get_profile_tiers_by_size
from apps.products.pricing_service import _load_global_tiers_by_size
from apps.products.pricing_version import get_pricing_version
from apps.products.serializers import CategorySerializer, PosterSerializer
from utils.rate_limiting import TokenBucketThrottle

from .models import MerchandiseCategory, MerchandiseProduct
from .serializers import MerchandiseCategorySerializer, MerchandiseProductPublicSerializer

CACHE_KEY_CATALOG_VERSION = 'peekpage:catalog_version'
PUBLIC_CACHE_TTL_SECONDS = 120


def get_catalog_version() -> str:
    try:
        cached = cache.get(CACHE_KEY_CATALOG_VERSION)
        if cached:
            return str(cached)
    except Exception:
        pass
    token = f"cv-{hashlib.sha256(get_pricing_version().encode('utf-8')).hexdigest()[:10]}"
    try:
        cache.set(CACHE_KEY_CATALOG_VERSION, token, timeout=300)
    except Exception:
        pass
    return token


def bump_catalog_version() -> str:
    token = f"cv-{hashlib.sha256(f'{timezone.now().isoformat()}|{time.time_ns()}'.encode('utf-8')).hexdigest()[:10]}"
    try:
        cache.set(CACHE_KEY_CATALOG_VERSION, token, timeout=300)
    except Exception:
        pass
    return token


def _build_profile_cache():
    """
    Loads ALL active GlobalPricingProfile objects, sizes, and tiers in a single
    prefetched query trio so PosterSerializer never hits the DB per poster (kills N+1!).
    """
    from apps.products.pricing_service import format_tier_label, money

    profiles = list(
        GlobalPricingProfile.objects.filter(is_active=True)
        .prefetch_related('sizes__tiers')
    )
    by_id = {}
    default_profile = None
    for prof in profiles:
        sizes_map = {}
        tiers_map = {}
        for gs in prof.sizes.all():
            sizes_map[gs.size_code] = gs
            active_tiers = sorted(
                [t for t in gs.tiers.all() if t.is_active],
                key=lambda t: (t.min_quantity, 1 if t.max_quantity is None else 0, t.id or 0),
            )
            tiers_map[gs.size_code] = [
                {
                    'id': t.id,
                    'min_quantity': t.min_quantity,
                    'max_quantity': t.max_quantity,
                    'label': format_tier_label(t.min_quantity, t.max_quantity),
                    'tier_price': f'{money(t.price_per_poster):.2f}',
                    'price_per_poster': f'{money(t.price_per_poster):.2f}',
                    'is_active': bool(t.is_active),
                }
                for t in active_tiers
            ]
        entry = {'profile': prof, 'sizes_map': sizes_map, 'tiers_map': tiers_map}
        by_id[prof.id] = entry
        if prof.is_default and default_profile is None:
            default_profile = entry
    if default_profile is None and profiles:
        default_profile = by_id[profiles[0].id]
    return {'by_id': by_id, 'default': default_profile}


def _normalize_poster(poster_data):
    """Converts serialized Poster dict into the unified product response shape."""
    from utils.discount import calculate_mrp_discount

    starting = poster_data.get('starting_price') or poster_data.get('base_price') or 0
    price = float(starting) if starting not in (None, '') else 0.0
    mrp = poster_data.get('mrp')
    disc = calculate_mrp_discount(mrp, starting, allow_free=True)
    orig_price = float(disc['mrp']) if disc['has_discount'] and disc['mrp'] is not None else None
    disc_pct = disc['discount_percentage'] if disc['has_discount'] else 0
    stock = int(poster_data.get('stock') or 0)
    return {
        'id': poster_data['id'],
        'product_type': 'poster',
        'name': poster_data.get('title') or '',
        'title': poster_data.get('title') or '',
        'bengali_title': poster_data.get('bengali_title') or '',
        'slug': str(poster_data['id']),
        'image': poster_data.get('image_url') or poster_data.get('image'),
        'image_url': poster_data.get('image_url') or poster_data.get('image'),
        'framed_image_url': poster_data.get('framed_image_url'),
        'price': round(price, 2),
        'original_price': round(orig_price, 2) if orig_price is not None else None,
        'discount_amount': float(disc['discount_amount']),
        'discount_percentage': int(disc_pct),
        'pricing_invalid': bool(disc['is_invalid_pricing']),
        'is_available': bool(poster_data.get('is_active', True) and stock > 0),
        'in_stock': stock > 0,
        'stock': stock,
        'category': poster_data.get('category_display') or poster_data.get('category') or 'Posters',
        'category_details': poster_data.get('category_details') or [],
        'badges': poster_data.get('badges') or [],
        'created_at': poster_data.get('created_at'),
        'is_featured': bool(poster_data.get('is_featured')),
        'is_new_arrival': bool(poster_data.get('is_new_arrival')),
        'is_best_seller': bool(poster_data.get('is_best_seller')),
        'product_specific_data': {
            'available_sizes': poster_data.get('available_sizes') or ['A4'],
            'frame_options': bool(poster_data.get('allow_framed', True)),
            'unframed_options': bool(poster_data.get('allow_unframed', True)),
            'pricing_mode': poster_data.get('pricing_mode') or 'STANDARD',
            'pricing_profile_id': poster_data.get('pricing_profile'),
            'pricing_profile_name': poster_data.get('pricing_profile_name') or '',
            'size_pricings': poster_data.get('size_pricings') or [],
            'bulk_discount_enabled': bool(poster_data.get('bulk_discount_enabled', True)),
            'allow_bulk_purchase': bool(poster_data.get('allow_bulk_purchase', True)),
            'allow_individual_purchase': bool(poster_data.get('allow_individual_purchase', True)),
            'sku': poster_data.get('sku') or '',
        },
    }


def _normalize_merchandise(merch_data):
    """Converts serialized MerchandiseProduct dict into the unified product response shape."""
    from utils.discount import calculate_mrp_discount

    raw_sell = merch_data.get('selling_price')
    price = float(raw_sell) if raw_sell not in (None, '') else 0.0
    orig = merch_data.get('original_price')
    disc = calculate_mrp_discount(orig, raw_sell, allow_free=True)
    orig_price = float(disc['mrp']) if disc['has_discount'] and disc['mrp'] is not None else None
    disc_pct = disc['discount_percentage'] if disc['has_discount'] else 0
    eff_stock = int(merch_data.get('effective_stock') or 0)
    cats = merch_data.get('category_details') or []
    cat_name = cats[0]['name'] if cats else 'Merchandise'
    return {
        'id': merch_data['id'],
        'product_type': 'merchandise',
        'name': merch_data.get('title') or '',
        'title': merch_data.get('title') or '',
        'bengali_title': '',
        'slug': merch_data.get('slug') or str(merch_data['id']),
        'image': merch_data.get('primary_image_url'),
        'image_url': merch_data.get('primary_image_url'),
        'price': round(price, 2),
        'original_price': round(orig_price, 2) if orig_price is not None else None,
        'discount_amount': float(disc['discount_amount']),
        'discount_percentage': int(disc_pct),
        'pricing_invalid': bool(disc['is_invalid_pricing']),
        'is_available': bool(merch_data.get('is_active', True) and eff_stock > 0),
        'in_stock': eff_stock > 0,
        'stock': eff_stock,
        'category': cat_name,
        'category_details': cats,
        'badges': merch_data.get('badges') or [],
        'created_at': merch_data.get('created_at'),
        'is_featured': bool(merch_data.get('is_featured')),
        'is_new_arrival': bool(merch_data.get('is_new_arrival')),
        'is_best_seller': bool(merch_data.get('is_best_seller')),
        'product_specific_data': {
            'available_variants': merch_data.get('variants') or [],
            'available_sizes': [],
            'has_variants': bool(merch_data.get('has_variants')),
            'variant_options_schema': merch_data.get('variant_options_schema') or [],
            'price_range': merch_data.get('price_range') or {'min': f'{price:.2f}', 'max': f'{price:.2f}'},
            'sku': merch_data.get('sku') or '',
            'images': merch_data.get('images') or [],
        },
    }


@method_decorator(never_cache, name='dispatch')
class UnifiedProductListView(APIView):
    """
    GET /api/products/unified/
    Unified, paginated, filterable product listing API returning BOTH posters
    and merchandise in one consistent format without duplicating DB tables.

    Query params:
    - product_type: all | poster | merchandise (default: all)
    - category: slug or id (matches poster or merchandise categories)
    - search: search title / description / sku / tags
    - featured: true
    - in_stock: true (default: false; homepage can pass true)
    - ordering: newest | price_asc | price_desc | popular (default: newest)
    - page: 1-indexed integer (default: 1)
    - page_size: 1..48 (default: 12)
    """
    permission_classes = [AllowAny]
    throttle_classes = [TokenBucketThrottle]
    token_bucket_scope = 'product_search'

    def get(self, request):
        p_type = (request.query_params.get('product_type') or 'all').strip().lower()
        if p_type not in ('all', 'poster', 'posters', 'merchandise', 'merch'):
            p_type = 'all'
        include_posters = p_type in ('all', 'poster', 'posters')
        include_merch = p_type in ('all', 'merchandise', 'merch')

        cat_param = (request.query_params.get('category') or '').strip()
        search = (request.query_params.get('search') or '').strip()
        featured_only = (request.query_params.get('featured') or '').strip().lower() in ('true', '1', 'yes')
        in_stock_only = (request.query_params.get('in_stock') or '').strip().lower() in ('true', '1', 'yes')
        ordering = (request.query_params.get('ordering') or 'newest').strip().lower()

        try:
            page = max(1, int(request.query_params.get('page', 1)))
        except (TypeError, ValueError):
            page = 1
        try:
            page_size = min(48, max(1, int(request.query_params.get('page_size', 12))))
        except (TypeError, ValueError):
            page_size = 12

        cat_ver = get_catalog_version()
        pri_ver = get_pricing_version()
        cache_raw = f"{cat_ver}|{pri_ver}|{request.get_host()}|{p_type}|{cat_param}|{search}|{featured_only}|{in_stock_only}|{ordering}|{page}|{page_size}"
        cache_key = f"peekpage:unified:{hashlib.md5(cache_raw.encode('utf-8')).hexdigest()}"
        try:
            cached = cache.get(cache_key)
            if cached is not None:
                return Response(cached, status=status.HTTP_200_OK)
        except Exception:
            pass

        profile_cache = _build_profile_cache()
        global_grouped = (
            profile_cache['default']['tiers_map']
            if profile_cache.get('default')
            else _load_global_tiers_by_size(include_inactive=False)
        )
        ctx = {
            'request': request,
            'public_only': True,
            'global_grouped': global_grouped,
            'profile_cache': profile_cache,
        }

        combined = []

        if include_posters:
            p_qs = (
                Poster.objects.filter(is_active=True, is_archived=False)
                .select_related('category_fk', 'pricing_profile')
                .prefetch_related('collection_items', 'size_pricings__tiers', 'categories', 'materials', 'custom_pricing_options')
            )
            if featured_only:
                p_qs = p_qs.filter(is_featured=True)
            if in_stock_only:
                p_qs = p_qs.filter(stock__gt=0)
            if cat_param and cat_param.lower() != 'all':
                if cat_param.isdigit():
                    p_qs = p_qs.filter(Q(categories__id=int(cat_param)) | Q(category_fk__id=int(cat_param))).distinct()
                else:
                    p_qs = p_qs.filter(
                        Q(categories__slug__iexact=cat_param)
                        | Q(category_fk__slug__iexact=cat_param)
                        | Q(category__iexact=cat_param)
                    ).distinct()
            if search:
                p_qs = p_qs.filter(
                    Q(title__icontains=search)
                    | Q(bengali_title__icontains=search)
                    | Q(description__icontains=search)
                    | Q(tags__icontains=search)
                    | Q(sku__icontains=search)
                ).distinct()
            if ordering == 'popular':
                p_qs = p_qs.annotate(
                    sold_count=Coalesce(
                        Sum('order_items__quantity', filter=Q(order_items__order__is_deleted=False)),
                        Value(0),
                        output_field=IntegerField(),
                    )
                )
            for p in p_qs:
                pdata = PosterSerializer(p, context=ctx).data
                item = _normalize_poster(pdata)
                item['_sold'] = int(getattr(p, 'sold_count', 0) or 0)
                combined.append(item)

        if include_merch:
            m_qs = (
                MerchandiseProduct.objects.filter(is_active=True, is_archived=False)
                .select_related('category')
                .prefetch_related('categories', 'images', 'variants')
            )
            if featured_only:
                m_qs = m_qs.filter(is_featured=True)
            if cat_param and cat_param.lower() != 'all':
                if cat_param.isdigit():
                    m_qs = m_qs.filter(Q(category_id=int(cat_param)) | Q(categories__id=int(cat_param))).distinct()
                else:
                    m_qs = m_qs.filter(
                        Q(category__slug__iexact=cat_param)
                        | Q(categories__slug__iexact=cat_param)
                        | Q(category__parent__slug__iexact=cat_param)
                    ).distinct()
            if search:
                m_qs = m_qs.filter(
                    Q(title__icontains=search)
                    | Q(description__icontains=search)
                    | Q(sku__icontains=search)
                ).distinct()
            if ordering == 'popular':
                m_qs = m_qs.annotate(
                    sold_count=Coalesce(
                        Sum('order_items__quantity', filter=Q(order_items__order__is_deleted=False)),
                        Value(0),
                        output_field=IntegerField(),
                    )
                )
            for m in m_qs:
                mdata = MerchandiseProductPublicSerializer(m, context=ctx).data
                item = _normalize_merchandise(mdata)
                if in_stock_only and not item['in_stock']:
                    continue
                item['_sold'] = int(getattr(m, 'sold_count', 0) or 0)
                combined.append(item)

        # Deterministic sort with unique tie-breaker so pagination NEVER duplicates items
        if ordering == 'price_asc':
            combined.sort(key=lambda x: (x['price'], x['product_type'], x['id']))
        elif ordering == 'price_desc':
            combined.sort(key=lambda x: (-x['price'], x['product_type'], x['id']))
        elif ordering == 'popular':
            combined.sort(key=lambda x: (-x['_sold'], -int(x['is_best_seller']), x['product_type'], -x['id']))
        else:
            combined.sort(key=lambda x: (x.get('created_at') or '', x['product_type'], x['id']), reverse=True)

        total_count = len(combined)
        total_pages = max(1, (total_count + page_size - 1) // page_size)
        start = (page - 1) * page_size
        end = start + page_size
        page_items = combined[start:end]
        for entry in page_items:
            entry.pop('_sold', None)

        base_url = request.build_absolute_uri(request.path)

        def _page_url(target_page):
            qp = request.query_params.copy()
            qp['page'] = str(target_page)
            qp['page_size'] = str(page_size)
            return f"{base_url}?{qp.urlencode()}"

        payload = {
            'count': total_count,
            'page': page,
            'page_size': page_size,
            'total_pages': total_pages,
            'next': _page_url(page + 1) if end < total_count else None,
            'previous': _page_url(page - 1) if page > 1 else None,
            'catalog_version': cat_ver,
            'pricing_version': pri_ver,
            'results': page_items,
        }
        try:
            cache.set(cache_key, payload, timeout=PUBLIC_CACHE_TTL_SECONDS)
        except Exception:
            pass
        return Response(payload, status=status.HTTP_200_OK)


def build_optimized_homepage_payload(request, limit=8):
    """
    Ultra-fast, N+1-free homepage payload builder:
    - Loads all active pricing profiles once via _build_profile_cache()
    - Serializes each Poster and MerchandiseProduct AT MOST ONCE per request
    - Cached by (catalog_version, pricing_version, host, limit)
    """
    cat_ver = get_catalog_version()
    pri_ver = get_pricing_version()
    cache_key = f"peekpage:homepage:{cat_ver}:{pri_ver}:{request.get_host()}:{limit}"
    try:
        cached = cache.get(cache_key)
        if cached is not None:
            return cached
    except Exception:
        pass

    profile_cache = _build_profile_cache()
    global_grouped = (
        profile_cache['default']['tiers_map']
        if profile_cache.get('default')
        else _load_global_tiers_by_size(include_inactive=False)
    )
    ctx = {
        'request': request,
        'global_grouped': global_grouped,
        'profile_cache': profile_cache,
        'public_only': True,
    }

    # Fetch ONE bounded pool of active posters + ONE bounded pool of active merchandise
    # (Eliminates 4 duplicate DB queries & 4× duplicate serialization!)
    posters = list(
        Poster.objects.filter(is_active=True, is_archived=False, stock__gt=0)
        .select_related('category_fk', 'pricing_profile')
        .prefetch_related('collection_items', 'size_pricings__tiers', 'categories', 'materials', 'custom_pricing_options')
        .annotate(
            sold_count=Coalesce(
                Sum('order_items__quantity', filter=Q(order_items__order__is_deleted=False)),
                Value(0),
                output_field=IntegerField(),
            )
        )
        .order_by('-created_at')[: max(24, limit * 3)]
    )
    merch_all = list(
        MerchandiseProduct.objects.filter(is_active=True, is_archived=False)
        .select_related('category')
        .prefetch_related('categories', 'images', 'variants')
        .annotate(
            sold_count=Coalesce(
                Sum('order_items__quantity', filter=Q(order_items__order__is_deleted=False)),
                Value(0),
                output_field=IntegerField(),
            )
        )
        .order_by('display_order', '-created_at')[: max(24, limit * 3)]
    )
    merch = [m for m in merch_all if m.total_available_stock > 0]

    # Serialize each unique record ONCE
    poster_ser_cache = {}
    merch_ser_cache = {}

    def ser_poster(p):
        if p.id not in poster_ser_cache:
            d = PosterSerializer(p, context=ctx).data
            d['product_type'] = 'POSTER'
            d['in_stock'] = (p.stock or 0) > 0
            poster_ser_cache[p.id] = d
        return poster_ser_cache[p.id]

    def ser_merch(m):
        if m.id not in merch_ser_cache:
            merch_ser_cache[m.id] = MerchandiseProductPublicSerializer(m, context=ctx).data
        return merch_ser_cache[m.id]

    # 1. Featured Posters
    feat_posters = [p for p in posters if p.is_featured][:limit]
    if len(feat_posters) < limit:
        seen = {p.id for p in feat_posters}
        feat_posters.extend([p for p in posters if p.id not in seen][: limit - len(feat_posters)])

    # 2. Featured Merchandise
    feat_merch = [m for m in merch if m.is_featured][:limit]
    if len(feat_merch) < limit:
        seen = {m.id for m in feat_merch}
        feat_merch.extend([m for m in merch if m.id not in seen][: limit - len(feat_merch)])

    # 3. Featured Products (unified mixed posters + merchandise)
    featured_products = []
    for i in range(max(len(feat_posters), len(feat_merch))):
        if i < len(feat_posters):
            featured_products.append(_normalize_poster(ser_poster(feat_posters[i])))
        if i < len(feat_merch):
            featured_products.append(_normalize_merchandise(ser_merch(feat_merch[i])))
    featured_products = featured_products[:limit]

    # 4. Latest Posters
    latest_posters = posters[:limit]

    # 5. New Arrivals (mixed)
    na_posters = [p for p in posters if p.is_new_arrival][:limit] or posters[: max(1, limit // 2)]
    na_merch = [m for m in merch if m.is_new_arrival][:limit] or merch[: max(1, limit // 2)]
    mixed_new = sorted(
        [
            *[(p.created_at, ser_poster(p)) for p in na_posters],
            *[(m.created_at, ser_merch(m)) for m in na_merch],
        ],
        key=lambda x: x[0],
        reverse=True,
    )[:limit]

    # 6. Best Sellers (real sales count + admin flag)
    bs_posters = sorted(posters, key=lambda p: (getattr(p, 'sold_count', 0), 1 if p.is_best_seller else 0), reverse=True)[: limit // 2 + 2]
    bs_merch = sorted(merch, key=lambda m: (getattr(m, 'sold_count', 0), 1 if m.is_best_seller else 0), reverse=True)[: limit // 2 + 2]
    mixed_best = sorted(
        [
            *[(getattr(p, 'sold_count', 0), 1 if p.is_best_seller else 0, ser_poster(p)) for p in bs_posters],
            *[(getattr(m, 'sold_count', 0), 1 if m.is_best_seller else 0, ser_merch(m)) for m in bs_merch],
        ],
        key=lambda x: (x[0], x[1]),
        reverse=True,
    )[:limit]

    # 7. Popular Categories (Poster + Merchandise) — annotated to kill per-category COUNT queries
    poster_cats = list(
        Category.objects.filter(is_active=True)
        .annotate(
            annotated_product_count=Count(
                'posters',
                filter=Q(posters__is_active=True, posters__is_archived=False),
                distinct=True,
            )
        )
        .order_by('display_order', 'name_en')[:8]
    )
    merch_cats = list(
        MerchandiseCategory.objects.filter(is_active=True, is_archived=False)
        .select_related('parent')
        .annotate(
            annotated_product_count=Count(
                'products',
                filter=Q(products__is_active=True, products__is_archived=False),
                distinct=True,
            ),
            annotated_children_count=Count(
                'children',
                filter=Q(children__is_active=True, children__is_archived=False),
                distinct=True,
            ),
        )
        .order_by('display_order', 'name')[:8]
    )
    popular_categories = [
        {
            **CategorySerializer(c, context=ctx).data,
            'category_type': 'POSTER',
            'name': c.name_en,
            'link': f'/shop?category={c.slug}',
        }
        for c in poster_cats
    ] + [
        {
            **MerchandiseCategorySerializer(mc, context=ctx).data,
            'category_type': 'MERCHANDISE',
            'link': f'/merchandise/category/{mc.slug}',
        }
        for mc in merch_cats
    ]

    # 8. Featured Collections (single prefetched query)
    featured_cols = list(
        Collection.objects.filter(is_active=True, show_on_home=True)
        .prefetch_related('items__poster')
        .order_by('-is_featured', 'display_order', '-created_at')[:6]
    )
    col_list = []
    for col in featured_cols:
        active_items = [ci for ci in col.items.all() if ci.poster and ci.poster.is_active and not ci.poster.is_archived]
        first_ci = active_items[0] if active_items else None
        hero = None
        for fld in (col.banner, col.thumbnail, first_ci.poster.image if first_ci else None):
            if fld:
                try:
                    hero = request.build_absolute_uri(fld.url)
                    break
                except ValueError:
                    continue
        col_list.append({
            'id': col.id,
            'product_type': 'COLLECTION',
            'slug': col.slug,
            'name': col.name_en,
            'name_en': col.name_en,
            'name_bn': col.name_bn,
            'description': col.description,
            'is_featured': col.is_featured,
            'is_bundle': col.is_bundle,
            'bundle_price': f'{col.bundle_price:.2f}' if col.bundle_price else None,
            'count': len(active_items),
            'heroImage': hero,
        })

    # 9. Recommended Products
    rec_posters = [p for p in posters if p.is_trending or p.is_featured][:4] or posters[:4]
    rec_merch = [m for m in merch if m.is_promotional or m.is_featured][:4] or merch[:4]
    recommended = []
    for i in range(max(len(rec_posters), len(rec_merch))):
        if i < len(rec_posters):
            recommended.append(ser_poster(rec_posters[i]))
        if i < len(rec_merch):
            recommended.append(ser_merch(rec_merch[i]))

    payload = {
        'catalog_version': cat_ver,
        'pricing_version': pri_ver,
        'featured_products': featured_products,
        'featured_posters': [ser_poster(p) for p in feat_posters],
        'latest_posters': [ser_poster(p) for p in latest_posters],
        'featured_merchandise': [ser_merch(m) for m in feat_merch],
        'new_arrivals': [item for _, item in mixed_new],
        'best_sellers': [item for _, _, item in mixed_best],
        'popular_categories': popular_categories,
        'poster_categories': [c for c in popular_categories if c['category_type'] == 'POSTER'],
        'merchandise_categories': [c for c in popular_categories if c['category_type'] == 'MERCHANDISE'],
        'featured_collections': col_list,
        'recommended_products': recommended[:limit],
    }
    try:
        cache.set(cache_key, payload, timeout=PUBLIC_CACHE_TTL_SECONDS)
    except Exception:
        pass
    return payload
