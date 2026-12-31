"""
Extended Product APIs
---------------------
1. Multiple Global Pricing Profiles (Admin CRUD, Duplicate, Assign Products, Safe Delete)
2. Frame Types Catalog (Future extensibility)
3. Dynamic Product Materials (Admin CRUD + Public list)
4. Product Custom Pricing Options (Admin CRUD)
5. Public Purchase Options Endpoint (Sizes, Framed/Unframed, Custom & Collection Prices)
6. Public Collections Endpoints (List & Detail with active products + collection pricing)
7. Category Product Assignment Endpoints (Search, Bulk Assign, Remove)
"""

from django.db import transaction
from django.db.models import Q
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.admin_auth.permissions import IsMongoDBAdminAuthenticated
from utils.rate_limiting import TokenBucketThrottle

from .models import (
    Category,
    Collection,
    CollectionItem,
    FrameType,
    GlobalPricingProfile,
    Poster,
    ProductCustomPricingOption,
    ProductMaterial,
)
from .pricing_profiles_service import (
    ProfilePricingError,
    build_poster_purchase_options,
    create_pricing_profile,
    duplicate_pricing_profile,
    ensure_default_profile_seeded,
    serialize_profile,
    to_decimal_money,
    update_pricing_profile,
)
from .pricing_service import _load_global_tiers_by_size
from .pricing_version import bump_pricing_version
from .serializers import PosterSerializer


# ============================================================================
# Public Storefront Endpoints
# ============================================================================

@method_decorator(never_cache, name='dispatch')
class PublicPricingProfilesView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [TokenBucketThrottle]
    token_bucket_scope = 'product_detail'

    def get(self, request):
        profiles = GlobalPricingProfile.objects.filter(is_active=True).prefetch_related('sizes__tiers')
        return Response({
            'profiles': [serialize_profile(p) for p in profiles],
        }, status=status.HTTP_200_OK)


@method_decorator(never_cache, name='dispatch')
class PublicMaterialsListView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [TokenBucketThrottle]
    token_bucket_scope = 'product_search'

    def get(self, request):
        mats = ProductMaterial.objects.filter(is_active=True).order_by('display_order', 'name')
        return Response({
            'results': [
                {'id': m.id, 'name': m.name, 'description': m.description}
                for m in mats
            ]
        }, status=status.HTTP_200_OK)


@method_decorator(never_cache, name='dispatch')
class PublicPosterPurchaseOptionsView(APIView):
    """
    GET /api/products/<pk>/purchase-options/?collection=<slug_or_id>
    Returns dynamic sizes, framed/unframed options, pricing mode, custom options,
    and valid collection-specific pricing overrides (if requested in collection context).
    """
    permission_classes = [AllowAny]
    throttle_classes = [TokenBucketThrottle]
    token_bucket_scope = 'product_detail'

    def get(self, request, pk):
        poster = (
            Poster.objects.filter(pk=pk, is_active=True, is_archived=False)
            .select_related('pricing_profile')
            .prefetch_related('size_pricings__tiers', 'custom_pricing_options', 'materials')
            .first()
        )
        if not poster:
            return Response({'error': 'Product not found.'}, status=status.HTTP_404_NOT_FOUND)

        col_param = request.query_params.get('collection') or request.query_params.get('collection_id')
        data = build_poster_purchase_options(poster, collection_slug_or_id=col_param, request=request)
        return Response(data, status=status.HTTP_200_OK)


def _abs_url(file_field, request):
    if not file_field:
        return None
    try:
        url = file_field.url
    except ValueError:
        return None
    return request.build_absolute_uri(url) if request is not None else url


@method_decorator(never_cache, name='dispatch')
class PublicCollectionListView(APIView):
    """
    GET /api/products/public-collections/
    Returns all active storefront collections with thumbnail/banner URLs and active poster counts.
    """
    permission_classes = [AllowAny]
    throttle_classes = [TokenBucketThrottle]
    token_bucket_scope = 'product_search'

    def get(self, request):
        from decimal import Decimal
        qs = Collection.objects.filter(is_active=True).prefetch_related('bundle_materials')

        featured_param = request.query_params.get('featured', '').strip().lower()
        if featured_param in ('true', '1', 'yes'):
            qs = qs.filter(is_featured=True)

        home_param = request.query_params.get('home', '').strip().lower()
        if home_param in ('true', '1', 'yes'):
            qs = qs.filter(show_on_home=True)

        bundle_only = request.query_params.get('bundle_only', '').strip().lower()
        if bundle_only in ('true', '1', 'yes'):
            qs = qs.filter(is_bundle=True)

        search = request.query_params.get('search', '').strip()
        if search:
            qs = qs.filter(
                Q(name_en__icontains=search)
                | Q(name_bn__icontains=search)
                | Q(description__icontains=search)
                | Q(bundle_description__icontains=search)
                | Q(items__poster__title__icontains=search)
                | Q(items__poster__tags__icontains=search)
            ).distinct()

        category_param = (
            request.query_params.get('categories')
            or request.query_params.get('category')
            or ''
        ).strip()
        if category_param and category_param.lower() != 'all':
            tokens = [t.strip() for t in category_param.split(',') if t.strip()]
            if tokens:
                cat_q = Q()
                for tok in tokens:
                    if tok.isdigit():
                        cat_q |= (
                            Q(items__poster__categories__id=int(tok))
                            | Q(items__poster__category_fk__id=int(tok))
                        )
                    else:
                        cat_q |= (
                            Q(items__poster__categories__slug__iexact=tok)
                            | Q(items__poster__categories__name_en__iexact=tok)
                            | Q(items__poster__category_fk__slug__iexact=tok)
                            | Q(items__poster__category_fk__name_en__iexact=tok)
                            | Q(items__poster__category__iexact=tok)
                        )
                qs = qs.filter(cat_q).distinct()

        collections = qs.order_by('display_order', '-created_at', 'name_en')
        results = []
        for col in collections:
            active_items = list(
                col.items.filter(poster__is_active=True, poster__is_archived=False)
                .select_related('poster', 'poster__category_fk')
                .prefetch_related('poster__categories')
                .order_by('display_order', 'id')
            )
            count = len(active_items)
            first_item = active_items[0] if active_items else None
            preview_images = []
            orig_total = Decimal('0.00')
            min_stock = None
            cat_slugs = set()
            cat_names = []
            seen_cat_names = set()
            for ci in active_items:
                orig_total += ci.poster.base_price or Decimal('0.00')
                if min_stock is None or ci.poster.stock < min_stock:
                    min_stock = ci.poster.stock
                img_u = _abs_url(ci.poster.image, request)
                if img_u and len(preview_images) < 6:
                    preview_images.append(img_u)
                for cat_obj in ci.poster.categories.all():
                    if cat_obj.is_active:
                        cat_slugs.add(cat_obj.slug)
                        if cat_obj.name_en not in seen_cat_names:
                            seen_cat_names.add(cat_obj.name_en)
                            cat_names.append({'slug': cat_obj.slug, 'name_en': cat_obj.name_en})
                if ci.poster.category_fk and ci.poster.category_fk.is_active:
                    cat_slugs.add(ci.poster.category_fk.slug)
                    if ci.poster.category_fk.name_en not in seen_cat_names:
                        seen_cat_names.add(ci.poster.category_fk.name_en)
                        cat_names.append({'slug': ci.poster.category_fk.slug, 'name_en': ci.poster.category_fk.name_en})

            hero_img = _abs_url(col.banner, request) or _abs_url(col.thumbnail, request) or (
                _abs_url(first_item.poster.image, request) if first_item else None
            )
            bundle_mats = [
                {'id': m.id, 'name': m.name, 'description': m.description}
                for m in col.bundle_materials.filter(is_active=True).order_by('display_order', 'name')
            ]
            effective_price = col.bundle_price if (col.bundle_price is not None and col.bundle_price > Decimal('0.00')) else orig_total
            savings_amt = max(Decimal('0.00'), orig_total - effective_price) if (col.is_bundle and effective_price > Decimal('0.00')) else Decimal('0.00')
            disc_pct = (
                int(round(savings_amt / orig_total * 100))
                if (orig_total > Decimal('0.00') and savings_amt > Decimal('0.00'))
                else 0
            )
            results.append({
                'id': col.id,
                'slug': col.slug,
                'name': col.name_en,
                'name_en': col.name_en,
                'bengaliName': col.name_bn,
                'name_bn': col.name_bn,
                'description': col.description,
                'bundle_description': col.bundle_description or '',
                'rule_type': col.rule_type,
                'is_featured': bool(col.is_featured),
                'show_on_home': bool(col.show_on_home),
                'discount_percent': str(col.discount_percent) if col.discount_percent is not None else None,
                'discount_amount': f'{savings_amt:.2f}',
                'discount_pct': disc_pct,
                'is_bundle': bool(col.is_bundle),
                'bundle_price': f'{effective_price:.2f}' if (col.is_bundle and effective_price > Decimal('0.00')) else None,
                'bundle_size_prices': col.bundle_size_prices or {},
                'allow_framed': bool(col.allow_framed),
                'allow_unframed': bool(col.allow_unframed),
                'bundle_materials': bundle_mats,
                'original_total_price': f'{orig_total:.2f}',
                'bundle_stock': min_stock if min_stock is not None else 0,
                'categories': sorted(cat_slugs),
                'category_details': cat_names,
                'thumbnail_url': _abs_url(col.thumbnail, request),
                'banner_url': _abs_url(col.banner, request),
                'preview_images': preview_images,
                'heroImage': hero_img,
                'count': count,
                'included_titles': [ci.poster.title for ci in active_items[:6]],
                'tagline': f'{count} poster{"" if count == 1 else "s"} included',
                'created_at': col.created_at.isoformat() if col.created_at else None,
            })

        ordering = request.query_params.get('ordering', '').strip().lower()
        if ordering in ('price', 'base_price'):
            results.sort(key=lambda r: Decimal(r['bundle_price'] or '0'))
        elif ordering in ('-price', '-base_price'):
            results.sort(key=lambda r: Decimal(r['bundle_price'] or '0'), reverse=True)
        elif ordering == 'title':
            results.sort(key=lambda r: (r['name_en'] or '').lower())
        elif ordering == '-title':
            results.sort(key=lambda r: (r['name_en'] or '').lower(), reverse=True)
        elif ordering == '-created_at':
            results.sort(key=lambda r: r['created_at'] or '', reverse=True)

        return Response({'results': results}, status=status.HTTP_200_OK)


@method_decorator(never_cache, name='dispatch')
class PublicCollectionDetailView(APIView):
    """
    GET /api/products/public-collections/<slug_or_id>/
    Returns collection details + strictly active & publicly visible posters
    along with bundle pricing and collection-specific overrides.
    """
    permission_classes = [AllowAny]
    throttle_classes = [TokenBucketThrottle]
    token_bucket_scope = 'product_detail'

    def get(self, request, identifier):
        from decimal import Decimal
        qs = Collection.objects.filter(is_active=True).prefetch_related('bundle_materials')
        col = qs.filter(pk=int(identifier)).first() if str(identifier).isdigit() else qs.filter(slug__iexact=identifier).first()
        if not col:
            return Response({'error': 'Collection not found.'}, status=status.HTTP_404_NOT_FOUND)

        global_grouped = None
        try:
            global_grouped = _load_global_tiers_by_size(include_inactive=False)
        except Exception:
            pass

        col_items = (
            col.items.filter(poster__is_active=True, poster__is_archived=False)
            .select_related('poster__category_fk', 'poster__pricing_profile')
            .prefetch_related(
                'poster__size_pricings__tiers',
                'poster__categories',
                'poster__materials',
                'poster__custom_pricing_options',
                'custom_materials',
            )
            .order_by('display_order', 'id')
        )

        items_payload = []
        preview_images = []
        orig_total = Decimal('0.00')
        min_stock = None
        for ci in col_items:
            poster_data = PosterSerializer(
                ci.poster,
                context={'request': request, 'global_grouped': global_grouped},
            ).data
            orig_total += ci.poster.base_price or Decimal('0.00')
            if min_stock is None or ci.poster.stock < min_stock:
                min_stock = ci.poster.stock
            if poster_data.get('image_url') and len(preview_images) < 6:
                preview_images.append(poster_data['image_url'])
            purchase_opts = build_poster_purchase_options(ci.poster, collection_slug_or_id=col.id, request=request)
            col_mats = [
                {'id': m.id, 'name': m.name, 'description': m.description}
                for m in ci.custom_materials.filter(is_active=True).order_by('display_order', 'name')
            ]
            poster_data['collection_pricing'] = {
                'collection_id': col.id,
                'collection_slug': col.slug,
                'collection_name': col.name_en,
                'custom_description': ci.custom_description or '',
                'custom_materials': col_mats,
                'custom_price': str(ci.custom_price) if ci.custom_price is not None else None,
                'custom_unframed_price': str(ci.custom_unframed_price) if ci.custom_unframed_price is not None else None,
                'custom_framed_price': str(ci.custom_framed_price) if ci.custom_framed_price is not None else None,
                'custom_size_prices': ci.custom_size_prices or {},
                'custom_options': ci.custom_options or [],
                'discount_percent': str(ci.discount_percent) if ci.discount_percent is not None else (
                    str(col.discount_percent) if col.discount_percent is not None else None
                ),
                'purchase_options': purchase_opts,
            }
            items_payload.append(poster_data)

        first_img = items_payload[0].get('image_url') if items_payload else None
        hero_img = _abs_url(col.banner, request) or _abs_url(col.thumbnail, request) or first_img
        bundle_mats = [
            {'id': m.id, 'name': m.name, 'description': m.description}
            for m in col.bundle_materials.filter(is_active=True).order_by('display_order', 'name')
        ]

        return Response({
            'id': col.id,
            'slug': col.slug,
            'name': col.name_en,
            'name_en': col.name_en,
            'bengaliName': col.name_bn,
            'name_bn': col.name_bn,
            'description': col.description,
            'bundle_description': col.bundle_description or '',
            'rule_type': col.rule_type,
            'is_featured': bool(col.is_featured),
            'show_on_home': bool(col.show_on_home),
            'discount_percent': str(col.discount_percent) if col.discount_percent is not None else None,
            'is_bundle': bool(col.is_bundle),
            'bundle_price': f'{col.bundle_price:.2f}' if col.bundle_price is not None else None,
            'bundle_size_prices': col.bundle_size_prices or {},
            'allow_framed': bool(col.allow_framed),
            'allow_unframed': bool(col.allow_unframed),
            'bundle_materials': bundle_mats,
            'original_total_price': f'{orig_total:.2f}',
            'bundle_stock': min_stock if min_stock is not None else 0,
            'thumbnail_url': _abs_url(col.thumbnail, request),
            'banner_url': _abs_url(col.banner, request),
            'preview_images': preview_images,
            'heroImage': hero_img,
            'count': len(items_payload),
            'tagline': f'{len(items_payload)} poster{"" if len(items_payload) == 1 else "s"} included',
            'items': items_payload,
        }, status=status.HTTP_200_OK)


# ============================================================================
# Admin Global Pricing Profile Endpoints
# ============================================================================

@method_decorator(never_cache, name='dispatch')
class AdminPricingProfileListCreateView(APIView):
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def get(self, request):
        ensure_default_profile_seeded()
        profiles = GlobalPricingProfile.objects.prefetch_related('sizes__tiers').all()
        return Response({
            'profiles': [serialize_profile(p, include_products=True) for p in profiles],
        }, status=status.HTTP_200_OK)

    def post(self, request):
        try:
            profile = create_pricing_profile(request.data if isinstance(request.data, dict) else {})
        except ProfilePricingError as exc:
            return Response({'error': exc.detail, 'code': exc.code}, status=exc.status_code)
        return Response(serialize_profile(profile, include_products=True), status=status.HTTP_201_CREATED)


@method_decorator(never_cache, name='dispatch')
class AdminPricingProfileDetailView(APIView):
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def get(self, request, pk):
        profile = GlobalPricingProfile.objects.prefetch_related('sizes__tiers').filter(pk=pk).first()
        if not profile:
            return Response({'error': 'Pricing profile not found.'}, status=status.HTTP_404_NOT_FOUND)
        return Response(serialize_profile(profile, include_products=True), status=status.HTTP_200_OK)

    def patch(self, request, pk):
        return self._update(request, pk)

    def put(self, request, pk):
        return self._update(request, pk)

    def _update(self, request, pk):
        profile = GlobalPricingProfile.objects.prefetch_related('sizes__tiers').filter(pk=pk).first()
        if not profile:
            return Response({'error': 'Pricing profile not found.'}, status=status.HTTP_404_NOT_FOUND)
        try:
            updated = update_pricing_profile(profile, request.data if isinstance(request.data, dict) else {})
        except ProfilePricingError as exc:
            return Response({'error': exc.detail, 'code': exc.code}, status=exc.status_code)
        return Response(serialize_profile(updated, include_products=True), status=status.HTTP_200_OK)

    @transaction.atomic
    def delete(self, request, pk):
        profile = GlobalPricingProfile.objects.select_for_update().filter(pk=pk).first()
        if not profile:
            return Response({'error': 'Pricing profile not found.'}, status=status.HTTP_404_NOT_FOUND)

        if profile.is_default:
            return Response(
                {'error': 'Cannot delete the default pricing profile. Set another profile as default first.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        assigned_count = profile.posters.filter(is_archived=False).count()
        reassign_to = request.query_params.get('reassign_to') or (
            request.data.get('reassign_to') if isinstance(request.data, dict) else None
        )
        if assigned_count > 0:
            if not reassign_to:
                return Response(
                    {
                        'error': f'Cannot delete "{profile.name}" while {assigned_count} product(s) are using it. Reassign them first.',
                        'code': 'profile_in_use',
                        'assigned_product_count': assigned_count,
                    },
                    status=status.HTTP_409_CONFLICT,
                )
            try:
                target = GlobalPricingProfile.objects.get(pk=int(reassign_to))
            except (ValueError, TypeError, GlobalPricingProfile.DoesNotExist):
                return Response({'error': 'Valid reassignment pricing profile not found.'}, status=status.HTTP_400_BAD_REQUEST)
            if target.pk == profile.pk:
                return Response({'error': 'Cannot reassign products to the same profile being deleted.'}, status=status.HTTP_400_BAD_REQUEST)
            profile.posters.update(pricing_profile=target)

        name = profile.name
        profile.delete()
        bump_pricing_version()
        return Response({'message': f'Pricing profile "{name}" deleted successfully.'}, status=status.HTTP_200_OK)


@method_decorator(never_cache, name='dispatch')
class AdminPricingProfileDuplicateView(APIView):
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def post(self, request, pk):
        source = GlobalPricingProfile.objects.prefetch_related('sizes__tiers').filter(pk=pk).first()
        if not source:
            return Response({'error': 'Pricing profile not found.'}, status=status.HTTP_404_NOT_FOUND)
        new_name = request.data.get('name') if isinstance(request.data, dict) else None
        copy = duplicate_pricing_profile(source, new_name=new_name)
        return Response(serialize_profile(copy, include_products=True), status=status.HTTP_201_CREATED)


@method_decorator(never_cache, name='dispatch')
class AdminPricingProfileAssignProductsView(APIView):
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    @transaction.atomic
    def post(self, request, pk):
        profile = GlobalPricingProfile.objects.filter(pk=pk).first()
        if not profile:
            return Response({'error': 'Pricing profile not found.'}, status=status.HTTP_404_NOT_FOUND)

        product_ids = request.data.get('product_ids', [])
        if not isinstance(product_ids, list):
            return Response({'error': 'product_ids must be a list.'}, status=status.HTTP_400_BAD_REQUEST)
        try:
            clean_ids = [int(pid) for pid in product_ids]
        except (TypeError, ValueError):
            return Response({'error': 'Invalid product ID.'}, status=status.HTTP_400_BAD_REQUEST)

        updated = Poster.objects.filter(pk__in=clean_ids).update(pricing_profile=profile)
        bump_pricing_version()
        return Response({
            'message': f'Assigned {updated} product(s) to "{profile.name}".',
            'updated': updated,
            'profile': serialize_profile(profile, include_products=True),
        }, status=status.HTTP_200_OK)


# ============================================================================
# Admin Frame Types Endpoints (Future Extensibility)
# ============================================================================

@method_decorator(never_cache, name='dispatch')
class AdminFrameTypeListCreateView(APIView):
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def get(self, request):
        ensure_default_profile_seeded()
        items = FrameType.objects.all().order_by('display_order', 'id')
        return Response({
            'frame_types': [
                {
                    'id': ft.id,
                    'code': ft.code,
                    'name': ft.name,
                    'description': ft.description,
                    'is_default': ft.is_default,
                    'is_active': ft.is_active,
                    'display_order': ft.display_order,
                }
                for ft in items
            ]
        }, status=status.HTTP_200_OK)

    def post(self, request):
        name = str(request.data.get('name') or '').strip()
        code = str(request.data.get('code') or name.upper().replace(' ', '_')).strip().upper()[:40]
        if not name or not code:
            return Response({'error': 'Name and code are required.'}, status=status.HTTP_400_BAD_REQUEST)
        if FrameType.objects.filter(code=code).exists():
            return Response({'error': f'Frame type code "{code}" already exists.'}, status=status.HTTP_400_BAD_REQUEST)
        ft = FrameType.objects.create(
            code=code,
            name=name,
            description=str(request.data.get('description') or '').strip(),
            is_default=False,
            is_active=bool(request.data.get('is_active', False)),
            display_order=int(request.data.get('display_order', 0) or 0),
        )
        return Response({
            'id': ft.id, 'code': ft.code, 'name': ft.name,
            'description': ft.description, 'is_default': ft.is_default, 'is_active': ft.is_active,
        }, status=status.HTTP_201_CREATED)


# ============================================================================
# Admin Product Materials Endpoints
# ============================================================================

@method_decorator(never_cache, name='dispatch')
class AdminMaterialListCreateView(APIView):
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def get(self, request):
        mats = ProductMaterial.objects.all().order_by('display_order', 'name')
        return Response({
            'materials': [
                {
                    'id': m.id,
                    'name': m.name,
                    'description': m.description,
                    'is_active': m.is_active,
                    'display_order': m.display_order,
                    'product_count': m.posters.filter(is_archived=False).count(),
                }
                for m in mats
            ]
        }, status=status.HTTP_200_OK)

    def post(self, request):
        name = str(request.data.get('name') or '').strip()
        if not name:
            return Response({'error': 'Material name is required.'}, status=status.HTTP_400_BAD_REQUEST)
        if ProductMaterial.objects.filter(name__iexact=name).exists():
            existing = ProductMaterial.objects.get(name__iexact=name)
            return Response(
                {'error': f'Material "{existing.name}" already exists.', 'existing': {'id': existing.id, 'name': existing.name}},
                status=status.HTTP_400_BAD_REQUEST,
            )
        mat = ProductMaterial.objects.create(
            name=name[:120],
            description=str(request.data.get('description') or '').strip(),
            is_active=bool(request.data.get('is_active', True)),
            display_order=int(request.data.get('display_order', 0) or 0),
        )
        return Response({
            'id': mat.id, 'name': mat.name, 'description': mat.description,
            'is_active': mat.is_active, 'display_order': mat.display_order, 'product_count': 0,
        }, status=status.HTTP_201_CREATED)


@method_decorator(never_cache, name='dispatch')
class AdminMaterialDetailView(APIView):
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def patch(self, request, pk):
        mat = ProductMaterial.objects.filter(pk=pk).first()
        if not mat:
            return Response({'error': 'Material not found.'}, status=status.HTTP_404_NOT_FOUND)
        if 'name' in request.data:
            new_name = str(request.data.get('name') or '').strip()
            if not new_name:
                return Response({'error': 'Material name cannot be empty.'}, status=status.HTTP_400_BAD_REQUEST)
            if ProductMaterial.objects.exclude(pk=mat.pk).filter(name__iexact=new_name).exists():
                return Response({'error': f'Material "{new_name}" already exists.'}, status=status.HTTP_400_BAD_REQUEST)
            mat.name = new_name[:120]
        if 'description' in request.data:
            mat.description = str(request.data.get('description') or '').strip()
        if 'is_active' in request.data:
            mat.is_active = bool(request.data['is_active'])
        if 'display_order' in request.data:
            mat.display_order = int(request.data.get('display_order') or 0)
        mat.save()
        return Response({
            'id': mat.id, 'name': mat.name, 'description': mat.description,
            'is_active': mat.is_active, 'display_order': mat.display_order,
        }, status=status.HTTP_200_OK)

    def delete(self, request, pk):
        mat = ProductMaterial.objects.filter(pk=pk).first()
        if not mat:
            return Response({'error': 'Material not found.'}, status=status.HTTP_404_NOT_FOUND)
        mat.delete()
        return Response({'message': 'Material deleted.'}, status=status.HTTP_200_OK)


# ============================================================================
# Admin Product Custom Pricing Options Endpoints
# ============================================================================

@method_decorator(never_cache, name='dispatch')
class AdminPosterCustomOptionsView(APIView):
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def get(self, request, pk):
        poster = Poster.objects.filter(pk=pk).first()
        if not poster:
            return Response({'error': 'Product not found.'}, status=status.HTTP_404_NOT_FOUND)
        opts = poster.custom_pricing_options.all().order_by('display_order', 'id')
        return Response({
            'options': [
                {
                    'id': o.id, 'name': o.name, 'size': o.size, 'dimensions': o.dimensions,
                    'is_framed': o.is_framed, 'frame_type': o.frame_type,
                    'price': f'{o.price:.2f}', 'is_active': o.is_active, 'display_order': o.display_order,
                }
                for o in opts
            ]
        }, status=status.HTTP_200_OK)

    def post(self, request, pk):
        poster = Poster.objects.filter(pk=pk).first()
        if not poster:
            return Response({'error': 'Product not found.'}, status=status.HTTP_404_NOT_FOUND)
        name = str(request.data.get('name') or '').strip()
        size = str(request.data.get('size') or 'A4').strip().upper()
        if not name:
            return Response({'error': 'Option name is required.'}, status=status.HTTP_400_BAD_REQUEST)
        try:
            price = to_decimal_money(request.data.get('price'), field_label='Option price', allow_zero=False)
        except ProfilePricingError as exc:
            return Response({'error': exc.detail}, status=status.HTTP_400_BAD_REQUEST)
        opt = ProductCustomPricingOption.objects.create(
            poster=poster,
            name=name[:100],
            size=size[:20],
            dimensions=str(request.data.get('dimensions') or '').strip()[:100],
            is_framed=bool(request.data.get('is_framed', False)),
            frame_type=str(request.data.get('frame_type') or '').strip()[:60],
            price=price,
            is_active=bool(request.data.get('is_active', True)),
            display_order=int(request.data.get('display_order', 0) or 0),
        )
        return Response({
            'id': opt.id, 'name': opt.name, 'size': opt.size, 'dimensions': opt.dimensions,
            'is_framed': opt.is_framed, 'frame_type': opt.frame_type,
            'price': f'{opt.price:.2f}', 'is_active': opt.is_active, 'display_order': opt.display_order,
        }, status=status.HTTP_201_CREATED)


@method_decorator(never_cache, name='dispatch')
class AdminPosterCustomOptionDetailView(APIView):
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def patch(self, request, pk, opt_id):
        opt = ProductCustomPricingOption.objects.filter(pk=opt_id, poster_id=pk).first()
        if not opt:
            return Response({'error': 'Custom option not found.'}, status=status.HTTP_404_NOT_FOUND)
        if 'name' in request.data:
            opt.name = str(request.data.get('name') or '').strip()[:100]
        if 'size' in request.data:
            opt.size = str(request.data.get('size') or '').strip().upper()[:20]
        if 'dimensions' in request.data:
            opt.dimensions = str(request.data.get('dimensions') or '').strip()[:100]
        if 'is_framed' in request.data:
            opt.is_framed = bool(request.data['is_framed'])
        if 'frame_type' in request.data:
            opt.frame_type = str(request.data.get('frame_type') or '').strip()[:60]
        if 'price' in request.data:
            try:
                opt.price = to_decimal_money(request.data.get('price'), field_label='Option price', allow_zero=False)
            except ProfilePricingError as exc:
                return Response({'error': exc.detail}, status=status.HTTP_400_BAD_REQUEST)
        if 'is_active' in request.data:
            opt.is_active = bool(request.data['is_active'])
        if 'display_order' in request.data:
            opt.display_order = int(request.data.get('display_order') or 0)
        opt.save()
        return Response({
            'id': opt.id, 'name': opt.name, 'size': opt.size, 'dimensions': opt.dimensions,
            'is_framed': opt.is_framed, 'frame_type': opt.frame_type,
            'price': f'{opt.price:.2f}', 'is_active': opt.is_active, 'display_order': opt.display_order,
        }, status=status.HTTP_200_OK)

    def delete(self, request, pk, opt_id):
        opt = ProductCustomPricingOption.objects.filter(pk=opt_id, poster_id=pk).first()
        if not opt:
            return Response({'error': 'Custom option not found.'}, status=status.HTTP_404_NOT_FOUND)
        opt.delete()
        return Response({'message': 'Custom pricing option deleted.'}, status=status.HTTP_200_OK)


# ============================================================================
# Admin Category Product Management (Search, Bulk Assign, Remove)
# ============================================================================

@method_decorator(never_cache, name='dispatch')
class AdminCategoryProductsView(APIView):
    """
    GET  /api/admin-portal/categories/<pk>/products/ — List assigned & searchable products
    POST /api/admin-portal/categories/<pk>/products/ — Bulk assign or remove products
         Body: { "action": "assign"|"remove", "product_ids": [1, 2, 3] }
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def get(self, request, pk):
        cat = Category.objects.filter(pk=pk).first()
        if not cat:
            return Response({'error': 'Category not found.'}, status=status.HTTP_404_NOT_FOUND)

        assigned_qs = Poster.objects.filter(
            Q(categories=cat) | Q(category_fk=cat),
            is_archived=False,
        ).distinct().order_by('title')

        search = request.query_params.get('search', '').strip()
        all_qs = Poster.objects.filter(is_archived=False).order_by('title')
        if search:
            all_qs = all_qs.filter(Q(title__icontains=search) | Q(bengali_title__icontains=search) | Q(sku__icontains=search))

        def serialize_mini(p):
            return {
                'id': p.id,
                'title': p.title,
                'bengali_title': p.bengali_title,
                'sku': p.sku,
                'category': p.category,
                'is_active': p.is_active,
                'image_url': _abs_url(p.image, request),
            }

        assigned_ids = list(assigned_qs.values_list('id', flat=True))
        return Response({
            'category_id': cat.id,
            'category_name': cat.name_en,
            'assigned_count': len(assigned_ids),
            'assigned_ids': assigned_ids,
            'assigned_products': [serialize_mini(p) for p in assigned_qs],
            'available_products': [serialize_mini(p) for p in all_qs[:150]],
        }, status=status.HTTP_200_OK)

    @transaction.atomic
    def post(self, request, pk):
        cat = Category.objects.filter(pk=pk).first()
        if not cat:
            return Response({'error': 'Category not found.'}, status=status.HTTP_404_NOT_FOUND)

        action = str(request.data.get('action') or 'assign').strip().lower()
        raw_ids = request.data.get('product_ids', [])
        if not isinstance(raw_ids, list) or not raw_ids:
            return Response({'error': 'Provide a non-empty list of product_ids.'}, status=status.HTTP_400_BAD_REQUEST)
        try:
            product_ids = list({int(pid) for pid in raw_ids})
        except (TypeError, ValueError):
            return Response({'error': 'Invalid product ID.'}, status=status.HTTP_400_BAD_REQUEST)

        posters = list(Poster.objects.filter(pk__in=product_ids, is_archived=False))
        if action == 'remove':
            for poster in posters:
                poster.categories.remove(cat)
                if poster.category_fk_id == cat.id:
                    fallback = poster.categories.first()
                    poster.category_fk = fallback
                    if fallback:
                        poster.category = fallback.name_en
                    poster.save(update_fields=['category_fk', 'category', 'updated_at'])
            msg = f'Removed {len(posters)} product(s) from "{cat.name_en}".'
        else:
            for poster in posters:
                poster.categories.add(cat)
                if not poster.category_fk_id:
                    poster.category_fk = cat
                    poster.category = cat.name_en
                    poster.save(update_fields=['category_fk', 'category', 'updated_at'])
            msg = f'Assigned {len(posters)} product(s) to "{cat.name_en}".'

        return Response({'message': msg, 'updated_count': len(posters)}, status=status.HTTP_200_OK)
