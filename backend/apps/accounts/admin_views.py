"""
Customer Management API Views (Admin)
-------------------------------------
Handles admin-level customer listing, detail inspection, ban management,
soft deletion, restoration, internal notes, and CSV export.
"""

import csv
import uuid
from io import StringIO

from django.db import transaction
from django.db.models import Q
from django.http import HttpResponse
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from rest_framework import generics, status
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import User, CustomerBanHistory
from .serializers import (
    AdminCustomerListSerializer,
    AdminCustomerDetailSerializer,
    CustomerBanHistorySerializer,
    CustomerBanSerializer,
)
from apps.admin_auth.permissions import IsMongoDBAdminAuthenticated
from apps.undo.models import UndoAction


# ============================================================================
# Customer Pagination
# ============================================================================

class CustomerPagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = 'page_size'
    max_page_size = 100


# ============================================================================
# Customer Listing & Search
# ============================================================================

@method_decorator(never_cache, name='dispatch')
class CustomerListCreateView(generics.ListCreateAPIView):
    """
    GET  /api/admin-portal/customers/ - List customers with status & metrics
    POST /api/admin-portal/customers/ - Create customer manually
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]
    serializer_class = AdminCustomerListSerializer
    pagination_class = CustomerPagination

    def get_queryset(self):
        queryset = User.objects.all().prefetch_related('orders', 'ban_history').order_by('-created_at')

        # Status filter
        status_filter = self.request.query_params.get('status', 'all').strip().lower()
        now = timezone.now()

        active_ban_user_ids = CustomerBanHistory.objects.filter(
            unbanned_at__isnull=True
        ).filter(
            Q(expires_at__isnull=True) | Q(expires_at__gt=now)
        ).values_list('user_id', flat=True)

        if status_filter == 'deleted':
            queryset = queryset.filter(is_deleted=True)
        elif status_filter == 'banned':
            queryset = queryset.filter(is_deleted=False, id__in=active_ban_user_ids)
        elif status_filter == 'active':
            queryset = queryset.filter(is_deleted=False, is_active=True).exclude(id__in=active_ban_user_ids)
        elif status_filter == 'inactive':
            queryset = queryset.filter(is_deleted=False, is_active=False).exclude(id__in=active_ban_user_ids)
        else:
            # Default / 'all' shows non-deleted accounts unless include_deleted=true
            include_deleted = self.request.query_params.get('include_deleted', 'false').lower() == 'true'
            if not include_deleted:
                queryset = queryset.filter(is_deleted=False)

        # Keyword search across name, email, phone
        search = self.request.query_params.get('search', '').strip()
        if search:
            queryset = queryset.filter(
                Q(full_name__icontains=search) |
                Q(email__icontains=search) |
                Q(phone__icontains=search)
            )

        return queryset.distinct()


# ============================================================================
# Customer Detail, Update & Soft Delete
# ============================================================================

@method_decorator(never_cache, name='dispatch')
class CustomerDetailView(generics.RetrieveUpdateDestroyAPIView):
    """
    GET    /api/admin-portal/customers/<pk>/ - Full customer profile with orders & ban history
    PATCH  /api/admin-portal/customers/<pk>/ - Update profile / internal notes / status
    DELETE /api/admin-portal/customers/<pk>/ - Soft delete customer (5s undoable)
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]
    serializer_class = AdminCustomerDetailSerializer

    def get_queryset(self):
        return User.objects.all().prefetch_related('orders', 'ban_history')

    def patch(self, request, *args, **kwargs):
        instance = self.get_object()

        allowed_fields = {'admin_notes', 'full_name', 'email', 'phone', 'is_active'}
        update_fields = []

        for field in allowed_fields:
            if field in request.data:
                val = request.data[field]
                setattr(instance, field, val)
                update_fields.append(field)

        if update_fields:
            update_fields.append('updated_at')
            instance.save(update_fields=update_fields)

            # Audit log
            try:
                from apps.admin_auth.mongo import get_admin_logs_collection
                get_admin_logs_collection().insert_one({
                    'admin': request.admin_user.get('username', 'admin'),
                    'action': 'CUSTOMER_UPDATED',
                    'customer_id': instance.id,
                    'customer_email': instance.email,
                    'updated_fields': [f for f in update_fields if f != 'updated_at'],
                    'timestamp': timezone.now(),
                })
            except Exception:
                pass

        serializer = AdminCustomerDetailSerializer(instance)
        return Response(serializer.data, status=status.HTTP_200_OK)

    @transaction.atomic
    def delete(self, request, *args, **kwargs):
        instance = self.get_object()
        if instance.is_deleted:
            return Response(
                {'message': 'Customer is already deleted.'},
                status=status.HTTP_400_BAD_REQUEST
            )

        prev_active = instance.is_active
        instance.is_deleted = True
        instance.deleted_at = timezone.now()
        instance.is_active = False
        instance.save(update_fields=['is_deleted', 'deleted_at', 'is_active', 'updated_at'])

        undo_action_id = str(uuid.uuid4())
        UndoAction.objects.create(
            action_id=undo_action_id,
            action_type='CUSTOMER_DELETE',
            admin_username=request.admin_user.get('username', 'admin'),
            admin_id=str(request.admin_user.get('_id', '')),
            affected_record_id=str(instance.id),
            affected_record_type='User',
            previous_state={'is_active': prev_active, 'is_deleted': False},
            restoration_data={
                'is_active': prev_active,
                'is_deleted': False,
                'deleted_at': instance.deleted_at.isoformat(),
            },
            expiry_at=timezone.now() + timezone.timedelta(seconds=5),
        )

        # Audit log
        try:
            from apps.admin_auth.mongo import get_admin_logs_collection
            get_admin_logs_collection().insert_one({
                'admin': request.admin_user.get('username', 'admin'),
                'action': 'CUSTOMER_DELETED',
                'customer_id': instance.id,
                'customer_email': instance.email,
                'timestamp': timezone.now(),
            })
        except Exception:
            pass

        response_data = {
            'message': f'Customer "{instance.full_name or instance.email}" soft-deleted successfully.',
            'customer_id': instance.id,
        }
        response_data['undo'] = {
            'action_id': undo_action_id,
            'expires_in_seconds': 5,
        }

        return Response(response_data, status=status.HTTP_200_OK)


# ============================================================================
# Customer Restoration
# ============================================================================

@method_decorator(never_cache, name='dispatch')
class CustomerRestoreView(APIView):
    """
    POST /api/admin-portal/customers/<pk>/restore/ - Un-delete a soft-deleted customer
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def post(self, request, pk):
        try:
            customer = User.objects.get(id=pk)
        except User.DoesNotExist:
            return Response({'error': 'Customer not found.'}, status=status.HTTP_404_NOT_FOUND)

        if not customer.is_deleted:
            return Response({'message': 'Customer is not deleted.'}, status=status.HTTP_400_BAD_REQUEST)

        customer.is_deleted = False
        customer.deleted_at = None
        customer.is_active = True
        customer.save(update_fields=['is_deleted', 'deleted_at', 'is_active', 'updated_at'])

        try:
            from apps.admin_auth.mongo import get_admin_logs_collection
            get_admin_logs_collection().insert_one({
                'admin': request.admin_user.get('username', 'admin'),
                'action': 'CUSTOMER_RESTORED',
                'customer_id': customer.id,
                'customer_email': customer.email,
                'timestamp': timezone.now(),
            })
        except Exception:
            pass

        return Response({
            'message': f'Customer "{customer.full_name or customer.email}" restored successfully.',
            'customer': AdminCustomerDetailSerializer(customer).data,
        }, status=status.HTTP_200_OK)


# ============================================================================
# Customer Ban Management
# ============================================================================

@method_decorator(never_cache, name='dispatch')
class CustomerBanCreateView(generics.GenericAPIView):
    """
    POST  /api/admin-portal/customers/ban/ - Ban a customer (temporary or permanent)
    PATCH /api/admin-portal/customers/ban/<pk>/ - Unban a customer via ban record id
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]
    serializer_class = CustomerBanSerializer

    @transaction.atomic
    def post(self, request):
        serializer = CustomerBanSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        user_id = serializer.validated_data.get('user_id')
        email = serializer.validated_data.get('email')
        reason = serializer.validated_data['reason']
        ban_type = serializer.validated_data['ban_type']
        duration_hours = serializer.validated_data.get('duration_hours', 24)
        custom_expires_at = serializer.validated_data.get('expires_at')

        try:
            if user_id:
                user = User.objects.get(id=user_id)
            elif email:
                user = User.objects.get(email__iexact=email)
            else:
                return Response({'error': 'Customer user_id or email required.'}, status=status.HTTP_400_BAD_REQUEST)
        except User.DoesNotExist:
            return Response({'error': 'Customer not found.'}, status=status.HTTP_404_NOT_FOUND)

        if user.is_deleted:
            return Response({'error': 'Cannot ban a deleted customer.'}, status=status.HTTP_400_BAD_REQUEST)

        now = timezone.now()
        if ban_type == 'PERMANENT':
            expires_at = None
        else:
            if custom_expires_at:
                expires_at = custom_expires_at
            else:
                expires_at = now + timezone.timedelta(hours=duration_hours)

        previous_active_bans = list(user.ban_history.filter(unbanned_at__isnull=True).values_list('id', flat=True))
        # Mark any previous unbanned bans as superseded
        user.ban_history.filter(unbanned_at__isnull=True).update(
            unbanned_at=now,
            unbanned_by=f"superseded by {request.admin_user.get('username', 'admin')}"
        )

        ban = CustomerBanHistory.objects.create(
            user=user,
            ban_type=ban_type,
            reason=reason,
            banned_by=request.admin_user.get('username', 'admin'),
            banned_at=now,
            expires_at=expires_at,
        )

        undo_action_id = str(uuid.uuid4())
        UndoAction.objects.create(
            action_id=undo_action_id,
            action_type='CUSTOMER_BAN',
            admin_username=request.admin_user.get('username', 'admin'),
            admin_id=str(request.admin_user.get('_id', '')),
            affected_record_id=str(ban.id),
            affected_record_type='CustomerBanHistory',
            previous_state={'unbanned_at': None, 'superseded_bans': previous_active_bans},
            restoration_data={'unbanned_at': None},
            expiry_at=timezone.now() + timezone.timedelta(seconds=5),
        )

        # Audit log
        try:
            from apps.admin_auth.mongo import get_admin_logs_collection
            get_admin_logs_collection().insert_one({
                'admin': request.admin_user.get('username', 'admin'),
                'action': 'CUSTOMER_BAN_CREATED',
                'customer_id': user.id,
                'customer_email': user.email,
                'ban_type': ban_type,
                'reason': reason,
                'expires_at': expires_at.isoformat() if expires_at else None,
                'timestamp': now,
            })
        except Exception:
            pass

        response_payload = {
            'message': f"Customer \"{user.full_name or user.email}\" banned successfully ({ban_type}).",
            'ban': CustomerBanHistorySerializer(ban).data,
        }
        response_payload['undo'] = {
            'action_id': undo_action_id,
            'expires_in_seconds': 5,
        }

        return Response(response_payload, status=status.HTTP_201_CREATED)

    def patch(self, request, pk):
        """Unban by ban record id."""
        try:
            ban = CustomerBanHistory.objects.get(id=pk, unbanned_at__isnull=True)
        except CustomerBanHistory.DoesNotExist:
            return Response(
                {'error': 'Active ban record not found or already unbanned.'},
                status=status.HTTP_404_NOT_FOUND
            )

        now = timezone.now()
        admin_username = request.admin_user.get('username', 'admin')
        ban.unbanned_at = now
        ban.unbanned_by = admin_username
        ban.save(update_fields=['unbanned_at', 'unbanned_by'])

        try:
            from apps.admin_auth.mongo import get_admin_logs_collection
            get_admin_logs_collection().insert_one({
                'admin': admin_username,
                'action': 'CUSTOMER_BAN_REVERSED',
                'customer_id': ban.user.id,
                'customer_email': ban.user.email,
                'ban_id': ban.id,
                'timestamp': now,
            })
        except Exception:
            pass

        return Response({
            'message': f'Customer "{ban.user.full_name or ban.user.email}" unbanned successfully.',
            'ban': CustomerBanHistorySerializer(ban).data,
        }, status=status.HTTP_200_OK)


@method_decorator(never_cache, name='dispatch')
class CustomerUnbanDirectView(APIView):
    """
    POST /api/admin-portal/customers/<pk>/unban/ - Directly unban a customer by user ID
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def post(self, request, pk):
        try:
            user = User.objects.get(id=pk)
        except User.DoesNotExist:
            return Response({'error': 'Customer not found.'}, status=status.HTTP_404_NOT_FOUND)

        active_bans = list(user.ban_history.filter(unbanned_at__isnull=True))
        if not active_bans:
            return Response({'message': 'Customer has no active bans.'}, status=status.HTTP_400_BAD_REQUEST)

        now = timezone.now()
        admin_username = request.admin_user.get('username', 'admin')
        for ban in active_bans:
            ban.unbanned_at = now
            ban.unbanned_by = admin_username
            ban.save(update_fields=['unbanned_at', 'unbanned_by'])

        try:
            from apps.admin_auth.mongo import get_admin_logs_collection
            get_admin_logs_collection().insert_one({
                'admin': admin_username,
                'action': 'CUSTOMER_BAN_REVERSED',
                'customer_id': user.id,
                'customer_email': user.email,
                'timestamp': now,
            })
        except Exception:
            pass

        return Response({
            'message': f'Customer "{user.full_name or user.email}" unbanned successfully.',
            'customer': AdminCustomerDetailSerializer(user).data,
        }, status=status.HTTP_200_OK)


# ============================================================================
# CSV Export for Customers
# ============================================================================

@method_decorator(never_cache, name='dispatch')
class CustomerExportCsvView(APIView):
    """
    GET /api/admin-portal/customers/export.csv
    Exports filtered customer list as CSV.
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def get(self, request):
        queryset = User.objects.all().prefetch_related('orders', 'ban_history').order_by('-created_at')

        status_filter = request.query_params.get('status', 'all').strip().lower()
        now = timezone.now()

        active_ban_user_ids = CustomerBanHistory.objects.filter(
            unbanned_at__isnull=True
        ).filter(
            Q(expires_at__isnull=True) | Q(expires_at__gt=now)
        ).values_list('user_id', flat=True)

        if status_filter == 'deleted':
            queryset = queryset.filter(is_deleted=True)
        elif status_filter == 'banned':
            queryset = queryset.filter(is_deleted=False, id__in=active_ban_user_ids)
        elif status_filter == 'active':
            queryset = queryset.filter(is_deleted=False, is_active=True).exclude(id__in=active_ban_user_ids)
        elif status_filter == 'inactive':
            queryset = queryset.filter(is_deleted=False, is_active=False).exclude(id__in=active_ban_user_ids)
        else:
            include_deleted = request.query_params.get('include_deleted', 'false').lower() == 'true'
            if not include_deleted:
                queryset = queryset.filter(is_deleted=False)

        search = request.query_params.get('search', '').strip()
        if search:
            queryset = queryset.filter(
                Q(full_name__icontains=search) |
                Q(email__icontains=search) |
                Q(phone__icontains=search)
            )

        output = StringIO()
        writer = csv.writer(output)
        writer.writerow([
            'Customer ID',
            'Full Name',
            'Email',
            'Phone',
            'Status',
            'Total Orders',
            'Total Spent (BDT)',
            'Registered Date',
            'Last Order Date',
            'Admin Notes',
        ])

        for u in queryset:
            orders = list(u.orders.all())
            total_orders = len(orders)
            total_spent = sum(float(o.total_amount) for o in orders if o.status != 'CANCELLED')
            last_order = sorted(orders, key=lambda o: o.created_at, reverse=True)[0] if orders else None
            last_order_str = last_order.created_at.strftime('%Y-%m-%d %H:%M') if last_order else 'N/A'

            writer.writerow([
                u.id,
                u.full_name or 'N/A',
                u.email,
                u.phone or 'N/A',
                u.account_status,
                total_orders,
                f"{total_spent:.2f}",
                u.created_at.strftime('%Y-%m-%d %H:%M') if u.created_at else 'N/A',
                last_order_str,
                (u.admin_notes or '').replace('\n', ' '),
            ])

        filename = f"customers_export_{timezone.now().strftime('%Y%m%d_%H%M%S')}.csv"
        response = HttpResponse(output.getvalue(), content_type='text/csv; charset=utf-8')
        response['Content-Disposition'] = f'attachment; filename="{filename}"'
        return response
