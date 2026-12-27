from django.db.models import Q
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from rest_framework import status
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.admin_auth.permissions import IsMongoDBAdminAuthenticated
from .models import RecycleBinEntry
from .services import (
    RecycleBinConflictError,
    permanently_delete_recycle_entry,
    restore_recycle_entry,
)


class RecycleBinPagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = 'page_size'
    max_page_size = 100


def _serialize_entry(entry):
    return {
        'id': entry.id,
        'item_type': entry.item_type,
        'item_type_display': entry.get_item_type_display(),
        'original_id': entry.original_id,
        'item_name': entry.item_name,
        'original_section': entry.original_section,
        'deleted_by': entry.deleted_by,
        'deleted_at': entry.deleted_at.isoformat() if entry.deleted_at else None,
        'metadata': entry.metadata or {},
    }


@method_decorator(never_cache, name='dispatch')
class RecycleBinListView(APIView):
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def get(self, request):
        qs = RecycleBinEntry.objects.all()
        search = request.query_params.get('search', '').strip()
        if search:
            qs = qs.filter(
                Q(item_name__icontains=search)
                | Q(original_id__icontains=search)
                | Q(deleted_by__icontains=search)
                | Q(original_section__icontains=search)
            )
        item_type = request.query_params.get('item_type', '').strip().upper()
        if item_type and item_type != 'ALL':
            qs = qs.filter(item_type=item_type)

        date_from = request.query_params.get('date_from', '').strip()
        if date_from:
            qs = qs.filter(deleted_at__date__gte=date_from)
        date_to = request.query_params.get('date_to', '').strip()
        if date_to:
            qs = qs.filter(deleted_at__date__lte=date_to)

        ordering = request.query_params.get('ordering', 'newest').strip().lower()
        qs = qs.order_by('deleted_at', 'id') if ordering == 'oldest' else qs.order_by('-deleted_at', '-id')

        paginator = RecycleBinPagination()
        page = paginator.paginate_queryset(qs, request)
        return paginator.get_paginated_response([_serialize_entry(e) for e in page])


@method_decorator(never_cache, name='dispatch')
class RecycleBinRestoreView(APIView):
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def post(self, request, pk):
        entry = RecycleBinEntry.objects.filter(pk=pk).first()
        if not entry:
            return Response({'error': 'Recycle Bin entry not found.'}, status=status.HTTP_404_NOT_FOUND)
        try:
            result = restore_recycle_entry(entry, request.admin_user['username'])
        except RecycleBinConflictError as exc:
            return Response({'error': exc.detail}, status=exc.status_code)
        return Response({'message': f'"{result["item_name"]}" restored to its original section.', **result}, status=status.HTTP_200_OK)


@method_decorator(never_cache, name='dispatch')
class RecycleBinPermanentDeleteView(APIView):
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def delete(self, request, pk):
        entry = RecycleBinEntry.objects.filter(pk=pk).first()
        if not entry:
            return Response({'error': 'Recycle Bin entry not found.'}, status=status.HTTP_404_NOT_FOUND)
        try:
            result = permanently_delete_recycle_entry(entry, request.admin_user['username'])
        except RecycleBinConflictError as exc:
            return Response({'error': exc.detail}, status=exc.status_code)
        return Response({'message': f'"{result["item_name"]}" permanently deleted.', **result}, status=status.HTTP_200_OK)


@method_decorator(never_cache, name='dispatch')
class RecycleBinBulkRestoreView(APIView):
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def post(self, request):
        ids = request.data.get('ids') if isinstance(request.data, dict) else None
        if not isinstance(ids, list) or not ids:
            return Response({'error': 'Provide a non-empty list of IDs.'}, status=status.HTTP_400_BAD_REQUEST)
        results = []
        succeeded = 0
        failed = 0
        for raw_id in ids:
            entry = RecycleBinEntry.objects.filter(pk=int(raw_id)).first() if str(raw_id).isdigit() else None
            if not entry:
                failed += 1
                results.append({'id': raw_id, 'status': 'failed', 'message': 'Not found.'})
                continue
            try:
                res = restore_recycle_entry(entry, request.admin_user['username'])
                succeeded += 1
                results.append({'id': raw_id, 'status': 'success', 'message': f'Restored {res["item_name"]}.'})
            except RecycleBinConflictError as exc:
                failed += 1
                results.append({'id': raw_id, 'status': 'failed', 'message': exc.detail})
        return Response({'succeeded': succeeded, 'failed': failed, 'results': results}, status=status.HTTP_200_OK)


@method_decorator(never_cache, name='dispatch')
class RecycleBinBulkPermanentDeleteView(APIView):
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def post(self, request):
        ids = request.data.get('ids') if isinstance(request.data, dict) else None
        if not isinstance(ids, list) or not ids:
            return Response({'error': 'Provide a non-empty list of IDs.'}, status=status.HTTP_400_BAD_REQUEST)
        results = []
        succeeded = 0
        failed = 0
        for raw_id in ids:
            entry = RecycleBinEntry.objects.filter(pk=int(raw_id)).first() if str(raw_id).isdigit() else None
            if not entry:
                failed += 1
                results.append({'id': raw_id, 'status': 'failed', 'message': 'Not found.'})
                continue
            try:
                res = permanently_delete_recycle_entry(entry, request.admin_user['username'])
                succeeded += 1
                results.append({'id': raw_id, 'status': 'success', 'message': f'Deleted {res["item_name"]}.'})
            except RecycleBinConflictError as exc:
                failed += 1
                results.append({'id': raw_id, 'status': 'failed', 'message': exc.detail})
        return Response({'succeeded': succeeded, 'failed': failed, 'results': results}, status=status.HTTP_200_OK)
