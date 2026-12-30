"""
Merchandise Marketplace Views (Public Storefront + Admin Management)
--------------------------------------------------------------------
Also includes the unified Homepage Discovery API: GET /api/homepage/products/
"""

from decimal import Decimal

from django.conf import settings
from django.db import transaction
from django.db.models import Count, IntegerField, Q, Sum, Value
from django.db.models.functions import Coalesce
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from rest_framework import generics, status
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.admin_auth.permissions import IsMongoDBAdminAuthenticated
from utils.rate_limiting import TokenBucketThrottle
from utils.security_validation import sanitize_filename, validate_uploaded_image

from .models import (
    MerchandiseCategory,
    MerchandiseProduct,
    MerchandiseProductImage,
    MerchandiseProductVariant,
    MerchandiseStockMovement,
)
from .serializers import (
    MerchandiseCategorySerializer,
    MerchandiseCategoryWriteSerializer,
    MerchandiseProductAdminSerializer,
    MerchandiseProductImageSerializer,
    MerchandiseProductPublicSerializer,
    MerchandiseProductWriteSerializer,
    MerchandiseVariantAdminSerializer,
)
from .services import MerchandisePricingError, calculate_merchandise_quote
from .unified_views import build_optimized_homepage_payload, bump_catalog_version


def _write_merch_audit(admin_username, action, extra=None):
    try:
        from apps.admin_auth.mongo import get_admin_logs_collection
        doc = {'admin': admin_username, 'action': action, 'timestamp': timezone.now()}
        if extra:
            doc.update(extra)
        get_admin_logs_collection().insert_one(doc)
    except Exception:
        pass


class MerchandisePagination(PageNumberPagination):
    page_size = 12
    page_size_query_param = 'page_size'
    max_page_size = 60


# ============================================================================
# Public Storefront Endpoints
# ============================================================================

@method_decorator(never_cache, name='dispatch')
class PublicMerchandiseCategoryListView(generics.ListAPIView):
    permission_classes = [AllowAny]
    serializer_class = MerchandiseCategorySerializer
    pagination_class = None
    throttle_classes = [TokenBucketThrottle]
    token_bucket_scope = 'product_search'

    def get_serializer_context(self):
        ctx = super().get_serializer_context()
        ctx['public_only'] = True
        return ctx

    def get_queryset(self):
        qs = MerchandiseCategory.objects.filter(is_active=True, is_archived=False).select_related('parent')
        featured = self.request.query_params.get('featured', '').strip().lower()
        if featured in ('true', '1', 'yes'):
            qs = qs.filter(is_featured=True)
        root_only = self.request.query_params.get('root_only', '').strip().lower()
        if root_only in ('true', '1', 'yes'):
            qs = qs.filter(parent__isnull=True)
        return qs.order_by('display_order', 'name', 'id')


@method_decorator(never_cache, name='dispatch')
class PublicMerchandiseCategoryDetailView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [TokenBucketThrottle]
    token_bucket_scope = 'product_detail'

    def get(self, request, slug):
        cat = MerchandiseCategory.objects.filter(
            slug__iexact=slug, is_active=True, is_archived=False
        ).select_related('parent').first()
        if not cat:
            return Response({'error': 'Merchandise category not found.'}, status=status.HTTP_404_NOT_FOUND)
        subcats = MerchandiseCategory.objects.filter(parent=cat, is_active=True, is_archived=False)
        ctx = {'request': request, 'public_only': True}
        return Response({
            **MerchandiseCategorySerializer(cat, context=ctx).data,
            'children': MerchandiseCategorySerializer(subcats, many=True, context=ctx).data,
        })


@method_decorator(never_cache, name='dispatch')
class PublicMerchandiseProductListView(generics.ListAPIView):
    permission_classes = [AllowAny]
    serializer_class = MerchandiseProductPublicSerializer
    pagination_class = MerchandisePagination
    throttle_classes = [TokenBucketThrottle]
    token_bucket_scope = 'product_search'

    def get_queryset(self):
        qs = (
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
        )

        ids_param = self.request.query_params.get('ids', '').strip()
        if ids_param:
            parsed = [int(x.strip()) for x in ids_param.split(',') if x.strip().isdigit()]
            if parsed:
                qs = qs.filter(pk__in=parsed[:50])
            else:
                return qs.none()

        cat_param = (self.request.query_params.get('category') or '').strip()
        if cat_param and cat_param.lower() != 'all':
            if cat_param.isdigit():
                cid = int(cat_param)
                qs = qs.filter(
                    Q(category_id=cid) | Q(categories__id=cid) | Q(category__parent_id=cid) | Q(categories__parent_id=cid)
                ).distinct()
            else:
                qs = qs.filter(
                    Q(category__slug__iexact=cat_param)
                    | Q(categories__slug__iexact=cat_param)
                    | Q(category__parent__slug__iexact=cat_param)
                    | Q(categories__parent__slug__iexact=cat_param)
                ).distinct()

        for param, field in (
            ('featured', 'is_featured'),
            ('new_arrival', 'is_new_arrival'),
            ('best_seller', 'is_best_seller'),
            ('promotional', 'is_promotional'),
        ):
            val = self.request.query_params.get(param, '').strip().lower()
            if val in ('true', '1', 'yes'):
                qs = qs.filter(**{field: True})

        search = self.request.query_params.get('search', '').strip()
        if search:
            qs = qs.filter(
                Q(title__icontains=search)
                | Q(description__icontains=search)
                | Q(sku__icontains=search)
                | Q(category__name__icontains=search)
                | Q(categories__name__icontains=search)
            ).distinct()

        ordering = self.request.query_params.get('ordering', '').strip().lower()
        sort_map = {
            'price_asc': ('selling_price', '-created_at'),
            'price': ('selling_price', '-created_at'),
            'price_desc': ('-selling_price', '-created_at'),
            '-price': ('-selling_price', '-created_at'),
            'newest': ('-created_at', 'id'),
            '-created_at': ('-created_at', 'id'),
            'popular': ('-sold_count', '-is_best_seller', '-created_at'),
            'popularity': ('-sold_count', '-is_best_seller', '-created_at'),
            'display_order': ('display_order', '-created_at'),
        }
        return qs.order_by(*sort_map.get(ordering, ('display_order', '-created_at')))


@method_decorator(never_cache, name='dispatch')
class PublicMerchandiseProductDetailView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [TokenBucketThrottle]
    token_bucket_scope = 'product_detail'

    def get(self, request, slug):
        qs = (
            MerchandiseProduct.objects.filter(is_active=True, is_archived=False)
            .select_related('category')
            .prefetch_related('categories', 'images', 'variants')
        )
        product = qs.filter(pk=int(slug)).first() if str(slug).isdigit() else qs.filter(slug__iexact=slug).first()
        if not product:
            return Response({'error': 'Merchandise product not found.'}, status=status.HTTP_404_NOT_FOUND)

        cat_ids = set(product.categories.values_list('id', flat=True))
        if product.category_id:
            cat_ids.add(product.category_id)

        related_qs = qs.exclude(pk=product.pk)
        if cat_ids:
            related_qs = related_qs.filter(Q(category_id__in=cat_ids) | Q(categories__id__in=cat_ids)).distinct()
        related = list(related_qs[:4])
        if len(related) < 4:
            extra = list(qs.exclude(pk__in=[product.pk, *[r.id for r in related]])[: 4 - len(related)])
            related.extend(extra)

        ctx = {'request': request}
        data = MerchandiseProductPublicSerializer(product, context=ctx).data
        data['related_products'] = MerchandiseProductPublicSerializer(related, many=True, context=ctx).data
        return Response(data)


@method_decorator(never_cache, name='dispatch')
class PublicMerchandiseCalculatePriceView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [TokenBucketThrottle]
    token_bucket_scope = 'product_detail'

    def post(self, request):
        product_id = request.data.get('merchandise_product_id') or request.data.get('product_id')
        variant_id = request.data.get('merchandise_variant_id') or request.data.get('variant_id')
        quantity = request.data.get('quantity', 1)
        try:
            quote = calculate_merchandise_quote(product_id, variant_id=variant_id, quantity=quantity)
        except MerchandisePricingError as exc:
            return Response({'error': exc.detail, 'code': exc.code}, status=exc.status_code)
        return Response(quote, status=status.HTTP_200_OK)


# ============================================================================
# Unified Homepage Discovery API
# ============================================================================

@method_decorator(never_cache, name='dispatch')
class UnifiedHomepageProductsView(APIView):
    """
    GET /api/homepage/products/
    Returns curated, paginated-limit sections showcasing Posters, Merchandise,
    and Collections with explicit product_type tags and real sales-backed best sellers.
    Never dumps the entire catalog in one response.
    """
    permission_classes = [AllowAny]
    throttle_classes = [TokenBucketThrottle]
    token_bucket_scope = 'product_search'

    def get(self, request):
        try:
            limit = min(16, max(4, int(request.query_params.get('limit', 8))))
        except (TypeError, ValueError):
            limit = 8
        payload = build_optimized_homepage_payload(request, limit=limit)
        return Response(payload, status=status.HTTP_200_OK)


# ============================================================================
# Admin Management Endpoints (IsMongoDBAdminAuthenticated)
# ============================================================================

@method_decorator(never_cache, name='dispatch')
class AdminMerchandiseCategoryListCreateView(generics.ListCreateAPIView):
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]
    pagination_class = None

    def get_serializer_class(self):
        return MerchandiseCategoryWriteSerializer if self.request.method == 'POST' else MerchandiseCategorySerializer

    def get_queryset(self):
        qs = MerchandiseCategory.objects.filter(is_archived=False).select_related('parent')
        search = self.request.query_params.get('search', '').strip()
        if search:
            qs = qs.filter(Q(name__icontains=search) | Q(slug__icontains=search))
        return qs.order_by('display_order', 'name', 'id')

    def create(self, request, *args, **kwargs):
        serializer = MerchandiseCategoryWriteSerializer(data=request.data, context={'request': request})
        serializer.is_valid(raise_exception=True)
        cat = serializer.save()
        bump_catalog_version()
        _write_merch_audit(request.admin_user['username'], 'MERCH_CATEGORY_CREATED', {'category_id': cat.id, 'name': cat.name})
        return Response(MerchandiseCategorySerializer(cat, context={'request': request}).data, status=status.HTTP_201_CREATED)


@method_decorator(never_cache, name='dispatch')
class AdminMerchandiseCategoryDetailView(generics.RetrieveUpdateDestroyAPIView):
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]
    queryset = MerchandiseCategory.objects.all()

    def get_serializer_class(self):
        return MerchandiseCategoryWriteSerializer if self.request.method in ('PATCH', 'PUT') else MerchandiseCategorySerializer

    def update(self, request, *args, **kwargs):
        partial = kwargs.pop('partial', True)
        instance = self.get_object()
        serializer = MerchandiseCategoryWriteSerializer(instance, data=request.data, partial=partial, context={'request': request})
        serializer.is_valid(raise_exception=True)
        cat = serializer.save()
        bump_catalog_version()
        _write_merch_audit(request.admin_user['username'], 'MERCH_CATEGORY_UPDATED', {'category_id': cat.id, 'name': cat.name})
        return Response(MerchandiseCategorySerializer(cat, context={'request': request}).data)

    @transaction.atomic
    def destroy(self, request, *args, **kwargs):
        from apps.recycle_bin.services import record_recycle_entry
        instance = self.get_object()
        if instance.is_archived:
            return Response({'error': 'Category is already in the Recycle Bin.'}, status=status.HTTP_400_BAD_REQUEST)
        was_active = instance.is_active
        instance.is_archived = True
        instance.is_active = False
        instance.save(update_fields=['is_archived', 'is_active', 'updated_at'])
        entry = record_recycle_entry(
            item_type='MERCHANDISE_CATEGORY',
            original_id=instance.id,
            item_name=instance.name,
            original_section='Merchandise Categories',
            deleted_by=request.admin_user['username'],
            metadata={'slug': instance.slug, 'was_active': was_active},
        )
        _write_merch_audit(request.admin_user['username'], 'MERCH_CATEGORY_MOVED_TO_RECYCLE_BIN', {'category_id': instance.id, 'name': instance.name})
        bump_catalog_version()
        return Response({'message': f'Merchandise category "{instance.name}" moved to Recycle Bin.', 'recycle_bin_entry_id': entry.id})


@method_decorator(never_cache, name='dispatch')
class AdminMerchandiseProductListCreateView(generics.ListCreateAPIView):
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]
    pagination_class = MerchandisePagination

    def get_serializer_class(self):
        return MerchandiseProductWriteSerializer if self.request.method == 'POST' else MerchandiseProductAdminSerializer

    def get_queryset(self):
        status_f = self.request.query_params.get('status', 'all').strip().lower()
        qs = MerchandiseProduct.objects.select_related('category').prefetch_related('categories', 'images', 'variants')
        if status_f == 'active':
            qs = qs.filter(is_active=True, is_archived=False)
        elif status_f == 'inactive':
            qs = qs.filter(is_active=False, is_archived=False)
        elif status_f == 'archived':
            qs = qs.filter(is_archived=True)
        else:
            qs = qs.filter(is_archived=False)

        cat = self.request.query_params.get('category', '').strip()
        if cat:
            if cat.isdigit():
                qs = qs.filter(Q(category_id=int(cat)) | Q(categories__id=int(cat))).distinct()
            else:
                qs = qs.filter(Q(category__slug__iexact=cat) | Q(categories__slug__iexact=cat)).distinct()

        search = self.request.query_params.get('search', '').strip()
        if search:
            qs = qs.filter(Q(title__icontains=search) | Q(sku__icontains=search) | Q(description__icontains=search))
        return qs.order_by('display_order', '-created_at', 'id')

    def create(self, request, *args, **kwargs):
        serializer = MerchandiseProductWriteSerializer(data=request.data, context={'request': request})
        serializer.is_valid(raise_exception=True)
        product = serializer.save()
        bump_catalog_version()
        _write_merch_audit(request.admin_user['username'], 'MERCH_PRODUCT_CREATED', {'product_id': product.id, 'title': product.title, 'sku': product.sku})
        return Response(MerchandiseProductAdminSerializer(product, context={'request': request}).data, status=status.HTTP_201_CREATED)


@method_decorator(never_cache, name='dispatch')
class AdminMerchandiseProductDetailView(generics.RetrieveUpdateDestroyAPIView):
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]
    queryset = MerchandiseProduct.objects.select_related('category').prefetch_related('categories', 'images', 'variants')

    def get_serializer_class(self):
        return MerchandiseProductWriteSerializer if self.request.method in ('PATCH', 'PUT') else MerchandiseProductAdminSerializer

    def update(self, request, *args, **kwargs):
        partial = kwargs.pop('partial', True)
        instance = self.get_object()
        serializer = MerchandiseProductWriteSerializer(instance, data=request.data, partial=partial, context={'request': request})
        serializer.is_valid(raise_exception=True)
        product = serializer.save()
        bump_catalog_version()
        _write_merch_audit(request.admin_user['username'], 'MERCH_PRODUCT_UPDATED', {'product_id': product.id, 'title': product.title})
        return Response(MerchandiseProductAdminSerializer(product, context={'request': request}).data)

    @transaction.atomic
    def destroy(self, request, *args, **kwargs):
        from apps.recycle_bin.services import record_recycle_entry
        instance = self.get_object()
        if instance.is_archived:
            return Response({'error': 'Product is already in the Recycle Bin.'}, status=status.HTTP_400_BAD_REQUEST)
        was_active = instance.is_active
        instance.is_archived = True
        instance.is_active = False
        instance.save(update_fields=['is_archived', 'is_active', 'updated_at'])
        entry = record_recycle_entry(
            item_type='MERCHANDISE_PRODUCT',
            original_id=instance.id,
            item_name=instance.title,
            original_section='Merchandise Products',
            deleted_by=request.admin_user['username'],
            metadata={'sku': instance.sku, 'slug': instance.slug, 'was_active': was_active},
        )
        _write_merch_audit(request.admin_user['username'], 'MERCH_PRODUCT_MOVED_TO_RECYCLE_BIN', {'product_id': instance.id, 'title': instance.title})
        bump_catalog_version()
        return Response({'message': f'Merchandise product "{instance.title}" moved to Recycle Bin.', 'recycle_bin_entry_id': entry.id})


@method_decorator(never_cache, name='dispatch')
class AdminMerchandiseImageUploadView(APIView):
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def post(self, request, pk):
        product = MerchandiseProduct.objects.filter(pk=pk).first()
        if not product:
            return Response({'error': 'Merchandise product not found.'}, status=status.HTTP_404_NOT_FOUND)
        img_file = request.FILES.get('image')
        if not img_file:
            return Response({'error': 'Image file is required.'}, status=status.HTTP_400_BAD_REQUEST)
        try:
            validate_uploaded_image(img_file, max_bytes=settings.MAX_PRODUCT_IMAGE_BYTES, max_pixels=settings.MAX_PRODUCT_IMAGE_PIXELS)
            img_file.name = sanitize_filename(img_file.name)
        except Exception as exc:
            return Response({'error': str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        is_primary = bool(request.data.get('is_primary') in (True, 'true', '1', 'yes'))
        if is_primary:
            product.images.update(is_primary=False)
        elif not product.images.filter(is_primary=True).exists():
            is_primary = True
        img = MerchandiseProductImage.objects.create(
            product=product,
            image=img_file,
            alt_text=str(request.data.get('alt_text') or product.title)[:255],
            is_primary=is_primary,
            display_order=int(request.data.get('display_order', product.images.count()) or 0),
        )
        bump_catalog_version()
        return Response(MerchandiseProductImageSerializer(img, context={'request': request}).data, status=status.HTTP_201_CREATED)


@method_decorator(never_cache, name='dispatch')
class AdminMerchandiseImageDetailView(APIView):
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def patch(self, request, pk, img_id):
        img = MerchandiseProductImage.objects.filter(pk=img_id, product_id=pk).first()
        if not img:
            return Response({'error': 'Image not found.'}, status=status.HTTP_404_NOT_FOUND)
        if request.data.get('is_primary'):
            MerchandiseProductImage.objects.filter(product_id=pk).update(is_primary=False)
            img.is_primary = True
        if 'alt_text' in request.data:
            img.alt_text = str(request.data['alt_text'])[:255]
        if 'display_order' in request.data:
            img.display_order = int(request.data['display_order'] or 0)
        img.save()
        bump_catalog_version()
        return Response(MerchandiseProductImageSerializer(img, context={'request': request}).data)

    def delete(self, request, pk, img_id):
        img = MerchandiseProductImage.objects.filter(pk=img_id, product_id=pk).first()
        if not img:
            return Response({'error': 'Image not found.'}, status=status.HTTP_404_NOT_FOUND)
        was_primary = img.is_primary
        img.delete()
        if was_primary:
            nxt = MerchandiseProductImage.objects.filter(product_id=pk).first()
            if nxt:
                nxt.is_primary = True
                nxt.save(update_fields=['is_primary'])
        bump_catalog_version()
        return Response({'message': 'Image deleted.'})


@method_decorator(never_cache, name='dispatch')
class AdminMerchandiseVariantListCreateView(APIView):
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def get(self, request, pk):
        product = MerchandiseProduct.objects.filter(pk=pk).first()
        if not product:
            return Response({'error': 'Product not found.'}, status=status.HTTP_404_NOT_FOUND)
        return Response({
            'variants': MerchandiseVariantAdminSerializer(product.variants.all(), many=True, context={'request': request}).data
        })

    def post(self, request, pk):
        product = MerchandiseProduct.objects.filter(pk=pk).first()
        if not product:
            return Response({'error': 'Product not found.'}, status=status.HTTP_404_NOT_FOUND)
        sku = str(request.data.get('sku') or '').strip().upper() or None
        if sku and MerchandiseProductVariant.objects.filter(sku=sku).exists():
            return Response({'error': f'Variant SKU "{sku}" already exists.'}, status=status.HTTP_400_BAD_REQUEST)
        options = request.data.get('options') if isinstance(request.data.get('options'), dict) else {}
        price_val = Decimal(str(request.data['price'])) if request.data.get('price') not in (None, '') else None
        orig_val = Decimal(str(request.data['original_price'])) if request.data.get('original_price') not in (None, '') else None
        cost_val = Decimal(str(request.data['cost_price'])) if request.data.get('cost_price') not in (None, '') else None
        if price_val is not None and price_val <= Decimal('0'):
            return Response({'error': 'Variant price must be greater than zero.'}, status=status.HTTP_400_BAD_REQUEST)
        var = MerchandiseProductVariant.objects.create(
            product=product,
            sku=sku,
            options=options,
            price=price_val,
            original_price=orig_val,
            cost_price=cost_val,
            stock_quantity=max(0, int(request.data.get('stock_quantity', 0) or 0)),
            is_active=bool(request.data.get('is_active', True)),
        )
        if not product.has_variants:
            product.has_variants = True
            product.save(update_fields=['has_variants', 'updated_at'])
        bump_catalog_version()
        return Response(MerchandiseVariantAdminSerializer(var, context={'request': request}).data, status=status.HTTP_201_CREATED)


@method_decorator(never_cache, name='dispatch')
class AdminMerchandiseVariantDetailView(APIView):
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def patch(self, request, pk, var_id):
        var = MerchandiseProductVariant.objects.filter(pk=var_id, product_id=pk).first()
        if not var:
            return Response({'error': 'Variant not found.'}, status=status.HTTP_404_NOT_FOUND)
        if 'sku' in request.data:
            sku = str(request.data['sku'] or '').strip().upper() or None
            if sku and MerchandiseProductVariant.objects.exclude(pk=var.pk).filter(sku=sku).exists():
                return Response({'error': f'Variant SKU "{sku}" already exists.'}, status=status.HTTP_400_BAD_REQUEST)
            var.sku = sku
        if 'options' in request.data and isinstance(request.data['options'], dict):
            var.options = request.data['options']
        if 'price' in request.data:
            raw = request.data['price']
            var.price = Decimal(str(raw)) if raw not in (None, '') else None
        if 'original_price' in request.data:
            raw = request.data['original_price']
            var.original_price = Decimal(str(raw)) if raw not in (None, '') else None
        if 'cost_price' in request.data:
            raw = request.data['cost_price']
            var.cost_price = Decimal(str(raw)) if raw not in (None, '') else None
        if 'stock_quantity' in request.data:
            var.stock_quantity = max(0, int(request.data['stock_quantity'] or 0))
        if 'is_active' in request.data:
            var.is_active = bool(request.data['is_active'])
        var.save()
        bump_catalog_version()
        return Response(MerchandiseVariantAdminSerializer(var, context={'request': request}).data)

    def delete(self, request, pk, var_id):
        var = MerchandiseProductVariant.objects.filter(pk=var_id, product_id=pk).first()
        if not var:
            return Response({'error': 'Variant not found.'}, status=status.HTTP_404_NOT_FOUND)
        var.delete()
        bump_catalog_version()
        return Response({'message': 'Variant deleted.'})


@method_decorator(never_cache, name='dispatch')
class AdminMerchandiseStockAdjustView(APIView):
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    @transaction.atomic
    def post(self, request, pk):
        product = MerchandiseProduct.objects.select_for_update().filter(pk=pk).first()
        if not product:
            return Response({'error': 'Merchandise product not found.'}, status=status.HTTP_404_NOT_FOUND)
        try:
            delta = int(request.data.get('quantity_change', 0))
        except (TypeError, ValueError):
            return Response({'error': 'quantity_change must be an integer.'}, status=status.HTTP_400_BAD_REQUEST)
        reason = str(request.data.get('reason') or 'Manual admin adjustment').strip()[:255]
        variant_id = request.data.get('variant_id')

        if variant_id:
            var = MerchandiseProductVariant.objects.select_for_update().filter(pk=int(variant_id), product=product).first()
            if not var:
                return Response({'error': 'Variant not found.'}, status=status.HTTP_404_NOT_FOUND)
            new_stock = var.stock_quantity + delta
            if new_stock < 0:
                return Response({'error': 'Stock cannot become negative.'}, status=status.HTTP_400_BAD_REQUEST)
            var.stock_quantity = new_stock
            var.save(update_fields=['stock_quantity', 'updated_at'])
            MerchandiseStockMovement.objects.create(
                product=product, variant=var,
                movement_type='RESTOCK' if delta > 0 else 'ADJUSTMENT',
                quantity_change=delta, running_balance=new_stock,
                reason=reason, admin=request.admin_user['username'],
            )
            bump_catalog_version()
            return Response({'variant_id': var.id, 'stock_quantity': new_stock})

        new_stock = product.stock_quantity + delta
        if new_stock < 0:
            return Response({'error': 'Stock cannot become negative.'}, status=status.HTTP_400_BAD_REQUEST)
        product.stock_quantity = new_stock
        product.save(update_fields=['stock_quantity', 'updated_at'])
        MerchandiseStockMovement.objects.create(
            product=product,
            movement_type='RESTOCK' if delta > 0 else 'ADJUSTMENT',
            quantity_change=delta, running_balance=new_stock,
            reason=reason, admin=request.admin_user['username'],
        )
        bump_catalog_version()
        return Response({'product_id': product.id, 'stock_quantity': new_stock})


@method_decorator(never_cache, name='dispatch')
class AdminHomepageConfigView(APIView):
    """
    GET   /api/admin-portal/merchandise/homepage-config/
    PATCH /api/admin-portal/merchandise/homepage-config/
    Lets admins toggle featured / new arrival / best seller / display order across Posters & Merchandise.
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def get(self, request):
        from apps.products.models import Poster
        posters = Poster.objects.filter(is_archived=False).order_by('-is_featured', '-created_at')[:100]
        merch = MerchandiseProduct.objects.filter(is_archived=False).order_by('display_order', '-created_at')[:100]
        return Response({
            'posters': [
                {
                    'id': p.id, 'title': p.title, 'product_type': 'POSTER',
                    'is_active': p.is_active, 'is_featured': p.is_featured,
                    'is_new_arrival': p.is_new_arrival, 'is_best_seller': p.is_best_seller,
                    'stock': p.stock,
                    'image_url': request.build_absolute_uri(p.image.url) if p.image else None,
                }
                for p in posters
            ],
            'merchandise': [
                {
                    'id': m.id, 'title': m.title, 'product_type': 'MERCHANDISE',
                    'is_active': m.is_active, 'is_featured': m.is_featured,
                    'is_new_arrival': m.is_new_arrival, 'is_best_seller': m.is_best_seller,
                    'is_promotional': m.is_promotional, 'display_order': m.display_order,
                    'stock': m.total_available_stock,
                    'image_url': (
                        request.build_absolute_uri(m.images.first().image.url)
                        if m.images.exists() else None
                    ),
                }
                for m in merch
            ],
        })

    @transaction.atomic
    def patch(self, request):
        from apps.products.models import Poster
        item_type = str(request.data.get('product_type') or '').upper()
        item_id = request.data.get('id')
        if not item_id or item_type not in ('POSTER', 'MERCHANDISE'):
            return Response({'error': 'Provide valid product_type and id.'}, status=status.HTTP_400_BAD_REQUEST)

        if item_type == 'POSTER':
            obj = Poster.objects.filter(pk=int(item_id), is_archived=False).first()
            if not obj:
                return Response({'error': 'Poster not found.'}, status=status.HTTP_404_NOT_FOUND)
            allowed = ('is_featured', 'is_new_arrival', 'is_best_seller', 'is_active')
        else:
            obj = MerchandiseProduct.objects.filter(pk=int(item_id), is_archived=False).first()
            if not obj:
                return Response({'error': 'Merchandise product not found.'}, status=status.HTTP_404_NOT_FOUND)
            allowed = ('is_featured', 'is_new_arrival', 'is_best_seller', 'is_promotional', 'is_active', 'display_order')

        changed = []
        for field in allowed:
            if field in request.data:
                val = int(request.data[field]) if field == 'display_order' else bool(request.data[field])
                setattr(obj, field, val)
                changed.append(field)
        if changed:
            changed.append('updated_at')
            obj.save(update_fields=changed)
            bump_catalog_version()
        return Response({'updated': True, 'product_type': item_type, 'id': obj.id})
