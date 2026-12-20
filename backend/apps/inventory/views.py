"""
Inventory Management API Views
-------------------------------
Handles:
1. Inventory overview, total stock, and low-stock notification alerts.
2. Product stock levels and status inspection.
3. Concurrency-safe stock adjustments (purchase, return, damage, manual correction).
4. Stock movement audit history and 5-second undo registration.
5. CSV export for inventory reporting.
"""

import csv
import uuid
from io import StringIO

from django.db import transaction
from django.db.models import F, Q, Sum
from django.http import HttpResponse
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from rest_framework import generics, status, serializers
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import StockMovement
from .serializers import (
    StockMovementSerializer,
    StockMovementCreateSerializer,
    InventoryProductSerializer,
)
from apps.products.models import Poster
from apps.admin_auth.permissions import IsMongoDBAdminAuthenticated


def _write_inventory_audit(admin_username, action, extra=None):
    """Logs inventory adjustments to MongoDB admin audit log."""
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


class InventoryPagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = 'page_size'
    max_page_size = 100


# ============================================================================
# 1. Inventory Overview & Stats
# ============================================================================

@method_decorator(never_cache, name='dispatch')
class InventoryOverviewView(APIView):
    """
    GET /api/admin-portal/inventory/overview/
    Returns high-level inventory metrics:
    - total stock count
    - available products
    - low-stock count and out-of-stock count
    - estimated stock valuation (cost-based or price-based)
    - active low-stock notification items
    - recent stock movements
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def get(self, request):
        posters = Poster.objects.filter(is_archived=False, is_active=True)

        total_stock = posters.aggregate(total=Sum('stock'))['total'] or 0
        total_products = posters.count()
        available_products = posters.filter(stock__gt=0).count()
        out_of_stock_products = posters.filter(stock=0).count()

        # Low stock: stock > 0 and stock <= low_stock_threshold
        low_stock_qs = posters.filter(stock__gt=0, stock__lte=F('low_stock_threshold'))
        low_stock_products = low_stock_qs.count()

        # Valuation
        stock_value = 0.0
        for p in posters.only('stock', 'cost_price', 'base_price'):
            unit_val = p.cost_price if p.cost_price is not None else p.base_price
            if unit_val is not None:
                stock_value += float(unit_val) * p.stock

        # Low stock alert items (up to 15 urgently needing restock)
        alert_items = Poster.objects.filter(
            is_archived=False, is_active=True
        ).filter(
            Q(stock=0) | Q(stock__lte=F('low_stock_threshold'))
        ).order_by('stock', 'title')[:15]

        # Recent movements
        recent_movements = StockMovement.objects.select_related('poster', 'order').order_by('-created_at')[:10]

        return Response({
            'total_stock': total_stock,
            'total_products': total_products,
            'available_products': available_products,
            'low_stock_products': low_stock_products,
            'out_of_stock_products': out_of_stock_products,
            'estimated_stock_value': round(stock_value, 2),
            'low_stock_items': InventoryProductSerializer(alert_items, many=True, context={'request': request}).data,
            'recent_movements': StockMovementSerializer(recent_movements, many=True, context={'request': request}).data,
        }, status=status.HTTP_200_OK)


# ============================================================================
# 2. Product Stock Levels List
# ============================================================================

@method_decorator(never_cache, name='dispatch')
class InventoryProductListView(generics.ListAPIView):
    """
    GET /api/admin-portal/inventory/products/
    Lists products with stock counts, status badges, thresholds, and filters.
    Query params:
    - search: search by title, bengali_title, SKU, category
    - status: 'all', 'low', 'out', 'in_stock', 'archived'
    - category: category name
    - ordering: 'stock', '-stock', 'title'
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]
    serializer_class = InventoryProductSerializer
    pagination_class = InventoryPagination

    def get_queryset(self):
        qs = Poster.objects.select_related('category_fk').order_by('stock', 'title')

        status_filter = self.request.query_params.get('status', 'all').strip().lower()
        if status_filter == 'low':
            qs = qs.filter(is_archived=False, is_active=True, stock__gt=0, stock__lte=F('low_stock_threshold'))
        elif status_filter == 'out':
            qs = qs.filter(is_archived=False, is_active=True, stock=0)
        elif status_filter == 'in_stock':
            qs = qs.filter(is_archived=False, is_active=True, stock__gt=F('low_stock_threshold'))
        elif status_filter == 'archived':
            qs = qs.filter(is_archived=True)
        else:
            qs = qs.filter(is_archived=False)

        category = self.request.query_params.get('category', '').strip()
        if category and category != 'all':
            qs = qs.filter(
                Q(category__iexact=category) |
                Q(category_fk__name_en__iexact=category) |
                Q(category_fk__slug__iexact=category)
            )

        search = self.request.query_params.get('search', '').strip()
        if search:
            qs = qs.filter(
                Q(title__icontains=search) |
                Q(bengali_title__icontains=search) |
                Q(sku__icontains=search) |
                Q(category__icontains=search) |
                Q(category_fk__name_en__icontains=search)
            ).distinct()

        ordering = self.request.query_params.get('ordering', '').strip()
        if ordering in ('stock', '-stock', 'title', '-title', 'updated_at', '-updated_at'):
            qs = qs.order_by(ordering)

        return qs


# ============================================================================
# 3. Stock Movements (List & Adjust)
# ============================================================================

@method_decorator(never_cache, name='dispatch')
class StockMovementListView(generics.ListCreateAPIView):
    """
    GET  /api/admin-portal/inventory/movements/  (or /api/admin-portal/inventory/)
    Lists chronological stock movements.
    POST /api/admin-portal/inventory/movements/  (or /api/admin-portal/inventory/)
    Performs concurrency-safe stock adjustment with 5-second undo support.
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]
    pagination_class = InventoryPagination

    def get_serializer_class(self):
        if self.request.method == 'POST':
            return StockMovementCreateSerializer
        return StockMovementSerializer

    def get_queryset(self):
        queryset = StockMovement.objects.select_related('poster', 'order').order_by('-created_at')
        poster_id = self.request.query_params.get('poster_id')
        movement_type = self.request.query_params.get('type')
        search = self.request.query_params.get('search', '').strip()

        if poster_id:
            queryset = queryset.filter(poster_id=poster_id)
        if movement_type and movement_type != 'all':
            queryset = queryset.filter(movement_type=movement_type)
        if search:
            queryset = queryset.filter(
                Q(poster__title__icontains=search) |
                Q(poster__sku__icontains=search) |
                Q(reason__icontains=search) |
                Q(admin__icontains=search)
            )

        date_from = self.request.query_params.get('date_from')
        date_to = self.request.query_params.get('date_to')
        if date_from:
            try:
                queryset = queryset.filter(created_at__date__gte=date_from)
            except Exception:
                pass
        if date_to:
            try:
                queryset = queryset.filter(created_at__date__lte=date_to)
            except Exception:
                pass

        return queryset

    def create(self, request, *args, **kwargs):
        serializer = StockMovementCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        poster_pk = serializer.validated_data['poster'].pk
        quantity_change = serializer.validated_data['quantity_change']
        movement_type = serializer.validated_data['movement_type']
        reason = serializer.validated_data['reason']
        note = serializer.validated_data.get('note', '')
        admin_username = request.admin_user['username']

        # Concurrency-safe atomic transaction with row locking
        with transaction.atomic():
            poster = Poster.objects.select_for_update().get(pk=poster_pk)
            previous_stock = poster.stock
            running_balance = previous_stock + quantity_change

            if running_balance < 0:
                return Response(
                    {
                        'error': f'Insufficient stock. Cannot deduct {abs(quantity_change)} units from current stock of {previous_stock}.',
                        'code': 'insufficient_stock',
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            # Update poster stock
            poster.stock = running_balance
            poster.save(update_fields=['stock', 'updated_at'])
            try:
                from apps.notifications.services import notify_stock_level
                notify_stock_level(poster, actor=request.admin_user['username'])
            except Exception:
                pass

            # Create movement
            movement = StockMovement.objects.create(
                poster=poster,
                movement_type=movement_type,
                quantity_change=quantity_change,
                running_balance=running_balance,
                reason=reason,
                admin=admin_username,
                note=note,
                order=serializer.validated_data.get('order'),
            )

            undo_action_id = str(uuid.uuid4())
            from apps.undo.models import UndoAction
            UndoAction.objects.create(
                action_id=undo_action_id,
                action_type='STOCK_ADJUSTMENT',
                admin_username=admin_username,
                admin_id=str(request.admin_user.get('_id', '')),
                affected_record_id=str(movement.id),
                affected_record_type='StockMovement',
                previous_state={'stock': previous_stock},
                restoration_data={'current_stock': running_balance},
                expiry_at=timezone.now() + timezone.timedelta(seconds=5),
            )

            # Audit log
            _write_inventory_audit(admin_username, 'STOCK_ADJUSTED', {
                'poster_id': poster.id,
                'poster_title': poster.title,
                'movement_type': movement_type,
                'quantity_change': quantity_change,
                'previous_stock': previous_stock,
                'new_stock': running_balance,
                'reason': reason,
            })

        output_data = StockMovementSerializer(movement, context={'request': request}).data
        response_payload = {
            'movement': output_data,
            'message': f"Stock for \"{poster.title}\" adjusted ({'+' if quantity_change > 0 else ''}{quantity_change}). New stock: {running_balance}.",
        }
        response_payload['undo'] = {
            'action_id': undo_action_id,
            'expires_in_seconds': 5,
        }

        return Response(response_payload, status=status.HTTP_201_CREATED)


# ============================================================================
# 4. CSV Export for Inventory
# ============================================================================

@method_decorator(never_cache, name='dispatch')
class InventoryCsvExportView(APIView):
    """
    GET /api/admin-portal/inventory/export.csv
    Exports inventory status or movement history as CSV.
    Query param type='movements' or 'stock' (default 'stock')
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def get(self, request):
        export_type = request.query_params.get('type', 'stock').strip().lower()
        output = StringIO()

        from utils.security_validation import sanitize_csv_cell
        if export_type == 'movements':
            fields = ['id', 'poster_id', 'poster_title', 'movement_type', 'quantity_change', 'running_balance', 'reason', 'admin', 'created_at']
            writer = csv.writer(output)
            writer.writerow(['Movement ID', 'Poster ID', 'Poster Title', 'Type', 'Quantity Change', 'Balance After', 'Reason', 'Admin', 'Timestamp'])
            movements = StockMovement.objects.select_related('poster').order_by('-created_at')[:2000]
            for m in movements:
                writer.writerow([
                    m.id,
                    m.poster_id,
                    sanitize_csv_cell(m.poster.title if m.poster else ''),
                    sanitize_csv_cell(m.get_movement_type_display()),
                    m.quantity_change,
                    m.running_balance,
                    sanitize_csv_cell(m.reason),
                    sanitize_csv_cell(m.admin),
                    m.created_at.strftime('%Y-%m-%d %H:%M:%S'),
                ])
            filename = f"stock_movements_{timezone.now().strftime('%Y%m%d')}.csv"
        else:
            writer = csv.writer(output)
            writer.writerow(['Product ID', 'English Title', 'Bengali Title', 'SKU', 'Category', 'Current Stock', 'Low-Stock Threshold', 'Status', 'Cost Price (₹)', 'Selling Price (₹)', 'Stock Value (₹)', 'Last Updated'])
            posters = Poster.objects.filter(is_archived=False).order_by('stock', 'title')
            ids_param = request.query_params.get('ids', '').strip()
            if ids_param:
                try:
                    selected_ids = [int(x.strip()) for x in ids_param.split(',') if x.strip()]
                except ValueError:
                    return Response({'error': 'Invalid product IDs filter.'}, status=status.HTTP_400_BAD_REQUEST)
                if selected_ids:
                    posters = posters.filter(pk__in=selected_ids)
            for p in posters:
                thresh = p.low_stock_threshold or 5
                st = 'OUT OF STOCK' if p.stock == 0 else ('LOW STOCK' if p.stock <= thresh else 'IN STOCK')
                unit_val = p.cost_price if p.cost_price is not None else p.base_price
                val = round(float(unit_val) * p.stock, 2) if unit_val else 0
                writer.writerow([
                    p.id,
                    sanitize_csv_cell(p.title),
                    sanitize_csv_cell(p.bengali_title),
                    sanitize_csv_cell(p.sku),
                    sanitize_csv_cell(p.category),
                    p.stock,
                    thresh,
                    st,
                    p.cost_price or '',
                    p.base_price,
                    val,
                    p.updated_at.strftime('%Y-%m-%d %H:%M:%S'),
                ])
            filename = f"inventory_levels_{timezone.now().strftime('%Y%m%d')}.csv"

        response = HttpResponse(output.getvalue(), content_type='text/csv; charset=utf-8')
        response['Content-Disposition'] = f'attachment; filename="{filename}"'
        return response


class StockAdjustmentError(Exception):
    pass


def apply_stock_adjustment(
    *,
    poster_id,
    movement_type,
    reason,
    admin_username,
    quantity_change=None,
    target_stock=None,
    note='',
):
    """
    Shared concurrency-safe stock adjustment helper used by both single and bulk
    inventory adjustment endpoints. Always creates a StockMovement audit entry.
    """
    with transaction.atomic():
        try:
            poster = Poster.objects.select_for_update().get(pk=poster_id)
        except Poster.DoesNotExist:
            raise StockAdjustmentError('Product not found.')

        if poster.is_archived:
            raise StockAdjustmentError('Cannot adjust stock for an archived/deleted product.')

        previous_stock = poster.stock
        if target_stock is not None:
            if target_stock < 0:
                raise StockAdjustmentError('Target stock cannot be negative.')
            delta = target_stock - previous_stock
        else:
            delta = int(quantity_change)

        if delta == 0:
            raise StockAdjustmentError('Quantity change results in zero stock difference.')

        running_balance = previous_stock + delta
        if running_balance < 0:
            raise StockAdjustmentError(
                f'Insufficient stock. Cannot deduct {abs(delta)} units from current stock of {previous_stock}.'
            )

        poster.stock = running_balance
        poster.save(update_fields=['stock', 'updated_at'])
        try:
            from apps.notifications.services import notify_stock_level
            notify_stock_level(poster, actor=admin_username)
        except Exception:
            pass

        movement = StockMovement.objects.create(
            poster=poster,
            movement_type=movement_type,
            quantity_change=delta,
            running_balance=running_balance,
            reason=reason,
            admin=admin_username,
            note=note,
        )

        _write_inventory_audit(admin_username, 'STOCK_ADJUSTED', {
            'poster_id': poster.id,
            'poster_title': poster.title,
            'movement_type': movement_type,
            'quantity_change': delta,
            'previous_stock': previous_stock,
            'new_stock': running_balance,
            'reason': reason,
            'bulk': True,
        })

        return poster, movement, previous_stock, running_balance


@method_decorator(never_cache, name='dispatch')
class InventoryBulkAdjustView(APIView):
    """
    POST /api/admin-portal/inventory/bulk-adjust/
    Per-record partial-success bulk stock adjustment & stock correction.
    Reuses apply_stock_adjustment() to enforce locking, movement history, and negative-stock guards.
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def post(self, request):
        movement_type = str(request.data.get('movement_type') or 'ADJUSTMENT').strip().upper()
        reason = str(request.data.get('reason') or '').strip()
        note = str(request.data.get('note') or '').strip()
        raw_items = request.data.get('items')

        allowed_types = {choice[0] for choice in StockMovement.MOVEMENT_TYPES}
        if movement_type not in allowed_types:
            return Response(
                {'error': f'Invalid movement type "{movement_type}".'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if not reason:
            return Response(
                {'error': 'A stock adjustment reason is required.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if not isinstance(raw_items, list) or not raw_items:
            return Response(
                {'error': 'Provide a non-empty list of inventory items to adjust.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        parsed_items = []
        seen_ids = set()
        for entry in raw_items:
            if not isinstance(entry, dict):
                return Response({'error': 'Each item entry must be an object.'}, status=status.HTTP_400_BAD_REQUEST)
            try:
                pid = int(entry.get('poster_id'))
            except (TypeError, ValueError):
                return Response({'error': 'Invalid poster_id in payload.'}, status=status.HTTP_400_BAD_REQUEST)
            if pid in seen_ids:
                return Response({'error': f'Duplicate product ID #{pid} in bulk request.'}, status=status.HTTP_400_BAD_REQUEST)
            seen_ids.add(pid)

            has_target = entry.get('target_stock') is not None and entry.get('target_stock') != ''
            has_delta = entry.get('quantity_change') is not None and entry.get('quantity_change') != ''
            if not has_target and not has_delta:
                return Response(
                    {'error': f'Provide quantity_change or target_stock for product #{pid}.'},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            try:
                target_stock = int(entry['target_stock']) if has_target else None
                quantity_change = int(entry['quantity_change']) if has_delta else None
            except (TypeError, ValueError):
                return Response(
                    {'error': f'Quantity must be an integer for product #{pid}.'},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            parsed_items.append({
                'poster_id': pid,
                'target_stock': target_stock,
                'quantity_change': quantity_change,
            })

        admin_username = request.admin_user.get('username', 'admin')
        results = []
        succeeded_count = 0
        failed_count = 0

        for item in parsed_items:
            pid = item['poster_id']
            poster_obj = Poster.objects.filter(pk=pid).only('id', 'title').first()
            label = poster_obj.title if poster_obj else f'Poster #{pid}'
            try:
                poster, movement, prev_stock, new_stock = apply_stock_adjustment(
                    poster_id=pid,
                    movement_type=movement_type,
                    reason=reason,
                    admin_username=admin_username,
                    quantity_change=item['quantity_change'],
                    target_stock=item['target_stock'],
                    note=note,
                )
                succeeded_count += 1
                results.append({
                    'id': pid,
                    'poster_id': pid,
                    'label': poster.title,
                    'status': 'success',
                    'previous_stock': prev_stock,
                    'new_stock': new_stock,
                    'movement_id': movement.id,
                    'message': f'Stock updated from {prev_stock} to {new_stock}.',
                })
            except StockAdjustmentError as exc:
                failed_count += 1
                results.append({
                    'id': pid,
                    'poster_id': pid,
                    'label': label,
                    'status': 'failed',
                    'message': str(exc),
                })

        return Response(
            {
                'total': len(parsed_items),
                'succeeded_count': succeeded_count,
                'failed_count': failed_count,
                'results': results,
            },
            status=status.HTTP_200_OK,
        )

