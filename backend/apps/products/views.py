"""
Poster Views
------------
Handles public storefront listings and administrative product management.
"""

import csv
import uuid
from io import StringIO

from django.db import models as django_models, transaction
from django.db.models import Q
from django.http import HttpResponse
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from rest_framework import generics, status, serializers
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.pagination import PageNumberPagination
from rest_framework.views import APIView

from .models import Poster, Category, Collection, CollectionItem
from .serializers import (
    PosterSerializer,
    CategorySerializer,
    CategoryCreateUpdateSerializer,
    CollectionSerializer,
    CollectionCreateUpdateSerializer,
)
from .pricing_service import (
    PricingCalculationError,
    PricingValidationError,
    _load_global_tiers_by_size,
    bulk_update_poster_pricing,
    calculate_cart_pricing,
    calculate_poster_price,
    copy_poster_pricing,
    get_default_pricing_payload,
    get_global_pricing_table,
    serialize_cart_pricing_breakdown,
    serialize_price_breakdown,
    serialize_size_pricings,
    sync_poster_pricing,
    update_global_pricing_table,
)
from .pricing_version import get_pricing_version
from apps.admin_auth.permissions import IsMongoDBAdminAuthenticated
from utils.rate_limiting import TokenBucketThrottle


# ============================================================================
# Public Storefront Views
# ============================================================================

class PosterPagination(PageNumberPagination):
    page_size = 12
    page_size_query_param = 'page_size'
    max_page_size = 100


@method_decorator(never_cache, name='dispatch')
class PublicPosterListView(generics.ListAPIView):
    """
    GET /api/products/ - List public product catalog.
    Supports optional ?ids=1,2,3 to fetch fresh pricing/metadata for cart items.
    """
    permission_classes = [AllowAny]
    serializer_class = PosterSerializer
    pagination_class = PosterPagination
    throttle_classes = [TokenBucketThrottle]
    token_bucket_scope = 'product_search'

    def get_serializer_context(self):
        context = super().get_serializer_context()
        try:
            from apps.merchandise.unified_views import _build_profile_cache
            profile_cache = _build_profile_cache()
            context['profile_cache'] = profile_cache
            context['global_grouped'] = (
                profile_cache['default']['tiers_map']
                if profile_cache.get('default')
                else _load_global_tiers_by_size(include_inactive=False)
            )
        except Exception:
            try:
                context['global_grouped'] = _load_global_tiers_by_size(include_inactive=False)
            except Exception:
                context['global_grouped'] = None
        return context

    def get_queryset(self):
        queryset = (
            Poster.objects.filter(is_active=True, is_archived=False)
            .select_related('category_fk', 'pricing_profile')
            .prefetch_related('collection_items', 'size_pricings__tiers', 'categories', 'materials', 'custom_pricing_options')
        )

        ids_param = self.request.query_params.get('ids', '').strip()
        if ids_param:
            parsed_ids = []
            for raw in ids_param.split(','):
                raw = raw.strip()
                if raw.isdigit():
                    parsed_ids.append(int(raw))
            if parsed_ids:
                queryset = queryset.filter(pk__in=parsed_ids[:50])
            else:
                return queryset.none()

        # Supports single or comma-separated multi-category filter via ?category= or ?categories=
        raw_cat_filter = (
            self.request.query_params.get('categories')
            or self.request.query_params.get('category')
            or ''
        ).strip()
        if raw_cat_filter and raw_cat_filter.lower() != 'all':
            cat_tokens = [tok.strip() for tok in raw_cat_filter.split(',') if tok.strip()]
            if cat_tokens:
                cat_q = Q()
                for tok in cat_tokens:
                    if tok.isdigit():
                        cat_q |= (
                            Q(categories__id=int(tok), categories__is_active=True)
                            | Q(category_fk__id=int(tok), category_fk__is_active=True)
                        )
                    else:
                        cat_q |= (
                            Q(categories__slug__iexact=tok, categories__is_active=True)
                            | Q(categories__name_en__iexact=tok, categories__is_active=True)
                            | Q(category_fk__slug__iexact=tok, category_fk__is_active=True)
                            | Q(category_fk__name_en__iexact=tok, category_fk__is_active=True)
                            | Q(category__iexact=tok)
                        )
                queryset = queryset.filter(cat_q).distinct()

        search = self.request.query_params.get('search', '').strip()
        if search:
            queryset = queryset.filter(
                Q(title__icontains=search)
                | Q(bengali_title__icontains=search)
                | Q(description__icontains=search)
                | Q(tags__icontains=search)
                | Q(categories__name_en__icontains=search)
            ).distinct()

        collection_slug = self.request.query_params.get('collection')
        if collection_slug:
            queryset = queryset.filter(collection_items__collection__slug=collection_slug).distinct()

        ordering = self.request.query_params.get('ordering', '').strip()
        allowed_ordering = {
            'base_price': 'base_price',
            '-base_price': '-base_price',
            'created_at': 'created_at',
            '-created_at': '-created_at',
            'title': 'title',
            '-title': '-title',
        }
        return queryset.order_by(allowed_ordering.get(ordering, '-created_at'))


@method_decorator(never_cache, name='dispatch')
class PublicCategoryListView(generics.ListAPIView):
    """
    GET /api/products/public-categories/
    Public read-only list of ACTIVE product categories with live active product counts.
    """
    permission_classes = [AllowAny]
    serializer_class = CategorySerializer
    pagination_class = None
    throttle_classes = [TokenBucketThrottle]
    token_bucket_scope = 'product_search'

    def get_serializer_context(self):
        context = super().get_serializer_context()
        context['public_only'] = True
        return context

    def get_queryset(self):
        from django.db.models import Count
        return (
            Category.objects.filter(is_active=True)
            .annotate(
                annotated_product_count=Count(
                    'posters',
                    filter=Q(posters__is_active=True, posters__is_archived=False),
                    distinct=True,
                )
            )
            .order_by('display_order', 'name_en')
        )


@method_decorator(never_cache, name='dispatch')
class PublicPosterDetailView(generics.RetrieveAPIView):
    """
    GET /api/products/<pk>/ - Product detail view.
    """
    permission_classes = [AllowAny]
    serializer_class = PosterSerializer
    queryset = (
        Poster.objects.filter(is_active=True, is_archived=False)
        .select_related('category_fk', 'pricing_profile')
        .prefetch_related('collection_items', 'size_pricings__tiers', 'categories', 'materials', 'custom_pricing_options')
    )
    throttle_classes = [TokenBucketThrottle]
    token_bucket_scope = 'product_detail'

    def get_serializer_context(self):
        context = super().get_serializer_context()
        try:
            from apps.merchandise.unified_views import _build_profile_cache
            profile_cache = _build_profile_cache()
            context['profile_cache'] = profile_cache
            context['global_grouped'] = (
                profile_cache['default']['tiers_map']
                if profile_cache.get('default')
                else _load_global_tiers_by_size(include_inactive=False)
            )
        except Exception:
            try:
                context['global_grouped'] = _load_global_tiers_by_size(include_inactive=False)
            except Exception:
                context['global_grouped'] = None
        return context


@method_decorator(never_cache, name='dispatch')
class PublicGlobalPricingView(APIView):
    """
    GET /api/products/global-pricing/
    Returns the active shared global pricing table (A5, A4, A3) for standard posters.
    """
    permission_classes = [AllowAny]
    throttle_classes = [TokenBucketThrottle]
    token_bucket_scope = 'product_detail'

    def get(self, request):
        return Response({
            'currency': 'INR',
            'currency_symbol': '₹',
            'pricing_version': get_pricing_version(),
            'fetched_at': timezone.now().isoformat(),
            'size_pricings': get_global_pricing_table(include_inactive=False),
        }, status=status.HTTP_200_OK)


@method_decorator(never_cache, name='dispatch')
class PublicCalculatePriceView(APIView):
    """
    POST /api/products/calculate-price/
    POST /api/pricing/calculate/
    Centralised server-side price quote endpoint for a poster (or merchandise item).
    Supports size, quantity, framed/unframed selection, custom option, collection context,
    and optional `cart_size_quantity` (other eligible STANDARD posters of same profile+size in bag).
    Never trusts frontend-submitted prices.
    """
    permission_classes = [AllowAny]
    throttle_classes = [TokenBucketThrottle]
    token_bucket_scope = 'product_detail'

    def post(self, request):
        product_type = str(request.data.get('product_type') or 'POSTER').strip().upper()
        if product_type == 'MERCHANDISE':
            from apps.merchandise.services import MerchandisePricingError, calculate_merchandise_quote
            merch_id = request.data.get('merchandise_product_id') or request.data.get('product_id')
            variant_id = request.data.get('merchandise_variant_id') or request.data.get('variant_id')
            quantity = request.data.get('quantity', 1)
            try:
                quote = calculate_merchandise_quote(merch_id, variant_id=variant_id, quantity=quantity)
            except MerchandisePricingError as exc:
                return Response({'error': exc.detail, 'code': exc.code}, status=exc.status_code)
            return Response(quote, status=status.HTTP_200_OK)

        poster_id = request.data.get('poster_id') or request.data.get('product_id')
        size = request.data.get('size', 'A4')
        quantity = request.data.get('quantity', 1)
        cart_size_qty = request.data.get('cart_size_quantity', 0)
        is_framed = request.data.get('is_framed', False)
        frame_type = request.data.get('frame_type', 'None')
        custom_option_id = request.data.get('custom_option_id')
        collection_id = request.data.get('collection_id')
        collection_option_name = request.data.get('collection_option_name', '')

        if isinstance(is_framed, str):
            is_framed = is_framed.strip().lower() in ('true', '1', 'yes', 'on')
        else:
            is_framed = bool(is_framed)

        try:
            breakdown = calculate_poster_price(
                poster_id,
                size,
                quantity,
                existing_cart_qty_for_size=cart_size_qty,
                is_framed=is_framed,
                frame_type=str(frame_type or 'None'),
                custom_option_id=int(custom_option_id) if custom_option_id not in (None, '') else None,
                collection_id=int(collection_id) if collection_id not in (None, '') else None,
                collection_option_name=str(collection_option_name or ''),
                enforce_active=True,
            )
        except (ValueError, TypeError):
            return Response(
                {'error': 'Invalid option or collection identifier.', 'code': 'invalid_identifier'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except PricingCalculationError as exc:
            return Response(
                {'error': exc.detail, 'code': exc.code},
                status=exc.status_code,
            )
        return Response(serialize_price_breakdown(breakdown), status=status.HTTP_200_OK)


@method_decorator(never_cache, name='dispatch')
class PublicCalculateCartPricingView(APIView):
    """
    POST /api/products/calculate-cart-pricing/
    Authoritative mixed-design cart pricing endpoint.
    Groups eligible STANDARD posters by size across designs and keeps SPECIAL posters fixed.
    """
    permission_classes = [AllowAny]
    throttle_classes = [TokenBucketThrottle]
    token_bucket_scope = 'product_detail'

    def post(self, request):
        items = request.data.get('items', [])
        if not isinstance(items, list):
            return Response({'error': 'Items must be a list.'}, status=status.HTTP_400_BAD_REQUEST)
        if len(items) > 30:
            return Response({'error': 'A cart can contain at most 30 line items.'}, status=status.HTTP_400_BAD_REQUEST)

        try:
            result = calculate_cart_pricing(items, enforce_active=True)
        except PricingCalculationError as exc:
            return Response(
                {'error': exc.detail, 'code': exc.code},
                status=exc.status_code,
            )
        return Response(serialize_cart_pricing_breakdown(result), status=status.HTTP_200_OK)


# ============================================================================
# Admin Management Views
# ============================================================================

LOW_STOCK_THRESHOLD = 5  # Default fallback if no product-specific threshold


class AdminPosterPagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = 'page_size'
    max_page_size = 100


def _write_audit(admin_username, action, extra=None):
    """Write a MongoDB audit log entry, swallowing failures silently."""
    try:
        from apps.admin_auth.mongo import get_admin_logs_collection
        doc = {
            'admin': admin_username,
            'action': action,
            'timestamp': timezone.now(),
        }
        if extra:
            doc.update(extra)
        get_admin_logs_collection().insert_one(doc)
    except Exception:
        pass


@method_decorator(never_cache, name='dispatch')
class AdminPosterListCreateView(generics.ListCreateAPIView):
    """
    GET  /api/products/manage/ - List all products (admin).
    POST /api/products/manage/ - Create new product.

    Filters: status (active|inactive|archived|all), category, search, featured, new_arrival, best_seller
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]
    serializer_class = PosterSerializer
    pagination_class = AdminPosterPagination

    def get_serializer_context(self):
        context = super().get_serializer_context()
        context['include_disabled_pricing'] = True
        try:
            context['global_grouped'] = _load_global_tiers_by_size(include_inactive=False)
        except Exception:
            context['global_grouped'] = None
        return context

    def get_queryset(self):
        qs = (
            Poster.objects.select_related('category_fk', 'pricing_profile')
            .prefetch_related('collection_items', 'size_pricings__tiers', 'categories', 'materials', 'custom_pricing_options')
            .order_by('-created_at')
        )

        pricing_mode_filter = self.request.query_params.get('pricing_mode', '').strip().upper()
        if pricing_mode_filter in (Poster.PRICING_MODE_STANDARD, Poster.PRICING_MODE_SPECIAL):
            qs = qs.filter(pricing_mode=pricing_mode_filter)

        status_filter = self.request.query_params.get('status', 'all').strip().lower()
        if status_filter == 'active':
            qs = qs.filter(is_active=True, is_archived=False)
        elif status_filter == 'inactive':
            qs = qs.filter(is_active=False, is_archived=False)
        elif status_filter == 'archived':
            qs = qs.filter(is_archived=True)
        else:
            qs = qs.filter(is_archived=False)  # default: exclude archived

        category_filter = self.request.query_params.get('category', '').strip()
        if category_filter:
            if category_filter.isdigit():
                qs = qs.filter(Q(categories__id=int(category_filter)) | Q(category_fk__id=int(category_filter))).distinct()
            else:
                qs = qs.filter(
                    Q(category__iexact=category_filter) |
                    Q(category_fk__slug__iexact=category_filter) |
                    Q(category_fk__name_en__iexact=category_filter) |
                    Q(categories__slug__iexact=category_filter) |
                    Q(categories__name_en__iexact=category_filter)
                ).distinct()

        search = self.request.query_params.get('search', '').strip()
        if search:
            qs = qs.filter(
                Q(title__icontains=search) |
                Q(bengali_title__icontains=search) |
                Q(sku__icontains=search) |
                Q(tags__icontains=search)
            ).distinct()

        for flag in ('featured', 'new_arrival', 'best_seller', 'trending', 'limited_edition', 'on_sale'):
            val = self.request.query_params.get(flag, '').strip().lower()
            if val == 'true':
                qs = qs.filter(**{f'is_{flag}': True})

        return qs

    def list(self, request, *args, **kwargs):
        response = super().list(request, *args, **kwargs)
        # Expose the global low-stock threshold in a header for the frontend
        threshold = LOW_STOCK_THRESHOLD
        response['X-Low-Stock-Threshold'] = str(threshold)
        return response

    def perform_create(self, serializer):
        poster = serializer.save()
        try:
            from apps.merchandise.unified_views import bump_catalog_version
            bump_catalog_version()
        except Exception:
            pass
        _write_audit(self.request.admin_user['username'], 'PRODUCT_CREATED', {
            'poster_id': poster.id,
            'poster_title': poster.title,
        })


@method_decorator(never_cache, name='dispatch')
class AdminPosterDetailView(generics.RetrieveUpdateDestroyAPIView):
    """
    GET    /api/products/manage/<pk>/ - Get product details.
    PATCH  /api/products/manage/<pk>/ - Update product.
    DELETE /api/products/manage/<pk>/ - Archive product (soft delete).
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]
    serializer_class = PosterSerializer

    def get_serializer_context(self):
        context = super().get_serializer_context()
        context['include_disabled_pricing'] = True
        try:
            context['global_grouped'] = _load_global_tiers_by_size(include_inactive=False)
        except Exception:
            context['global_grouped'] = None
        return context

    def get_queryset(self):
        return (
            Poster.objects.select_related('category_fk', 'pricing_profile')
            .prefetch_related('collection_items', 'size_pricings__tiers', 'categories', 'materials', 'custom_pricing_options')
        )

    def perform_update(self, serializer):
        poster = serializer.save()
        try:
            from apps.merchandise.unified_views import bump_catalog_version
            bump_catalog_version()
        except Exception:
            pass
        _write_audit(self.request.admin_user['username'], 'PRODUCT_UPDATED', {
            'poster_id': poster.id,
            'poster_title': poster.title,
        })

    def perform_destroy(self, instance):
        """Archive (soft-delete) the product."""
        poster_id = instance.id
        poster_title = instance.title
        _write_audit(self.request.admin_user['username'], 'PRODUCT_DELETED', {
            'poster_id': poster_id,
            'poster_title': poster_title,
        })
        # Archive instead of hard delete to preserve order history
        instance.is_archived = True
        instance.is_active = False
        instance.save(update_fields=['is_archived', 'is_active', 'updated_at'])
        try:
            from apps.merchandise.unified_views import bump_catalog_version
            bump_catalog_version()
        except Exception:
            pass

    @transaction.atomic
    def destroy(self, request, *args, **kwargs):
        """Archive (soft-delete) the product and move it to the centralized Recycle Bin."""
        from apps.recycle_bin.services import record_recycle_entry

        instance = self.get_object()
        if instance.is_archived:
            return Response(
                {'error': 'This product is already in the Recycle Bin.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        was_active = instance.is_active
        admin_username = request.admin_user['username']
        instance.is_archived = True
        instance.is_active = False
        instance.save(update_fields=['is_archived', 'is_active', 'updated_at'])
        try:
            from apps.merchandise.unified_views import bump_catalog_version
            bump_catalog_version()
        except Exception:
            pass

        entry = record_recycle_entry(
            item_type='PRODUCT',
            original_id=instance.id,
            item_name=instance.title,
            original_section='Products',
            deleted_by=admin_username,
            metadata={
                'title': instance.title,
                'category': instance.category or '',
                'price': str(instance.base_price),
                'was_active': was_active,
            },
        )

        msg = f'Product "{instance.title}" moved to the Recycle Bin.'
        _write_audit(admin_username, 'PRODUCT_MOVED_TO_RECYCLE_BIN', {
            'poster_id': instance.id,
            'poster_title': instance.title,
            'record_type': 'Poster',
            'record_id': str(instance.id),
        })

        return Response({
            'detail': msg,
            'message': msg,
            'recycle_bin_entry_id': entry.id,
        }, status=status.HTTP_200_OK)


# ============================================================================
# Product Actions: Duplicate, Archive, Activate, Remove Image, CSV
# ============================================================================

@method_decorator(never_cache, name='dispatch')
class AdminPosterDuplicateView(APIView):
    """
    POST /api/products/manage/<pk>/duplicate/
    Creates a copy of the poster with "(Copy)" appended to the title,
    no image, is_active=False, stock=0.
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def post(self, request, pk):
        try:
            original = Poster.objects.get(pk=pk)
        except Poster.DoesNotExist:
            return Response({'error': 'Product not found.', 'code': 'not_found'}, status=status.HTTP_404_NOT_FOUND)

        copy = Poster.objects.create(
            title=f"{original.title} (Copy)",
            bengali_title=original.bengali_title,
            description=original.description,
            description_bn=getattr(original, 'description_bn', ''),
            sku='',  # SKU must be unique; leave blank for the admin to fill
            tags=getattr(original, 'tags', ''),
            category=original.category,
            category_fk=original.category_fk,
            image=original.image,  # Shares the same image file reference
            image_alt=getattr(original, 'image_alt', ''),
            base_price=original.base_price,
            mrp=getattr(original, 'mrp', None),
            cost_price=getattr(original, 'cost_price', None),
            stock=0,
            low_stock_threshold=getattr(original, 'low_stock_threshold', 5),
            is_active=False,
            is_archived=False,
            is_featured=False,
            is_new_arrival=False,
            is_best_seller=False,
        )
        try:
            copy_poster_pricing(original, copy)
        except Exception:
            pass
        _write_audit(request.admin_user['username'], 'PRODUCT_DUPLICATED', {
            'original_id': original.id,
            'copy_id': copy.id,
            'poster_title': original.title,
        })
        serializer = PosterSerializer(copy, context={'request': request, 'include_disabled_pricing': True})
        return Response(serializer.data, status=status.HTTP_201_CREATED)


@method_decorator(never_cache, name='dispatch')
class AdminPricingDefaultsView(APIView):
    """
    GET /api/products/manage/pricing-defaults/
    Returns the initial default poster pricing structure (A5, A4, A3) from the backend
    so the admin panel never has to hardcode prices.
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def get(self, request):
        return Response({
            'currency': 'INR',
            'currency_symbol': '₹',
            'size_pricings': get_default_pricing_payload(),
        }, status=status.HTTP_200_OK)


@method_decorator(never_cache, name='dispatch')
class AdminPosterPricingDetailView(APIView):
    """
    GET       /api/products/manage/<pk>/pricing/ — Fetch full size & tier pricing config.
    PUT/PATCH /api/products/manage/<pk>/pricing/ — Update dynamic size & tier pricing config.
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def _get_poster(self, pk):
        return (
            Poster.objects.prefetch_related('size_pricings__tiers')
            .filter(pk=pk)
            .first()
        )

    def _serialize(self, poster):
        fresh_global = _load_global_tiers_by_size(include_inactive=False)
        size_pricings = serialize_size_pricings(
            poster,
            include_disabled=True,
            global_grouped=fresh_global,
        )
        enabled = [sp for sp in size_pricings if sp.get('is_enabled')]
        available_sizes = [sp['size'] for sp in enabled] or ['A4']
        starting_price = (
            f"{min(float(sp['base_price']) for sp in enabled):.2f}"
            if enabled else f'{poster.base_price:.2f}'
        )
        return {
            'poster_id': poster.id,
            'poster_title': poster.title,
            'base_price': f'{poster.base_price:.2f}',
            'starting_price': starting_price,
            'available_sizes': available_sizes,
            'pricing_mode': poster.pricing_mode,
            'bulk_discount_enabled': poster.bulk_discount_enabled,
            'allow_individual_purchase': poster.allow_individual_purchase,
            'allow_bulk_purchase': poster.allow_bulk_purchase,
            'size_pricings': size_pricings,
            'updated_at': poster.updated_at.isoformat() if poster.updated_at else None,
        }

    def get(self, request, pk):
        poster = self._get_poster(pk)
        if not poster:
            return Response({'error': 'Product not found.', 'code': 'not_found'}, status=status.HTTP_404_NOT_FOUND)
        return Response(self._serialize(poster), status=status.HTTP_200_OK)

    def put(self, request, pk):
        return self._update(request, pk)

    def patch(self, request, pk):
        return self._update(request, pk)

    def _update(self, request, pk):
        poster = self._get_poster(pk)
        if not poster:
            return Response({'error': 'Product not found.', 'code': 'not_found'}, status=status.HTTP_404_NOT_FOUND)

        if not isinstance(request.data, dict):
            return Response({'error': 'Invalid request body.'}, status=status.HTTP_400_BAD_REQUEST)

        size_pricings = request.data.get('size_pricings')
        if size_pricings is None:
            return Response(
                {'error': 'size_pricings is required.', 'code': 'missing_size_pricings'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        pricing_mode = request.data.get('pricing_mode')
        bulk_enabled = request.data.get('bulk_discount_enabled')
        allow_individual = request.data.get('allow_individual_purchase')
        allow_bulk = request.data.get('allow_bulk_purchase')
        confirm_unusual = bool(request.data.get('confirm_unusual_pricing', False))

        for field_name, val in (
            ('bulk_discount_enabled', bulk_enabled),
            ('allow_individual_purchase', allow_individual),
            ('allow_bulk_purchase', allow_bulk),
        ):
            if val is not None and not isinstance(val, bool):
                return Response({'error': f'`{field_name}` must be a boolean.'}, status=status.HTTP_400_BAD_REQUEST)

        try:
            _, warnings = sync_poster_pricing(
                poster,
                size_pricings,
                pricing_mode=pricing_mode,
                bulk_discount_enabled=bulk_enabled,
                allow_individual_purchase=allow_individual,
                allow_bulk_purchase=allow_bulk,
                confirm_unusual_pricing=confirm_unusual,
            )
        except PricingValidationError as exc:
            body = {'error': exc.detail, 'code': exc.code}
            if exc.warnings:
                body['warnings'] = exc.warnings
            return Response(body, status=status.HTTP_400_BAD_REQUEST)

        _write_audit(request.admin_user['username'], 'PRODUCT_PRICING_UPDATED', {
            'poster_id': poster.id,
            'poster_title': poster.title,
            'pricing_mode': poster.pricing_mode,
            'base_price': str(poster.base_price),
            'bulk_discount_enabled': poster.bulk_discount_enabled,
        })

        refreshed = self._get_poster(pk)
        payload = self._serialize(refreshed)
        if warnings:
            payload['warnings'] = warnings
        return Response(payload, status=status.HTTP_200_OK)


@method_decorator(never_cache, name='dispatch')
class AdminGlobalPricingView(APIView):
    """
    GET       /api/products/manage/global-pricing/ — View shared global pricing table.
    PUT/PATCH /api/products/manage/global-pricing/ — Update global table (does not touch SPECIAL products).
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def get(self, request):
        return Response({
            'currency': 'INR',
            'currency_symbol': '₹',
            'size_pricings': get_global_pricing_table(include_inactive=True),
        }, status=status.HTTP_200_OK)

    def put(self, request):
        return self._save(request)

    def patch(self, request):
        return self._save(request)

    def _save(self, request):
        if not isinstance(request.data, dict):
            return Response({'error': 'Invalid request body.'}, status=status.HTTP_400_BAD_REQUEST)
        sizes_payload = request.data.get('size_pricings')
        confirm_unusual = bool(request.data.get('confirm_unusual_pricing', False))
        try:
            updated_table, warnings = update_global_pricing_table(
                sizes_payload,
                confirm_unusual_pricing=confirm_unusual,
            )
        except PricingValidationError as exc:
            body = {'error': exc.detail, 'code': exc.code}
            if exc.warnings:
                body['warnings'] = exc.warnings
            return Response(body, status=status.HTTP_400_BAD_REQUEST)

        _write_audit(request.admin_user['username'], 'GLOBAL_PRICING_UPDATED', {
            'sizes_updated': [e['size'] for e in updated_table],
        })
        payload = {
            'currency': 'INR',
            'currency_symbol': '₹',
            'size_pricings': updated_table,
            'message': 'Global pricing table updated for all Standard Global Pricing posters.',
        }
        if warnings:
            payload['warnings'] = warnings
        return Response(payload, status=status.HTTP_200_OK)


@method_decorator(never_cache, name='dispatch')
class AdminBulkPricingActionView(APIView):
    """
    POST /api/products/manage/bulk-pricing/
    Bulk actions:
      - action='set_mode' with pricing_mode='STANDARD'|'SPECIAL'
      - action='apply_global'
      - action='update_special_prices' with size_prices={'A5': '89', 'A4': '129', 'A3': '199'}
    Returns per-product partial-success results.
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def post(self, request):
        if not isinstance(request.data, dict):
            return Response({'error': 'Invalid request body.'}, status=status.HTTP_400_BAD_REQUEST)

        action = str(request.data.get('action') or '').strip().lower()
        ids = request.data.get('ids')
        pricing_mode = request.data.get('pricing_mode')
        size_prices = request.data.get('size_prices')
        switch_to_special = request.data.get('switch_to_special', True)
        if not isinstance(switch_to_special, bool):
            return Response({'error': '`switch_to_special` must be a boolean.'}, status=status.HTTP_400_BAD_REQUEST)

        try:
            report = bulk_update_poster_pricing(
                action=action,
                ids=ids,
                pricing_mode=pricing_mode,
                size_prices=size_prices,
                switch_to_special=switch_to_special,
            )
        except PricingValidationError as exc:
            return Response({'error': exc.detail, 'code': exc.code}, status=status.HTTP_400_BAD_REQUEST)

        _write_audit(request.admin_user['username'], 'PRODUCT_BULK_PRICING', {
            'bulk_action': action,
            'ids': ids,
            'succeeded_count': report['succeeded_count'],
            'failed_count': report['failed_count'],
        })
        return Response(report, status=status.HTTP_200_OK)


@method_decorator(never_cache, name='dispatch')
class AdminPosterArchiveView(APIView):
    """
    POST /api/products/manage/<pk>/archive/   — archive (hide) the product
    POST /api/products/manage/<pk>/activate/  — restore from archive
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    @transaction.atomic
    def post(self, request, pk, action):
        try:
            poster = Poster.objects.select_for_update().get(pk=pk)
        except Poster.DoesNotExist:
            return Response({'error': 'Product not found.', 'code': 'not_found'}, status=status.HTTP_404_NOT_FOUND)

        if action not in ('archive', 'activate'):
            return Response({'error': 'Unknown action.'}, status=status.HTTP_400_BAD_REQUEST)

        from apps.undo.models import UNDO_WINDOW_SECONDS, UndoAction
        was_active = poster.is_active
        was_archived = poster.is_archived
        action_id = str(uuid.uuid4())
        message = f'"{poster.title}" {"archived" if action == "archive" else "activated"}.'
        UndoAction.objects.create(
            action_id=action_id,
            action_type='PRODUCT_ARCHIVE',
            admin_username=request.admin_user['username'],
            admin_id=str(request.admin_user.get('_id', '')),
            affected_record_id=str(poster.id),
            affected_record_type='Poster',
            description=message,
            previous_state={'is_active': was_active, 'is_archived': was_archived},
            restoration_data={
                'expected_is_active': action == 'activate',
                'expected_is_archived': action == 'archive',
            },
            expiry_at=timezone.now() + timezone.timedelta(seconds=UNDO_WINDOW_SECONDS),
        )

        poster.is_archived = action == 'archive'
        poster.is_active = action == 'activate'
        poster.save(update_fields=['is_archived', 'is_active', 'updated_at'])
        audit_action = 'PRODUCT_ARCHIVED' if action == 'archive' else 'PRODUCT_ACTIVATED'
        _write_audit(request.admin_user['username'], audit_action, {
            'poster_id': poster.id, 'poster_title': poster.title,
        })
        return Response({
            'detail': message,
            'message': message,
            'undo': {'action_id': action_id, 'expires_in_seconds': UNDO_WINDOW_SECONDS},
            'is_active': poster.is_active,
            'is_archived': poster.is_archived,
        }, status=status.HTTP_200_OK)


@method_decorator(never_cache, name='dispatch')
class AdminPosterRemoveImageView(APIView):
    """
    DELETE /api/products/manage/<pk>/image/
    Removes the product image (sets image to empty without deleting the physical file
    since it may be referenced by order history or duplicates).
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def delete(self, request, pk):
        try:
            poster = Poster.objects.get(pk=pk)
        except Poster.DoesNotExist:
            return Response({'error': 'Product not found.', 'code': 'not_found'}, status=status.HTTP_404_NOT_FOUND)
        poster.image = None
        poster.save(update_fields=['image', 'updated_at'])
        _write_audit(request.admin_user['username'], 'PRODUCT_IMAGE_REMOVED', {
            'poster_id': poster.id, 'poster_title': poster.title,
        })
        return Response({'detail': 'Image removed.'}, status=status.HTTP_200_OK)


@method_decorator(never_cache, name='dispatch')
class AdminPosterBulkStatusView(APIView):
    """
    PATCH /api/products/manage/bulk-status/
    Body: { "ids": [1, 2, 3], "is_active": true }
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def patch(self, request):
        ids = request.data.get('ids', [])
        is_active = request.data.get('is_active')
        if not isinstance(ids, list) or not ids:
            return Response({'error': 'Provide a non-empty list of product IDs.'}, status=status.HTTP_400_BAD_REQUEST)
        if not isinstance(is_active, bool):
            return Response({'error': '`is_active` must be a boolean.'}, status=status.HTTP_400_BAD_REQUEST)
        updated = Poster.objects.filter(pk__in=ids).update(is_active=is_active)
        _write_audit(request.admin_user['username'], 'PRODUCT_BULK_STATUS', {
            'ids': ids, 'is_active': is_active, 'updated': updated,
        })
        return Response({'updated': updated}, status=status.HTTP_200_OK)


@method_decorator(never_cache, name='dispatch')
class AdminPosterBulkActionView(APIView):
    """
    POST /api/products/manage/bulk-action/
    Per-record partial-success bulk actions for products:
    activate, deactivate, archive, change_category, update_flags.
    Never modifies images, prices, or stock.
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def post(self, request):
        action = str(request.data.get('action') or '').strip().lower()
        raw_ids = request.data.get('ids')

        allowed_actions = {
            'activate',
            'deactivate',
            'archive',
            'change_category',
            'assign_category',
            'replace_category',
            'add_category',
            'remove_category',
            'clear_categories',
            'update_flags',
        }
        if action not in allowed_actions:
            return Response(
                {'error': 'Unsupported bulk action.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if not isinstance(raw_ids, list) or not raw_ids:
            return Response(
                {'error': 'Provide a non-empty list of product IDs.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        ids = []
        seen = set()
        for raw_id in raw_ids:
            try:
                pid = int(raw_id)
            except (TypeError, ValueError):
                return Response({'error': 'Invalid product ID in payload.'}, status=status.HTTP_400_BAD_REQUEST)
            if pid in seen:
                return Response({'error': f'Duplicate product ID #{pid} in bulk request.'}, status=status.HTTP_400_BAD_REQUEST)
            seen.add(pid)
            ids.append(pid)

        target_category_name = None
        target_category_obj = None
        if action in {'change_category', 'assign_category', 'replace_category', 'add_category', 'remove_category'}:
            raw_cat_id = request.data.get('category_id')
            target_category_name = str(request.data.get('category') or '').strip()
            if raw_cat_id not in (None, ''):
                try:
                    cid = int(raw_cat_id)
                except (TypeError, ValueError):
                    return Response({'error': 'Invalid category ID.'}, status=status.HTTP_400_BAD_REQUEST)
                target_category_obj = Category.objects.filter(pk=cid).first()
                if not target_category_obj:
                    return Response({'error': 'Selected category does not exist.'}, status=status.HTTP_404_NOT_FOUND)
                target_category_name = target_category_obj.name_en
            elif target_category_name:
                target_category_obj = Category.objects.filter(
                    Q(name_en__iexact=target_category_name) | Q(slug__iexact=target_category_name)
                ).first()
                if target_category_obj:
                    target_category_name = target_category_obj.name_en
                elif action in {'assign_category', 'replace_category', 'add_category', 'remove_category'}:
                    return Response({'error': 'Selected category does not exist.'}, status=status.HTTP_404_NOT_FOUND)
            else:
                return Response({'error': 'Target category is required.'}, status=status.HTTP_400_BAD_REQUEST)

        flag_updates = {}
        if action == 'update_flags':
            for flag in ('is_featured', 'is_new_arrival', 'is_best_seller'):
                if flag in request.data and request.data[flag] is not None:
                    if not isinstance(request.data[flag], bool):
                        return Response({'error': f'`{flag}` must be a boolean.'}, status=status.HTTP_400_BAD_REQUEST)
                    flag_updates[flag] = request.data[flag]
            if not flag_updates:
                return Response({'error': 'Provide at least one promotional flag to update.'}, status=status.HTTP_400_BAD_REQUEST)

        results = []
        succeeded_count = 0
        failed_count = 0
        bulk_archived_snapshots = []

        for pid in ids:
            try:
                with transaction.atomic():
                    poster = Poster.objects.select_for_update().get(pk=pid)
                    label = poster.title or f'Poster #{pid}'

                    if action == 'activate':
                        if poster.is_archived:
                            failed_count += 1
                            results.append({'id': pid, 'label': label, 'status': 'failed', 'message': 'Archived products must be unarchived before activation.'})
                            continue
                        poster.is_active = True
                        poster.save(update_fields=['is_active', 'updated_at'])
                        succeeded_count += 1
                        results.append({'id': pid, 'label': label, 'status': 'success', 'message': 'Activated.'})

                    elif action == 'deactivate':
                        poster.is_active = False
                        poster.save(update_fields=['is_active', 'updated_at'])
                        succeeded_count += 1
                        results.append({'id': pid, 'label': label, 'status': 'success', 'message': 'Deactivated.'})

                    elif action == 'archive':
                        if poster.is_archived:
                            failed_count += 1
                            results.append({'id': pid, 'label': label, 'status': 'failed', 'message': 'Product is already in the Recycle Bin.'})
                            continue
                        from apps.recycle_bin.services import record_recycle_entry
                        was_active = poster.is_active
                        bulk_archived_snapshots.append({
                            'id': poster.id,
                            'is_active': was_active,
                            'is_archived': poster.is_archived,
                        })
                        poster.is_archived = True
                        poster.is_active = False
                        poster.save(update_fields=['is_archived', 'is_active', 'updated_at'])
                        record_recycle_entry(
                            item_type='PRODUCT',
                            original_id=poster.id,
                            item_name=label,
                            original_section='Products',
                            deleted_by=request.admin_user['username'],
                            metadata={
                                'title': poster.title,
                                'category': poster.category or '',
                                'price': str(poster.base_price),
                                'was_active': was_active,
                            },
                        )
                        succeeded_count += 1
                        results.append({'id': pid, 'label': label, 'status': 'success', 'message': 'Moved to Recycle Bin.'})

                    elif action in {'change_category', 'assign_category', 'replace_category'}:
                        if poster.is_archived:
                            failed_count += 1
                            results.append({'id': pid, 'label': label, 'status': 'failed', 'message': 'Cannot change category of an archived product.'})
                            continue
                        poster.category = target_category_name
                        update_fields = ['category', 'updated_at']
                        if target_category_obj is not None:
                            poster.category_fk = target_category_obj
                            update_fields.append('category_fk')
                            poster.categories.set([target_category_obj])
                        poster.save(update_fields=update_fields)
                        succeeded_count += 1
                        verb = 'assigned' if action == 'assign_category' else 'replaced with'
                        results.append({'id': pid, 'label': label, 'status': 'success', 'message': f'Category {verb} {target_category_name}.'})

                    elif action == 'add_category':
                        if poster.is_archived:
                            failed_count += 1
                            results.append({'id': pid, 'label': label, 'status': 'failed', 'message': 'Cannot update categories of an archived product.'})
                            continue
                        if poster.category_fk_id and not poster.categories.filter(pk=poster.category_fk_id).exists():
                            poster.categories.add(poster.category_fk_id)
                        poster.categories.add(target_category_obj)
                        if not poster.category_fk_id:
                            poster.category_fk = target_category_obj
                            poster.category = target_category_obj.name_en
                            poster.save(update_fields=['category_fk', 'category', 'updated_at'])
                        succeeded_count += 1
                        results.append({'id': pid, 'label': label, 'status': 'success', 'message': f'Added category {target_category_name}.'})

                    elif action == 'remove_category':
                        if poster.is_archived:
                            failed_count += 1
                            results.append({'id': pid, 'label': label, 'status': 'failed', 'message': 'Cannot update categories of an archived product.'})
                            continue
                        poster.categories.remove(target_category_obj)
                        if poster.category_fk_id == target_category_obj.id:
                            remaining = poster.categories.first()
                            poster.category_fk = remaining
                            if remaining:
                                poster.category = remaining.name_en
                            poster.save(update_fields=['category_fk', 'category', 'updated_at'])
                        succeeded_count += 1
                        results.append({'id': pid, 'label': label, 'status': 'success', 'message': f'Removed category {target_category_name}.'})

                    elif action == 'clear_categories':
                        if poster.is_archived:
                            failed_count += 1
                            results.append({'id': pid, 'label': label, 'status': 'failed', 'message': 'Cannot clear categories of an archived product.'})
                            continue
                        poster.categories.clear()
                        poster.category_fk = None
                        poster.save(update_fields=['category_fk', 'updated_at'])
                        succeeded_count += 1
                        results.append({'id': pid, 'label': label, 'status': 'success', 'message': 'All category assignments cleared.'})

                    elif action == 'update_flags':
                        if poster.is_archived:
                            failed_count += 1
                            results.append({'id': pid, 'label': label, 'status': 'failed', 'message': 'Cannot update flags on an archived product.'})
                            continue
                        for field_name, val in flag_updates.items():
                            setattr(poster, field_name, val)
                        poster.save(update_fields=[*flag_updates.keys(), 'updated_at'])
                        succeeded_count += 1
                        results.append({'id': pid, 'label': label, 'status': 'success', 'message': 'Promotional flags updated.'})
            except Poster.DoesNotExist:
                failed_count += 1
                results.append({'id': pid, 'label': f'Poster #{pid}', 'status': 'failed', 'message': 'Product not found.'})

        _write_audit(request.admin_user['username'], 'PRODUCT_BULK_ACTION', {
            'bulk_action': action,
            'ids': ids,
            'succeeded_count': succeeded_count,
            'failed_count': failed_count,
        })

        response_body = {
            'total': len(ids),
            'succeeded_count': succeeded_count,
            'failed_count': failed_count,
            'results': results,
        }
        if action == 'archive' and bulk_archived_snapshots:
            response_body['message'] = f'{len(bulk_archived_snapshots)} product(s) moved to the Recycle Bin.'

        return Response(response_body, status=status.HTTP_200_OK)


@method_decorator(never_cache, name='dispatch')
class AdminPosterCsvExportView(APIView):
    """
    GET /api/products/manage/export.csv
    Downloads all non-archived products as CSV.
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    CSV_FIELDS = [
        'id', 'title', 'bengali_title', 'sku', 'category',
        'base_price', 'mrp', 'cost_price', 'stock', 'low_stock_threshold',
        'is_active', 'is_archived', 'is_featured', 'is_new_arrival', 'is_best_seller',
        'tags', 'created_at', 'updated_at',
    ]

    def get(self, request):
        posters = Poster.objects.filter(is_archived=False).order_by('id')
        ids_param = request.query_params.get('ids', '').strip()
        if ids_param:
            try:
                selected_ids = [int(x.strip()) for x in ids_param.split(',') if x.strip()]
            except ValueError:
                return Response({'error': 'Invalid product IDs filter.'}, status=status.HTTP_400_BAD_REQUEST)
            if selected_ids:
                posters = posters.filter(pk__in=selected_ids)
        from utils.security_validation import sanitize_csv_cell
        posters = posters.values(*self.CSV_FIELDS)
        output = StringIO()
        writer = csv.DictWriter(output, fieldnames=self.CSV_FIELDS)
        writer.writeheader()
        for row in posters:
            writer.writerow({k: sanitize_csv_cell(v) for k, v in row.items()})
        response = HttpResponse(output.getvalue(), content_type='text/csv; charset=utf-8')
        response['Content-Disposition'] = 'attachment; filename="products.csv"'
        return response


# ============================================================================
# Category Management Views
# ============================================================================

@method_decorator(never_cache, name='dispatch')
class CategoryListCreateView(generics.ListCreateAPIView):
    """
    GET  /api/admin-portal/categories/ - List categories.
    POST /api/admin-portal/categories/ - Create category.
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]
    pagination_class = AdminPosterPagination

    def get_serializer_class(self):
        if self.request.method == 'POST':
            return CategoryCreateUpdateSerializer
        return CategorySerializer

    def get_queryset(self):
        qs = Category.objects.all().prefetch_related('posters')
        search = self.request.query_params.get('search', '').strip()
        is_active = self.request.query_params.get('is_active')

        if search:
            qs = qs.filter(Q(name_en__icontains=search) | Q(name_bn__icontains=search) | Q(slug__icontains=search))
        if is_active is not None and is_active != 'ALL':
            qs = qs.filter(is_active=is_active.lower() in ['true', '1'])

        return qs.order_by('display_order', 'name_en')

    def perform_create(self, serializer):
        category = serializer.save()
        try:
            from apps.merchandise.unified_views import bump_catalog_version
            bump_catalog_version()
        except Exception:
            pass
        try:
            from apps.admin_auth.mongo import get_admin_logs_collection
            from django.utils import timezone
            get_admin_logs_collection().insert_one({
                'admin': self.request.admin_user['username'],
                'action': 'CATEGORY_CREATED',
                'category_id': category.id,
                'category_name': category.name_en,
                'timestamp': timezone.now(),
            })
        except Exception:
            pass


@method_decorator(never_cache, name='dispatch')
class CategoryDetailView(generics.RetrieveUpdateDestroyAPIView):
    """
    GET    /api/admin-portal/categories/<pk>/ - Get category.
    PATCH  /api/admin-portal/categories/<pk>/ - Update category.
    DELETE /api/admin-portal/categories/<pk>/ - Delete or archive category.
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def get_serializer_class(self):
        if self.request.method in ['PATCH', 'PUT']:
            return CategoryCreateUpdateSerializer
        return CategorySerializer

    def get_queryset(self):
        return Category.objects.all().prefetch_related('posters')

    def perform_update(self, serializer):
        category = serializer.save()
        try:
            from apps.merchandise.unified_views import bump_catalog_version
            bump_catalog_version()
        except Exception:
            pass
        try:
            from apps.admin_auth.mongo import get_admin_logs_collection
            from django.utils import timezone
            get_admin_logs_collection().insert_one({
                'admin': self.request.admin_user['username'],
                'action': 'CATEGORY_UPDATED',
                'category_id': category.id,
                'category_name': category.name_en,
                'timestamp': timezone.now(),
            })
        except Exception:
            pass

    def perform_destroy(self, instance):
        from apps.recycle_bin.services import record_recycle_entry
        from apps.admin_auth.mongo import get_admin_logs_collection
        from django.utils import timezone

        poster_ids = list(instance.posters.values_list('id', flat=True))
        entry = record_recycle_entry(
            item_type='CATEGORY',
            original_id=instance.id,
            item_name=instance.name_en,
            original_section='Categories',
            deleted_by=self.request.admin_user['username'],
            metadata={
                'name_en': instance.name_en,
                'name_bn': instance.name_bn,
                'slug': instance.slug,
                'description': instance.description,
                'display_order': instance.display_order,
                'is_active': instance.is_active,
                'thumbnail': instance.thumbnail.name if instance.thumbnail else None,
                'poster_ids': poster_ids,
                'm2m_poster_ids': poster_ids,
            },
        )
        self.recycle_bin_entry_id = entry.id
        try:
            from apps.merchandise.unified_views import bump_catalog_version
            bump_catalog_version()
        except Exception:
            pass
        try:
            get_admin_logs_collection().insert_one({
                'admin': self.request.admin_user['username'],
                'action': 'CATEGORY_MOVED_TO_RECYCLE_BIN',
                'category_id': instance.id,
                'category_name': instance.name_en,
                'timestamp': timezone.now(),
            })
        except Exception:
            pass
        instance.delete()

    @transaction.atomic
    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        reassign_to_raw = request.query_params.get('reassign_to') or (
            request.data.get('reassign_to') if isinstance(request.data, dict) else None
        )
        mode = str(
            request.query_params.get('mode')
            or (request.data.get('mode') if isinstance(request.data, dict) else '')
            or 'remove'
        ).strip().lower()

        affected_posters = list(
            Poster.objects.filter(
                Q(categories=instance) | Q(category_fk=instance) | Q(category__iexact=instance.name_en)
            ).distinct()
        )
        affected_count = len(affected_posters)

        target_cat = None
        if reassign_to_raw not in (None, ''):
            try:
                target_id = int(reassign_to_raw)
            except (TypeError, ValueError):
                return Response({'error': 'Invalid target category ID for reassignment.'}, status=status.HTTP_400_BAD_REQUEST)
            if target_id == instance.id:
                return Response({'error': 'Cannot reassign products to the category being deleted.'}, status=status.HTTP_400_BAD_REQUEST)
            target_cat = Category.objects.filter(pk=target_id).first()
            if not target_cat:
                return Response({'error': 'Target category for reassignment was not found.'}, status=status.HTTP_404_NOT_FOUND)
        elif mode == 'block' and affected_count > 0:
            return Response(
                {'error': f'Cannot delete "{instance.name_en}" while {affected_count} product(s) are assigned. Reassign or remove them first.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Safely reassign or unlink products — NEVER delete products!
        for poster in affected_posters:
            poster.categories.remove(instance)
            if target_cat is not None:
                poster.categories.add(target_cat)
                if poster.category_fk_id == instance.id or poster.category.lower() == instance.name_en.lower():
                    poster.category_fk = target_cat
                    poster.category = target_cat.name_en
                    poster.save(update_fields=['category_fk', 'category', 'updated_at'])
            elif poster.category_fk_id == instance.id:
                fallback = poster.categories.first()
                poster.category_fk = fallback
                if fallback:
                    poster.category = fallback.name_en
                poster.save(update_fields=['category_fk', 'category', 'updated_at'])

        deleted_name = instance.name_en
        self.perform_destroy(instance)
        detail = (
            f'Category "{deleted_name}" deleted. {affected_count} product(s) reassigned to "{target_cat.name_en}".'
            if target_cat is not None and affected_count > 0
            else f'Category "{deleted_name}" deleted. Products were kept safely.'
        )
        return Response({
            'message': detail,
            'affected_products': affected_count,
            'reassigned_to': target_cat.name_en if target_cat else None,
            'recycle_bin_entry_id': getattr(self, 'recycle_bin_entry_id', None),
        }, status=status.HTTP_200_OK)


# ============================================================================
# Collection Management Views
# ============================================================================

@method_decorator(never_cache, name='dispatch')
class CollectionListCreateView(generics.ListCreateAPIView):
    """
    GET  /api/admin-portal/collections/ - List collections.
    POST /api/admin-portal/collections/ - Create collection.
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]
    pagination_class = AdminPosterPagination

    def get_serializer_class(self):
        if self.request.method == 'POST':
            return CollectionCreateUpdateSerializer
        return CollectionSerializer

    def get_queryset(self):
        qs = Collection.objects.all().prefetch_related('items__poster')
        search = self.request.query_params.get('search', '').strip()
        rule_type = self.request.query_params.get('rule_type')
        is_active = self.request.query_params.get('is_active')

        if search:
            qs = qs.filter(Q(name_en__icontains=search) | Q(name_bn__icontains=search) | Q(slug__icontains=search))
        if rule_type and rule_type != 'ALL':
            qs = qs.filter(rule_type=rule_type)
        if is_active is not None and is_active != 'ALL':
            qs = qs.filter(is_active=is_active.lower() in ['true', '1'])

        return qs.order_by('display_order', 'name_en')

    def perform_create(self, serializer):
        collection = serializer.save()
        try:
            from apps.merchandise.unified_views import bump_catalog_version
            bump_catalog_version()
        except Exception:
            pass
        try:
            from apps.admin_auth.mongo import get_admin_logs_collection
            from django.utils import timezone
            get_admin_logs_collection().insert_one({
                'admin': self.request.admin_user['username'],
                'action': 'COLLECTION_CREATED',
                'collection_id': collection.id,
                'collection_name': collection.name_en,
                'timestamp': timezone.now(),
            })
        except Exception:
            pass


@method_decorator(never_cache, name='dispatch')
class CollectionDetailView(generics.RetrieveUpdateDestroyAPIView):
    """
    GET    /api/admin-portal/collections/<pk>/ - Get collection.
    PATCH  /api/admin-portal/collections/<pk>/ - Update collection.
    DELETE /api/admin-portal/collections/<pk>/ - Delete collection.
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def get_serializer_class(self):
        if self.request.method in ['PATCH', 'PUT']:
            return CollectionCreateUpdateSerializer
        return CollectionSerializer

    def get_queryset(self):
        return Collection.objects.prefetch_related('items__poster')

    def perform_update(self, serializer):
        collection = serializer.save()
        try:
            from apps.merchandise.unified_views import bump_catalog_version
            bump_catalog_version()
        except Exception:
            pass
        try:
            from apps.admin_auth.mongo import get_admin_logs_collection
            from django.utils import timezone
            get_admin_logs_collection().insert_one({
                'admin': self.request.admin_user['username'],
                'action': 'COLLECTION_UPDATED',
                'collection_id': collection.id,
                'collection_name': collection.name_en,
                'timestamp': timezone.now(),
            })
        except Exception:
            pass

    def perform_destroy(self, instance):
        from apps.recycle_bin.services import record_recycle_entry
        from apps.admin_auth.mongo import get_admin_logs_collection
        from django.utils import timezone

        items = list(instance.items.values('poster_id', 'display_order'))
        entry = record_recycle_entry(
            item_type='COLLECTION',
            original_id=instance.id,
            item_name=instance.name_en,
            original_section='Collections',
            deleted_by=self.request.admin_user['username'],
            metadata={
                'name_en': instance.name_en,
                'name_bn': instance.name_bn,
                'slug': instance.slug,
                'rule_type': instance.rule_type,
                'rule_value': instance.rule_value,
                'display_order': instance.display_order,
                'is_active': instance.is_active,
                'is_featured': instance.is_featured,
                'show_on_home': instance.show_on_home,
                'is_bundle': instance.is_bundle,
                'bundle_price': str(instance.bundle_price) if instance.bundle_price is not None else None,
                'bundle_size_prices': instance.bundle_size_prices or {},
                'allow_framed': instance.allow_framed,
                'allow_unframed': instance.allow_unframed,
                'description': instance.description,
                'bundle_description': instance.bundle_description,
                'bundle_material_ids': list(instance.bundle_materials.values_list('id', flat=True)),
                'product_ids': [item['poster_id'] for item in items],
                'items': items,
            },
        )
        self.recycle_bin_entry_id = entry.id
        try:
            from apps.merchandise.unified_views import bump_catalog_version
            bump_catalog_version()
        except Exception:
            pass
        try:
            get_admin_logs_collection().insert_one({
                'admin': self.request.admin_user['username'],
                'action': 'COLLECTION_MOVED_TO_RECYCLE_BIN',
                'collection_id': instance.id,
                'collection_name': instance.name_en,
                'timestamp': timezone.now(),
            })
        except Exception:
            pass
        instance.delete()

    @transaction.atomic
    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        name = instance.name_en
        self.perform_destroy(instance)
        return Response({
            'message': f'Collection "{name}" moved to the Recycle Bin.',
            'recycle_bin_entry_id': getattr(self, 'recycle_bin_entry_id', None),
        }, status=status.HTTP_200_OK)


@method_decorator(never_cache, name='dispatch')
class CollectionSyncRuleView(APIView):
    """
    POST /api/admin-portal/collections/<pk>/sync/
    Evaluates rule-based product assignment and syncs matching posters.
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def post(self, request, pk):
        try:
            collection = Collection.objects.get(pk=pk)
        except Collection.DoesNotExist:
            return Response({'error': 'Collection not found.'}, status=status.HTTP_404_NOT_FOUND)

        rule_type = collection.rule_type
        rule_val = (collection.rule_value or '').strip()

        base_qs = Poster.objects.filter(is_active=True, is_archived=False)

        if rule_type == 'BEST_SELLERS':
            matched_posters = list(base_qs.filter(is_best_seller=True).order_by('-stock')[:50])
            if not matched_posters:
                matched_posters = list(base_qs.order_by('-stock')[:15])
        elif rule_type == 'NEW_ARRIVALS':
            matched_posters = list(base_qs.filter(is_new_arrival=True).order_by('-created_at')[:50])
            if not matched_posters:
                matched_posters = list(base_qs.order_by('-created_at')[:15])
        elif rule_type == 'TRENDING':
            matched_posters = list(base_qs.filter(Q(is_trending=True) | Q(is_featured=True) | Q(tags__icontains='trending')).order_by('-created_at')[:50])
            if not matched_posters:
                matched_posters = list(base_qs.filter(is_featured=True)[:15])
        elif rule_type == 'FESTIVAL_SPECIAL':
            matched_posters = list(base_qs.filter(tags__icontains='festival').order_by('-created_at')[:50])
        elif rule_type == 'LIMITED_EDITION':
            matched_posters = list(base_qs.filter(Q(is_limited_edition=True) | Q(tags__icontains='limited')).order_by('-created_at')[:50])
        elif rule_type == 'TAG_MATCH' and rule_val:
            matched_posters = list(base_qs.filter(tags__icontains=rule_val).order_by('-created_at')[:50])
        else:
            return Response({
                'message': 'Manual collections do not have an automated rule to evaluate.',
                'synced_count': collection.items.count(),
                'collection': CollectionSerializer(collection, context={'request': request}).data,
            }, status=status.HTTP_200_OK)

        # Sync items
        collection.items.all().delete()
        for idx, poster in enumerate(matched_posters):
            CollectionItem.objects.create(
                collection=collection,
                poster=poster,
                display_order=idx,
            )

        return Response({
            'message': f"Synced {len(matched_posters)} products for collection '{collection.name_en}'.",
            'synced_count': len(matched_posters),
            'collection': CollectionSerializer(collection, context={'request': request}).data,
        }, status=status.HTTP_200_OK)