"""
Promotions Management API Views
--------------------------------
Handles listing, creating, updating, activating/deactivating,
deleting, and viewing usage history for coupons.
"""

from decimal import Decimal
import uuid
from django.db.models import Q, Sum
from django.db import transaction
from django.http import Http404
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from rest_framework import generics, status
from rest_framework.response import Response
from rest_framework.pagination import PageNumberPagination
from rest_framework.views import APIView

from .models import Coupon, CouponUsage
from .serializers import (
    CouponSerializer,
    CouponCreateUpdateSerializer,
    CouponUsageSerializer,
)
from apps.admin_auth.permissions import IsMongoDBAdminAuthenticated


class CouponPagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = 'page_size'
    max_page_size = 100


@method_decorator(never_cache, name='dispatch')
class CouponListView(generics.ListCreateAPIView):
    """
    GET  /api/admin-portal/coupons/ - List coupons with search and filters.
    POST /api/admin-portal/coupons/ - Create new coupon.
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]
    pagination_class = CouponPagination

    def get_serializer_class(self):
        if self.request.method == 'POST':
            return CouponCreateUpdateSerializer
        return CouponSerializer

    def get_queryset(self):
        queryset = Coupon.objects.all().prefetch_related('applicable_products', 'applicable_categories').order_by('-created_at')

        search = self.request.query_params.get('search', '').strip()
        discount_type = self.request.query_params.get('discount_type')
        status_param = self.request.query_params.get('status')

        if search:
            queryset = queryset.filter(code__icontains=search)

        if discount_type and discount_type != 'ALL':
            queryset = queryset.filter(discount_type=discount_type)

        now = timezone.now()
        if status_param == 'active':
            queryset = queryset.filter(is_active=True, expiry_date__gt=now, start_date__lte=now)
        elif status_param == 'inactive':
            queryset = queryset.filter(is_active=False)
        elif status_param == 'expired':
            queryset = queryset.filter(expiry_date__lte=now)

        return queryset

    def perform_create(self, serializer):
        coupon = serializer.save()
        try:
            from apps.admin_auth.mongo import get_admin_logs_collection
            get_admin_logs_collection().insert_one({
                'admin': self.request.admin_user.get('username', 'admin'),
                'action': 'COUPON_CREATED',
                'coupon_id': coupon.id,
                'coupon_code': coupon.code,
                'discount_type': coupon.discount_type,
                'timestamp': timezone.now(),
            })
        except Exception:
            pass


@method_decorator(never_cache, name='dispatch')
class CouponDetailView(generics.RetrieveUpdateDestroyAPIView):
    """
    GET    /api/admin-portal/coupons/<pk>/ - Get coupon details.
    PATCH  /api/admin-portal/coupons/<pk>/ - Update coupon.
    DELETE /api/admin-portal/coupons/<pk>/ - Delete coupon (with UndoAction).
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def get_serializer_class(self):
        if self.request.method in ['PATCH', 'PUT']:
            return CouponCreateUpdateSerializer
        return CouponSerializer

    def get_queryset(self):
        return Coupon.objects.prefetch_related('applicable_products', 'applicable_categories')

    def get_object(self):
        queryset = self.filter_queryset(self.get_queryset())
        val = str(self.kwargs.get('pk', '')).strip()
        if val.isdigit():
            obj = queryset.filter(id=int(val)).first()
        else:
            obj = queryset.filter(code__iexact=val).first()

        if not obj:
            raise Http404('Coupon not found.')
        self.check_object_permissions(self.request, obj)
        return obj

    def perform_update(self, serializer):
        coupon = serializer.save()
        try:
            from apps.admin_auth.mongo import get_admin_logs_collection
            get_admin_logs_collection().insert_one({
                'admin': self.request.admin_user.get('username', 'admin'),
                'action': 'COUPON_UPDATED',
                'coupon_id': coupon.id,
                'coupon_code': coupon.code,
                'timestamp': timezone.now(),
            })
        except Exception:
            pass

    def perform_destroy(self, instance):
        instance.delete()

    @transaction.atomic
    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        action_id = str(uuid.uuid4())
        from apps.undo.models import UndoAction
        product_ids = list(instance.applicable_products.values_list('id', flat=True))
        category_ids = list(instance.applicable_categories.values_list('id', flat=True))
        usages = list(instance.usages.values('id', 'order_id', 'used_at'))

        UndoAction.objects.create(
            action_id=action_id,
            action_type='COUPON_DELETE',
            admin_username=self.request.admin_user.get('username', 'admin'),
            admin_id=str(self.request.admin_user.get('_id', '')),
            affected_record_id=str(instance.id),
            affected_record_type='Coupon',
            previous_state={
                'code': instance.code,
                'discount_type': instance.discount_type,
                'discount_value': str(instance.discount_value),
                'min_order_amount': str(instance.min_order_amount),
                'max_discount_amount': str(instance.max_discount_amount) if instance.max_discount_amount else None,
                'start_date': instance.start_date.isoformat(),
                'expiry_date': instance.expiry_date.isoformat(),
                'usage_limit': instance.usage_limit,
                'per_customer_limit': instance.per_customer_limit,
                'usage_count': instance.usage_count,
                'is_active': instance.is_active,
                'product_ids': product_ids,
                'category_ids': category_ids,
                'usages': [
                    {
                        'id': usage['id'],
                        'order_id': usage['order_id'],
                        'used_at': usage['used_at'].isoformat(),
                    }
                    for usage in usages
                ],
            },
            restoration_data={'is_active': instance.is_active},
            description=f"Coupon '{instance.code}' deleted successfully.",
            expiry_at=timezone.now() + timezone.timedelta(seconds=30),
        )

        try:
            from apps.admin_auth.mongo import get_admin_logs_collection
            get_admin_logs_collection().insert_one({
                'admin': self.request.admin_user.get('username', 'admin'),
                'action': 'COUPON_DELETED',
                'coupon_id': instance.id,
                'coupon_code': instance.code,
                'timestamp': timezone.now(),
            })
        except Exception:
            pass

        instance.delete()
        return Response({
            'message': f"Coupon '{instance.code}' deleted.",
            'undo_action_id': action_id,
            'expires_in_seconds': 30,
        }, status=status.HTTP_200_OK)


@method_decorator(never_cache, name='dispatch')
class CouponToggleActiveView(APIView):
    """
    POST /api/admin-portal/coupons/<pk>/toggle-active/
    Toggles is_active between True and False.
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    @transaction.atomic
    def post(self, request, pk):
        val = str(pk).strip()
        if val.isdigit():
            coupon = Coupon.objects.select_for_update().filter(id=int(val)).first()
        else:
            coupon = Coupon.objects.select_for_update().filter(code__iexact=val).first()

        if not coupon:
            return Response({'error': 'Coupon not found.'}, status=status.HTTP_404_NOT_FOUND)

        from apps.undo.models import UndoAction
        previous_is_active = coupon.is_active
        coupon.is_active = not previous_is_active
        coupon.save(update_fields=['is_active', 'updated_at'])
        action_id = str(uuid.uuid4())
        UndoAction.objects.create(
            action_id=action_id,
            action_type='COUPON_TOGGLE',
            admin_username=request.admin_user.get('username', 'admin'),
            admin_id=str(request.admin_user.get('_id', '')),
            affected_record_id=str(coupon.id),
            affected_record_type='Coupon',
            previous_state={'is_active': previous_is_active},
            restoration_data={'expected_is_active': coupon.is_active},
            description=f"Coupon '{coupon.code}' {'activated' if coupon.is_active else 'deactivated'}.",
            expiry_at=timezone.now() + timezone.timedelta(seconds=30),
        )

        try:
            from apps.admin_auth.mongo import get_admin_logs_collection
            get_admin_logs_collection().insert_one({
                'admin': request.admin_user.get('username', 'admin'),
                'action': 'COUPON_STATUS_TOGGLED',
                'coupon_id': coupon.id,
                'coupon_code': coupon.code,
                'is_active': coupon.is_active,
                'timestamp': timezone.now(),
            })
        except Exception:
            pass

        response_data = CouponSerializer(coupon, context={'request': request}).data
        response_data.update({
            'message': f"Coupon '{coupon.code}' {'activated' if coupon.is_active else 'deactivated'}.",
            'undo_action_id': action_id,
            'expires_in_seconds': 30,
        })
        return Response(response_data, status=status.HTTP_200_OK)


@method_decorator(never_cache, name='dispatch')
class CouponUsageListView(APIView):
    """
    GET /api/admin-portal/coupons/<pk>/usages/
    Lists redemptions and usage metrics for a coupon.
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def get(self, request, pk):
        val = str(pk).strip()
        if val.isdigit():
            coupon = Coupon.objects.filter(id=int(val)).first()
        else:
            coupon = Coupon.objects.filter(code__iexact=val).first()

        if not coupon:
            return Response({'error': 'Coupon not found.'}, status=status.HTTP_404_NOT_FOUND)

        usages_qs = CouponUsage.objects.filter(coupon=coupon).select_related('order', 'order__user').order_by('-used_at')
        total_usages = usages_qs.count()

        # Aggregate total discount given and order revenue
        total_discount_given = Decimal('0.00')
        total_order_revenue = Decimal('0.00')

        for u in usages_qs:
            if u.order:
                total_discount_given += u.order.discount_amount
                total_order_revenue += u.order.total_amount

        paginator = CouponPagination()
        page = paginator.paginate_queryset(usages_qs, request)
        serializer = CouponUsageSerializer(page if page is not None else usages_qs, many=True)

        return Response({
            'coupon_id': coupon.id,
            'coupon_code': coupon.code,
            'total_usages': total_usages,
            'total_discount_given': f"{total_discount_given:.2f}",
            'total_order_revenue': f"{total_order_revenue:.2f}",
            'usages': serializer.data,
            'count': total_usages,
        })
