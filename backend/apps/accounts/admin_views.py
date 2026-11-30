"""
Customer Management API Views (Admin)
-------------------------------------
Handles admin-level customer listing, detail inspection, ban management,
soft deletion, restoration, internal notes, and CSV export.
"""

import csv
import uuid
from io import StringIO

from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.validators import validate_email
from django.db import IntegrityError, transaction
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
        queryset = User.objects.all().prefetch_related('orders', 'ban_history').select_related('guardian').order_by('-created_at')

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

    @transaction.atomic
    def create(self, request, *args, **kwargs):
        from django.utils.dateparse import parse_date
        from utils.security_validation import sanitize_text

        full_name = sanitize_text(request.data.get('full_name'), max_length=150)
        email = str(request.data.get('email') or '').strip().lower() or None
        phone = str(request.data.get('phone') or '').strip().replace(' ', '').replace('-', '') or None
        password = request.data.get('password') or 'Customer@1234'
        is_active = request.data.get('is_active', True)
        if not isinstance(is_active, bool):
            return Response({'is_active': ['is_active must be a boolean.']}, status=status.HTTP_400_BAD_REQUEST)
        admin_notes = sanitize_text(request.data.get('admin_notes'), max_length=2000)
        gender = sanitize_text(request.data.get('gender'), max_length=20)
        raw_dob = request.data.get('date_of_birth') or None
        date_of_birth = None
        if raw_dob:
            date_of_birth = parse_date(str(raw_dob).strip())
            if date_of_birth is None:
                return Response({'date_of_birth': ['Enter a valid date (YYYY-MM-DD).']}, status=status.HTTP_400_BAD_REQUEST)
        whatsapp_number = str(request.data.get('whatsapp_number') or '').strip().replace(' ', '').replace('-', '')

        if not full_name:
            return Response({'full_name': ['Full name is required.']}, status=status.HTTP_400_BAD_REQUEST)
        if not email and not phone:
            return Response({'error': 'Customer must have at least an email address or a phone number.'}, status=status.HTTP_400_BAD_REQUEST)

        if email:
            try:
                validate_email(email)
            except DjangoValidationError:
                return Response({'email': ['Enter a valid email address.']}, status=status.HTTP_400_BAD_REQUEST)
            if User.objects.filter(email__iexact=email).exists():
                return Response({'email': ['A customer with this email already exists.']}, status=status.HTTP_400_BAD_REQUEST)

        if phone:
            if User.objects.filter(phone=phone).exists():
                return Response({'phone': ['A customer with this phone number already exists.']}, status=status.HTTP_400_BAD_REQUEST)

        customer = User.objects.create(
            full_name=full_name,
            email=email,
            phone=phone,
            is_active=is_active,
            admin_notes=admin_notes,
            gender=gender,
            date_of_birth=date_of_birth,
            whatsapp_number=whatsapp_number,
        )
        customer.set_password(str(password))
        customer.save()

        # Audit log
        try:
            from apps.admin_auth.mongo import get_admin_logs_collection
            get_admin_logs_collection().insert_one({
                'admin': request.admin_user.get('username', 'admin'),
                'admin_id': str(request.admin_user.get('_id', '')),
                'action': 'CUSTOMER_CREATED',
                'customer_id': customer.id,
                'customer_email': customer.email,
                'timestamp': timezone.now(),
            })
        except Exception:
            pass

        serializer = AdminCustomerDetailSerializer(customer, context={'request': request})
        return Response(serializer.data, status=status.HTTP_201_CREATED)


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
        return User.objects.all().prefetch_related('orders', 'ban_history').select_related('guardian')

    def patch(self, request, *args, **kwargs):
        instance = self.get_object()

        allowed_fields = {'admin_notes', 'full_name', 'email', 'phone', 'is_active'}
        update_fields = []
        errors = {}

        if 'full_name' in request.data:
            full_name = str(request.data['full_name'] or '').strip()
            if not full_name:
                errors['full_name'] = ['Full name cannot be empty.']
            else:
                instance.full_name = full_name
                update_fields.append('full_name')

        if 'email' in request.data:
            raw_email = request.data['email']
            email = str(raw_email).strip().lower() if raw_email is not None else ''
            if email == '':
                instance.email = None
                update_fields.append('email')
            else:
                try:
                    validate_email(email)
                except DjangoValidationError:
                    errors['email'] = ['Enter a valid email address.']
                else:
                    if User.objects.filter(email__iexact=email).exclude(pk=instance.pk).exists():
                        errors['email'] = ['A customer with this email already exists.']
                    else:
                        instance.email = email
                        update_fields.append('email')

        if 'phone' in request.data:
            raw_phone = request.data['phone']
            phone = str(raw_phone).strip() if raw_phone is not None else ''
            if phone == '':
                instance.phone = None
                update_fields.append('phone')
            else:
                if User.objects.filter(phone=phone).exclude(pk=instance.pk).exists():
                    errors['phone'] = ['A customer with this phone number already exists.']
                else:
                    instance.phone = phone
                    update_fields.append('phone')

        if 'is_active' in request.data:
            raw_active = request.data['is_active']
            if not isinstance(raw_active, bool):
                errors['is_active'] = ['is_active must be a boolean.']
            elif instance.is_deleted and raw_active:
                errors['is_active'] = ['Restore the customer before activating their account.']
            else:
                instance.is_active = raw_active
                update_fields.append('is_active')

        if 'admin_notes' in request.data:
            instance.admin_notes = str(request.data['admin_notes'] or '')
            update_fields.append('admin_notes')

        if not errors and not instance.email and not instance.phone:
            errors['email'] = ['Customer must have at least an email address or a phone number.']

        if errors:
            return Response(errors, status=status.HTTP_400_BAD_REQUEST)

        if update_fields:
            update_fields.append('updated_at')
            try:
                instance.save(update_fields=update_fields)
            except IntegrityError:
                return Response(
                    {'error': 'Email or phone number is already in use by another customer.'},
                    status=status.HTTP_400_BAD_REQUEST,
                )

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
        cid = instance.id
        customer_label = instance.full_name or instance.email or f'Customer #{cid}'
        prev_active = instance.is_active

        undo_action_id = str(uuid.uuid4())
        UndoAction.objects.create(
            action_id=undo_action_id,
            action_type='CUSTOMER_DELETE',
            admin_username=request.admin_user.get('username', 'admin'),
            admin_id=str(request.admin_user.get('_id', '')),
            affected_record_id=str(cid),
            affected_record_type='User',
            previous_state={'is_active': prev_active, 'is_deleted': False},
            restoration_data={
                'id': cid,
                'email': instance.email,
                'phone': instance.phone,
                'full_name': instance.full_name,
                'is_active': prev_active,
                'date_of_birth': instance.date_of_birth.isoformat() if instance.date_of_birth else None,
                'gender': instance.gender,
                'whatsapp_number': instance.whatsapp_number,
                'admin_notes': instance.admin_notes,
                'password': instance.password,
            },
            expiry_at=timezone.now() + timezone.timedelta(seconds=5),
        )

        # Audit log
        try:
            from apps.admin_auth.mongo import get_admin_logs_collection
            get_admin_logs_collection().insert_one({
                'admin': request.admin_user.get('username', 'admin'),
                'admin_id': str(request.admin_user.get('_id', '')),
                'action': 'CUSTOMER_DELETED',
                'customer_id': cid,
                'customer_email': instance.email,
                'timestamp': timezone.now(),
            })
        except Exception:
            pass

        # If explicit ?soft=true query param is provided, perform soft-delete
        if request.query_params.get('soft', '').lower() == 'true':
            instance.is_deleted = True
            instance.deleted_at = timezone.now()
            instance.is_active = False
            instance.save(update_fields=['is_deleted', 'deleted_at', 'is_active', 'updated_at'])
            msg = f'Customer "{customer_label}" soft-deleted successfully.'
        else:
            # Perform actual database deletion so the row is removed from PostgreSQL accounts_user
            instance.delete()
            msg = f'Customer "{customer_label}" deleted successfully from database.'

        response_data = {
            'message': msg,
            'customer_id': cid,
            'undo': {
                'action_id': undo_action_id,
                'expires_in_seconds': 5,
            },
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

        ids_param = request.query_params.get('ids', '').strip()
        if ids_param:
            try:
                selected_ids = [int(x.strip()) for x in ids_param.split(',') if x.strip()]
            except ValueError:
                return Response({'error': 'Invalid customer IDs filter.'}, status=status.HTTP_400_BAD_REQUEST)
            if selected_ids:
                queryset = queryset.filter(id__in=selected_ids)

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

        from utils.security_validation import sanitize_csv_cell
        for u in queryset:
            orders = list(u.orders.all())
            total_orders = len(orders)
            total_spent = sum(float(o.total_amount) for o in orders if o.status != 'CANCELLED')
            last_order = sorted(orders, key=lambda o: o.created_at, reverse=True)[0] if orders else None
            last_order_str = last_order.created_at.strftime('%Y-%m-%d %H:%M') if last_order else 'N/A'

            writer.writerow([
                u.id,
                sanitize_csv_cell(u.full_name or 'N/A'),
                sanitize_csv_cell(u.email),
                sanitize_csv_cell(u.phone or 'N/A'),
                sanitize_csv_cell(u.account_status),
                total_orders,
                f"{total_spent:.2f}",
                u.created_at.strftime('%Y-%m-%d %H:%M') if u.created_at else 'N/A',
                last_order_str,
                sanitize_csv_cell((u.admin_notes or '').replace('\n', ' ')),
            ])

        filename = f"customers_export_{timezone.now().strftime('%Y%m%d_%H%M%S')}.csv"
        response = HttpResponse(output.getvalue(), content_type='text/csv; charset=utf-8')
        response['Content-Disposition'] = f'attachment; filename="{filename}"'
        return response


@method_decorator(never_cache, name='dispatch')
class CustomerBulkActionView(APIView):
    """
    POST /api/admin-portal/customers/bulk-action/
    Supports partial-success bulk delete, ban, and unban on selected customers.
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def post(self, request):
        action = str(request.data.get('action') or '').strip().lower()
        raw_ids = request.data.get('ids')

        if action not in {'delete', 'ban', 'unban'}:
            return Response(
                {'error': 'Unsupported bulk action. Choose delete, ban, or unban.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if not isinstance(raw_ids, list) or not raw_ids:
            return Response(
                {'error': 'Provide a non-empty list of customer IDs.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        ids = []
        seen = set()
        for raw_id in raw_ids:
            try:
                cid = int(raw_id)
            except (TypeError, ValueError):
                return Response({'error': 'Invalid customer ID in payload.'}, status=status.HTTP_400_BAD_REQUEST)
            if cid in seen:
                return Response({'error': f'Duplicate customer ID #{cid} in bulk request.'}, status=status.HTTP_400_BAD_REQUEST)
            seen.add(cid)
            ids.append(cid)

        ban_type = None
        reason = ''
        expires_at = None
        if action == 'ban':
            ban_type = str(request.data.get('ban_type') or '').strip().upper()
            reason = str(request.data.get('reason') or '').strip()
            if ban_type not in {'TEMPORARY', 'PERMANENT'}:
                return Response({'error': 'ban_type must be TEMPORARY or PERMANENT.'}, status=status.HTTP_400_BAD_REQUEST)
            if not reason:
                return Response({'error': 'A ban reason is required.'}, status=status.HTTP_400_BAD_REQUEST)

            ban_serializer = CustomerBanSerializer(data={
                'user_id': ids[0],
                'ban_type': ban_type,
                'reason': reason,
                'duration_hours': request.data.get('duration_hours'),
                'expires_at': request.data.get('expires_at'),
            })
            if not ban_serializer.is_valid():
                return Response(ban_serializer.errors, status=status.HTTP_400_BAD_REQUEST)

            now = timezone.now()
            if ban_type == 'TEMPORARY':
                expires_at = ban_serializer.validated_data.get('expires_at')
                if not expires_at:
                    duration_hours = ban_serializer.validated_data.get('duration_hours') or 24
                    expires_at = now + timezone.timedelta(hours=duration_hours)

        admin_username = request.admin_user.get('username', 'admin')
        admin_id = str(request.admin_user.get('_id', ''))
        results = []
        succeeded_count = 0
        failed_count = 0

        for cid in ids:
            try:
                with transaction.atomic():
                    customer = User.objects.select_for_update().get(pk=cid)
                    label = customer.full_name or customer.email or f'Customer #{cid}'

                    if action == 'delete':
                        try:
                            from apps.admin_auth.mongo import get_admin_logs_collection
                            get_admin_logs_collection().insert_one({
                                'admin': admin_username,
                                'admin_id': admin_id,
                                'action': 'CUSTOMER_DELETED',
                                'customer_id': customer.id,
                                'customer_email': customer.email,
                                'bulk': True,
                                'timestamp': timezone.now(),
                            })
                        except Exception:
                            pass

                        if request.data.get('soft') is True:
                            customer.is_deleted = True
                            customer.deleted_at = timezone.now()
                            customer.is_active = False
                            customer.save(update_fields=['is_deleted', 'deleted_at', 'is_active', 'updated_at'])
                            succeeded_count += 1
                            results.append({'id': cid, 'label': label, 'status': 'success', 'message': 'Soft-deleted successfully.'})
                        else:
                            customer.delete()
                            succeeded_count += 1
                            results.append({'id': cid, 'label': label, 'status': 'success', 'message': 'Deleted successfully from database.'})

                    elif action == 'ban':
                        if customer.is_deleted:
                            failed_count += 1
                            results.append({'id': cid, 'label': label, 'status': 'failed', 'message': 'Cannot ban a deleted customer.'})
                            continue
                        existing_active = customer.get_active_ban()
                        if existing_active and existing_active.ban_type == 'PERMANENT' and ban_type == 'PERMANENT':
                            failed_count += 1
                            results.append({'id': cid, 'label': label, 'status': 'failed', 'message': 'Customer is already permanently banned.'})
                            continue
                        now = timezone.now()
                        customer.ban_history.filter(unbanned_at__isnull=True).update(
                            unbanned_at=now,
                            unbanned_by=f'superseded by {admin_username}',
                        )
                        CustomerBanHistory.objects.create(
                            user=customer,
                            ban_type=ban_type,
                            reason=reason,
                            banned_by=admin_username,
                            banned_at=now,
                            expires_at=expires_at if ban_type == 'TEMPORARY' else None,
                        )
                        try:
                            from apps.admin_auth.mongo import get_admin_logs_collection
                            get_admin_logs_collection().insert_one({
                                'admin': admin_username,
                                'admin_id': admin_id,
                                'action': 'CUSTOMER_BANNED',
                                'ban_type': ban_type,
                                'customer_id': customer.id,
                                'reason': reason,
                                'bulk': True,
                                'timestamp': now,
                            })
                        except Exception:
                            pass
                        succeeded_count += 1
                        results.append({'id': cid, 'label': label, 'status': 'success', 'message': f'{ban_type.title()} ban applied.'})

                    elif action == 'unban':
                        now = timezone.now()
                        active_bans = list(
                            customer.ban_history.select_for_update().filter(
                                unbanned_at__isnull=True
                            ).filter(Q(expires_at__isnull=True) | Q(expires_at__gt=now))
                        )
                        if not active_bans:
                            failed_count += 1
                            results.append({'id': cid, 'label': label, 'status': 'failed', 'message': 'Customer has no active ban.'})
                            continue
                        for ban in active_bans:
                            ban.unbanned_at = now
                            ban.unbanned_by = admin_username
                            ban.save(update_fields=['unbanned_at', 'unbanned_by'])
                        try:
                            from apps.admin_auth.mongo import get_admin_logs_collection
                            get_admin_logs_collection().insert_one({
                                'admin': admin_username,
                                'admin_id': admin_id,
                                'action': 'CUSTOMER_UNBANNED',
                                'customer_id': customer.id,
                                'bulk': True,
                                'timestamp': now,
                            })
                        except Exception:
                            pass
                        succeeded_count += 1
                        results.append({'id': cid, 'label': label, 'status': 'success', 'message': 'Customer unbanned.'})
            except User.DoesNotExist:
                failed_count += 1
                results.append({'id': cid, 'label': f'Customer #{cid}', 'status': 'failed', 'message': 'Customer not found.'})

        return Response(
            {
                'total': len(ids),
                'succeeded_count': succeeded_count,
                'failed_count': failed_count,
                'results': results,
            },
            status=status.HTTP_200_OK,
        )

