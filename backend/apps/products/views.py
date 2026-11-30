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
from apps.admin_auth.permissions import IsMongoDBAdminAuthenticated
from utils.rate_limiting import TokenBucketThrottle


# ============================================================================
# Public Storefront Views
# ============================================================================

class PosterPagination(PageNumberPagination):
    page_size = 12
    page_size_query_param = 'page_size'
    max_page_size = 100


class PublicPosterListView(generics.ListAPIView):
    """
    GET /api/products/ - List public product catalog.
    """
    permission_classes = [AllowAny]
    serializer_class = PosterSerializer
    pagination_class = PosterPagination
    throttle_classes = [TokenBucketThrottle]
    token_bucket_scope = 'product_search'

    def get_queryset(self):
        queryset = Poster.objects.filter(is_active=True, is_archived=False).select_related('category_fk').prefetch_related('collection_items')

        category_slug = self.request.query_params.get('category')
        if category_slug:
            queryset = queryset.filter(category_fk__slug=category_slug)

        search = self.request.query_params.get('search', '').strip()
        if search:
            queryset = queryset.filter(title__icontains=search)

        collection_slug = self.request.query_params.get('collection')
        if collection_slug:
            queryset = queryset.filter(collection_items__collection__slug=collection_slug).distinct()

        return queryset.order_by('-created_at')


class PublicPosterDetailView(generics.RetrieveAPIView):
    """
    GET /api/products/<pk>/ - Product detail view.
    """
    permission_classes = [AllowAny]
    serializer_class = PosterSerializer
    queryset = Poster.objects.filter(is_active=True, is_archived=False).select_related('category_fk').prefetch_related('collection_items')
    throttle_classes = [TokenBucketThrottle]
    token_bucket_scope = 'product_detail'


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

    def get_queryset(self):
        qs = Poster.objects.select_related('category_fk').prefetch_related('collection_items').order_by('-created_at')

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
            qs = qs.filter(
                Q(category__iexact=category_filter) |
                Q(category_fk__slug__iexact=category_filter) |
                Q(category_fk__name_en__iexact=category_filter)
            )

        search = self.request.query_params.get('search', '').strip()
        if search:
            qs = qs.filter(
                Q(title__icontains=search) |
                Q(bengali_title__icontains=search) |
                Q(sku__icontains=search) |
                Q(tags__icontains=search)
            ).distinct()

        for flag in ('featured', 'new_arrival', 'best_seller'):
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

    def get_queryset(self):
        return Poster.objects.select_related('category_fk').prefetch_related('collection_items')

    def perform_update(self, serializer):
        poster = serializer.save()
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

    @transaction.atomic
    def destroy(self, request, *args, **kwargs):
        """Return the undo action_id and 200 (not 204) so the frontend can display the undo toast."""
        instance = self.get_object()
        from apps.undo.models import UndoAction
        undo_action_id = str(uuid.uuid4())
        UndoAction.objects.create(
            action_id=undo_action_id,
            action_type='PRODUCT_DELETE',
            admin_username=request.admin_user['username'],
            admin_id=str(request.admin_user.get('_id', '')),
            affected_record_id=str(instance.id),
            affected_record_type='Poster',
            previous_state={
                'title': instance.title,
                'description': instance.description,
                'category': instance.category,
                'category_fk_id': instance.category_fk_id,
                'base_price': str(instance.base_price),
                'stock': instance.stock,
                'is_active': instance.is_active,
                'is_archived': instance.is_archived,
                'image': str(instance.image) if instance.image else None,
            },
            restoration_data={'expected_is_active': False, 'expected_is_archived': True},
            expiry_at=timezone.now() + timezone.timedelta(seconds=5),
        )

        _write_audit(request.admin_user['username'], 'PRODUCT_DELETED', {
            'poster_id': instance.id,
            'poster_title': instance.title,
        })
        from django.db.models import ProtectedError
        try:
            instance.delete()
            msg = f'"{instance.title}" was deleted successfully from the database.'
        except ProtectedError:
            instance.is_archived = True
            instance.is_active = False
            instance.save(update_fields=['is_archived', 'is_active', 'updated_at'])
            msg = f'"{instance.title}" is linked to existing order items and was archived to protect sales history.'

        return Response({
            'detail': msg,
            'undo': {'action_id': undo_action_id, 'expires_in_seconds': 5},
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
        _write_audit(request.admin_user['username'], 'PRODUCT_DUPLICATED', {
            'original_id': original.id,
            'copy_id': copy.id,
            'poster_title': original.title,
        })
        serializer = PosterSerializer(copy, context={'request': request})
        return Response(serializer.data, status=status.HTTP_201_CREATED)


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

        from apps.undo.models import UndoAction
        was_active = poster.is_active
        was_archived = poster.is_archived
        action_id = str(uuid.uuid4())
        UndoAction.objects.create(
            action_id=action_id,
            action_type='PRODUCT_ARCHIVE',
            admin_username=request.admin_user['username'],
            admin_id=str(request.admin_user.get('_id', '')),
            affected_record_id=str(poster.id),
            affected_record_type='Poster',
            previous_state={'is_active': was_active, 'is_archived': was_archived},
            restoration_data={
                'expected_is_active': action == 'activate',
                'expected_is_archived': action == 'archive',
            },
            expiry_at=timezone.now() + timezone.timedelta(seconds=5),
        )

        poster.is_archived = action == 'archive'
        poster.is_active = action == 'activate'
        poster.save(update_fields=['is_archived', 'is_active', 'updated_at'])
        audit_action = 'PRODUCT_ARCHIVED' if action == 'archive' else 'PRODUCT_ACTIVATED'
        _write_audit(request.admin_user['username'], audit_action, {
            'poster_id': poster.id, 'poster_title': poster.title,
        })
        message = f'"{poster.title}" {"archived" if action == "archive" else "activated"}.'
        return Response({
            'detail': message,
            'undo': {'action_id': action_id, 'expires_in_seconds': 5},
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

        if action not in {'activate', 'deactivate', 'archive', 'change_category', 'update_flags'}:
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
        if action == 'change_category':
            target_category_name = str(request.data.get('category') or '').strip()
            if not target_category_name:
                return Response({'error': 'Target category is required.'}, status=status.HTTP_400_BAD_REQUEST)
            target_category_obj = Category.objects.filter(name_en__iexact=target_category_name).first()
            if target_category_obj:
                target_category_name = target_category_obj.name_en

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
                            results.append({'id': pid, 'label': label, 'status': 'failed', 'message': 'Product is already archived.'})
                            continue
                        poster.is_archived = True
                        poster.is_active = False
                        poster.save(update_fields=['is_archived', 'is_active', 'updated_at'])
                        succeeded_count += 1
                        results.append({'id': pid, 'label': label, 'status': 'success', 'message': 'Archived.'})

                    elif action == 'change_category':
                        if poster.is_archived:
                            failed_count += 1
                            results.append({'id': pid, 'label': label, 'status': 'failed', 'message': 'Cannot change category of an archived product.'})
                            continue
                        poster.category = target_category_name
                        update_fields = ['category', 'updated_at']
                        if target_category_obj is not None:
                            poster.category_fk = target_category_obj
                            update_fields.append('category_fk')
                        poster.save(update_fields=update_fields)
                        succeeded_count += 1
                        results.append({'id': pid, 'label': label, 'status': 'success', 'message': f'Category changed to {target_category_name}.'})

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

        return Response(
            {
                'total': len(ids),
                'succeeded_count': succeeded_count,
                'failed_count': failed_count,
                'results': results,
            },
            status=status.HTTP_200_OK,
        )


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
        from apps.undo.models import UndoAction
        from apps.admin_auth.mongo import get_admin_logs_collection
        from django.utils import timezone

        self.undo_action_id = str(uuid.uuid4())
        poster_ids = list(instance.posters.values_list('id', flat=True))
        UndoAction.objects.create(
            action_id=self.undo_action_id,
            action_type='CATEGORY_DELETE',
            admin_username=self.request.admin_user['username'],
            admin_id=str(self.request.admin_user.get('_id', '')),
            affected_record_id=str(instance.id),
            affected_record_type='Category',
            previous_state={
                'name_en': instance.name_en,
                'name_bn': instance.name_bn,
                'slug': instance.slug,
                'description': instance.description,
                'display_order': instance.display_order,
                'is_active': instance.is_active,
                'thumbnail': instance.thumbnail.name if instance.thumbnail else None,
                'poster_ids': poster_ids,
            },
            restoration_data={'is_active': instance.is_active},
            expiry_at=timezone.now() + timezone.timedelta(seconds=5),
        )
        try:
            get_admin_logs_collection().insert_one({
                'admin': self.request.admin_user['username'],
                'action': 'CATEGORY_DELETED',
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
        self.perform_destroy(instance)
        return Response({
            'message': f'Category "{instance.name_en}" deleted.',
            'undo_action_id': self.undo_action_id,
            'expires_in_seconds': 5,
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
        from apps.undo.models import UndoAction
        from apps.admin_auth.mongo import get_admin_logs_collection
        from django.utils import timezone

        self.undo_action_id = str(uuid.uuid4())
        items = list(instance.items.values('poster_id', 'display_order'))
        UndoAction.objects.create(
            action_id=self.undo_action_id,
            action_type='COLLECTION_DELETE',
            admin_username=self.request.admin_user['username'],
            admin_id=str(self.request.admin_user.get('_id', '')),
            affected_record_id=str(instance.id),
            affected_record_type='Collection',
            previous_state={
                'name_en': instance.name_en,
                'name_bn': instance.name_bn,
                'slug': instance.slug,
                'rule_type': instance.rule_type,
                'rule_value': instance.rule_value,
                'display_order': instance.display_order,
                'is_active': instance.is_active,
                'description': instance.description,
                'product_ids': [item['poster_id'] for item in items],
                'items': items,
            },
            restoration_data={'is_active': instance.is_active},
            expiry_at=timezone.now() + timezone.timedelta(seconds=5),
        )
        try:
            get_admin_logs_collection().insert_one({
                'admin': self.request.admin_user['username'],
                'action': 'COLLECTION_DELETED',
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
        self.perform_destroy(instance)
        return Response({
            'message': f'Collection "{instance.name_en}" deleted.',
            'undo_action_id': self.undo_action_id,
            'expires_in_seconds': 5,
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
            matched_posters = list(base_qs.filter(Q(is_featured=True) | Q(tags__icontains='trending')).order_by('-created_at')[:50])
            if not matched_posters:
                matched_posters = list(base_qs.filter(is_featured=True)[:15])
        elif rule_type == 'FESTIVAL_SPECIAL':
            matched_posters = list(base_qs.filter(tags__icontains='festival').order_by('-created_at')[:50])
        elif rule_type == 'LIMITED_EDITION':
            matched_posters = list(base_qs.filter(tags__icontains='limited').order_by('-created_at')[:50])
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