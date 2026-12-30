"""
Persistent Customer Wishlist APIs (PostgreSQL)
----------------------------------------------
Supports BOTH Posters and Merchandise with strict user isolation, duplicate prevention,
product existence & visibility validation, and atomic guest-to-account merge sync.

Endpoints (mounted under /api/auth/):
- GET    /api/auth/wishlist/                                  -> List account wishlist
- POST   /api/auth/wishlist/                                  -> Add item to wishlist
- DELETE /api/auth/wishlist/<str:product_type>/<int:item_id>/ -> Remove item
- POST   /api/auth/wishlist/sync/                             -> Merge guest wishlist atomically
- GET    /api/auth/wishlist/status/                           -> Check if product is wishlisted
"""

from django.db import transaction
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.merchandise.models import MerchandiseProduct
from apps.merchandise.serializers import MerchandiseProductPublicSerializer
from apps.products.models import Poster
from apps.products.serializers import PosterSerializer
from .models import WishlistItem


def _norm_type(raw):
    val = str(raw or 'POSTER').strip().upper()
    if val in ('POSTER', 'POSTERS'):
        return WishlistItem.PRODUCT_TYPE_POSTER
    if val in ('MERCHANDISE', 'MERCH'):
        return WishlistItem.PRODUCT_TYPE_MERCHANDISE
    return None


def _serialize_wishlist_queryset(user, request):
    rows = (
        WishlistItem.objects.filter(user=user)
        .select_related('poster__category_fk', 'poster__pricing_profile', 'merchandise_product__category')
        .prefetch_related(
            'poster__size_pricings__tiers',
            'poster__categories',
            'poster__materials',
            'poster__custom_pricing_options',
            'merchandise_product__categories',
            'merchandise_product__images',
            'merchandise_product__variants',
        )
        .order_by('-created_at', '-id')
    )
    ctx = {'request': request, 'public_only': True}
    items = []
    for row in rows:
        if row.product_type == WishlistItem.PRODUCT_TYPE_POSTER and row.poster_id:
            p = row.poster
            if not p or p.is_archived or not p.is_active:
                continue
            p_data = PosterSerializer(p, context=ctx).data
            items.append({
                'wishlist_id': row.id,
                'product_type': 'poster',
                'product_id': p.id,
                'added_at': row.created_at.isoformat() if row.created_at else None,
                'product': p_data,
            })
        elif row.product_type == WishlistItem.PRODUCT_TYPE_MERCHANDISE and row.merchandise_product_id:
            m = row.merchandise_product
            if not m or m.is_archived or not m.is_active:
                continue
            m_data = MerchandiseProductPublicSerializer(m, context=ctx).data
            items.append({
                'wishlist_id': row.id,
                'product_type': 'merchandise',
                'product_id': m.id,
                'added_at': row.created_at.isoformat() if row.created_at else None,
                'product': m_data,
            })
    return items


@method_decorator(never_cache, name='dispatch')
class WishlistListCreateView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        items = _serialize_wishlist_queryset(request.user, request)
        return Response({'count': len(items), 'results': items}, status=status.HTTP_200_OK)

    def post(self, request):
        p_type = _norm_type(request.data.get('product_type'))
        raw_id = request.data.get('product_id') or request.data.get('id')
        if not p_type:
            return Response({'error': 'Invalid product_type. Use poster or merchandise.'}, status=status.HTTP_400_BAD_REQUEST)
        try:
            pid = int(raw_id)
        except (TypeError, ValueError):
            return Response({'error': 'Valid integer product_id is required.'}, status=status.HTTP_400_BAD_REQUEST)

        if p_type == WishlistItem.PRODUCT_TYPE_POSTER:
            poster = Poster.objects.filter(pk=pid, is_active=True, is_archived=False).first()
            if not poster:
                return Response({'error': 'Poster not found or unavailable.'}, status=status.HTTP_404_NOT_FOUND)
            obj, created = WishlistItem.objects.get_or_create(
                user=request.user,
                product_type=WishlistItem.PRODUCT_TYPE_POSTER,
                poster=poster,
                defaults={'merchandise_product': None},
            )
        else:
            merch = MerchandiseProduct.objects.filter(pk=pid, is_active=True, is_archived=False).first()
            if not merch:
                return Response({'error': 'Merchandise product not found or unavailable.'}, status=status.HTTP_404_NOT_FOUND)
            obj, created = WishlistItem.objects.get_or_create(
                user=request.user,
                product_type=WishlistItem.PRODUCT_TYPE_MERCHANDISE,
                merchandise_product=merch,
                defaults={'poster': None},
            )

        return Response({
            'wishlist_id': obj.id,
            'product_type': p_type.lower(),
            'product_id': pid,
            'created': created,
        }, status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)


@method_decorator(never_cache, name='dispatch')
class WishlistDeleteView(APIView):
    permission_classes = [IsAuthenticated]

    def delete(self, request, product_type, item_id):
        p_type = _norm_type(product_type)
        if not p_type:
            return Response({'error': 'Invalid product_type.'}, status=status.HTTP_400_BAD_REQUEST)
        if p_type == WishlistItem.PRODUCT_TYPE_POSTER:
            deleted, _ = WishlistItem.objects.filter(
                user=request.user,
                product_type=WishlistItem.PRODUCT_TYPE_POSTER,
                poster_id=item_id,
            ).delete()
        else:
            deleted, _ = WishlistItem.objects.filter(
                user=request.user,
                product_type=WishlistItem.PRODUCT_TYPE_MERCHANDISE,
                merchandise_product_id=item_id,
            ).delete()
        return Response({'removed': bool(deleted), 'product_type': p_type.lower(), 'product_id': item_id})


@method_decorator(never_cache, name='dispatch')
class WishlistStatusView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        p_type = _norm_type(request.query_params.get('product_type'))
        raw_id = request.query_params.get('product_id') or request.query_params.get('id')
        if not p_type or not str(raw_id or '').isdigit():
            return Response({'error': 'Provide valid product_type and product_id.'}, status=status.HTTP_400_BAD_REQUEST)
        pid = int(raw_id)
        if p_type == WishlistItem.PRODUCT_TYPE_POSTER:
            exists = WishlistItem.objects.filter(
                user=request.user,
                product_type=WishlistItem.PRODUCT_TYPE_POSTER,
                poster_id=pid,
            ).exists()
        else:
            exists = WishlistItem.objects.filter(
                user=request.user,
                product_type=WishlistItem.PRODUCT_TYPE_MERCHANDISE,
                merchandise_product_id=pid,
            ).exists()
        return Response({'in_wishlist': exists, 'product_type': p_type.lower(), 'product_id': pid})


@method_decorator(never_cache, name='dispatch')
class WishlistSyncView(APIView):
    """
    POST /api/auth/wishlist/sync/
    Atomically merges guest localStorage wishlist items into the authenticated customer's
    PostgreSQL wishlist without creating duplicates.
    Body: { "items": [ { "product_type": "poster"|"merchandise", "product_id": 123 }, ... ] }
    """
    permission_classes = [IsAuthenticated]

    @transaction.atomic
    def post(self, request):
        raw_items = request.data.get('items', [])
        if not isinstance(raw_items, list):
            return Response({'error': 'items must be a list.'}, status=status.HTTP_400_BAD_REQUEST)
        if len(raw_items) > 100:
            return Response({'error': 'Maximum 100 wishlist items can be synced at once.'}, status=status.HTTP_400_BAD_REQUEST)

        poster_ids = set()
        merch_ids = set()
        for entry in raw_items:
            if not isinstance(entry, dict):
                continue
            p_type = _norm_type(entry.get('product_type'))
            raw_id = entry.get('product_id') or entry.get('id')
            try:
                pid = int(raw_id)
            except (TypeError, ValueError):
                continue
            if p_type == WishlistItem.PRODUCT_TYPE_POSTER:
                poster_ids.add(pid)
            elif p_type == WishlistItem.PRODUCT_TYPE_MERCHANDISE:
                merch_ids.add(pid)

        added = 0
        if poster_ids:
            valid_posters = set(
                Poster.objects.filter(pk__in=poster_ids, is_active=True, is_archived=False).values_list('id', flat=True)
            )
            existing_posters = set(
                WishlistItem.objects.filter(
                    user=request.user,
                    product_type=WishlistItem.PRODUCT_TYPE_POSTER,
                    poster_id__in=valid_posters,
                ).values_list('poster_id', flat=True)
            )
            to_create = [
                WishlistItem(user=request.user, product_type=WishlistItem.PRODUCT_TYPE_POSTER, poster_id=pid)
                for pid in (valid_posters - existing_posters)
            ]
            if to_create:
                WishlistItem.objects.bulk_create(to_create, ignore_conflicts=True)
                added += len(to_create)

        if merch_ids:
            valid_merch = set(
                MerchandiseProduct.objects.filter(pk__in=merch_ids, is_active=True, is_archived=False).values_list('id', flat=True)
            )
            existing_merch = set(
                WishlistItem.objects.filter(
                    user=request.user,
                    product_type=WishlistItem.PRODUCT_TYPE_MERCHANDISE,
                    merchandise_product_id__in=valid_merch,
                ).values_list('merchandise_product_id', flat=True)
            )
            to_create = [
                WishlistItem(user=request.user, product_type=WishlistItem.PRODUCT_TYPE_MERCHANDISE, merchandise_product_id=mid)
                for mid in (valid_merch - existing_merch)
            ]
            if to_create:
                WishlistItem.objects.bulk_create(to_create, ignore_conflicts=True)
                added += len(to_create)

        merged_items = _serialize_wishlist_queryset(request.user, request)
        return Response({
            'synced': True,
            'added_count': added,
            'count': len(merged_items),
            'results': merged_items,
        }, status=status.HTTP_200_OK)
