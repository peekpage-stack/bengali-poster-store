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
from django.http import HttpResponse, StreamingHttpResponse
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
from apps.undo.models import UNDO_WINDOW_SECONDS, UndoAction


# ============================================================================
# Shared Customer Filtering & Ordering Helper
# ============================================================================

ALLOWED_CUSTOMER_ORDERING = {
    'created_at': 'created_at',
    '-created_at': '-created_at',
    'full_name': 'full_name',
    '-full_name': '-full_name',
    'id': 'id',
    '-id': '-id',
}


def _apply_customer_filters(queryset, query_params):
    """
    Applies consistent admin customer filters, search (including Customer ID),
    demographic filters, guardian presence filter, and sorting across both the
    Admin Panel list endpoint and the CSV export endpoint.
    """
    status_filter = query_params.get('status', 'all').strip().lower()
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
        include_deleted = query_params.get('include_deleted', 'false').lower() == 'true'
        if not include_deleted:
            queryset = queryset.filter(is_deleted=False)

    # Keyword search across name, email, phone, WhatsApp, and numeric Customer ID
    search = query_params.get('search', '').strip()
    if search:
        search_q = (
            Q(full_name__icontains=search) |
            Q(email__icontains=search) |
            Q(phone__icontains=search) |
            Q(whatsapp_number__icontains=search)
        )
        cleaned_id = search.lstrip('#').strip()
        if cleaned_id.isdigit():
            search_q |= Q(id=int(cleaned_id))
        queryset = queryset.filter(search_q)

    # Gender filter
    gender_filter = query_params.get('gender', '').strip().upper()
    if gender_filter in {'MALE', 'FEMALE', 'NON_BINARY', 'PREFER_NOT_TO_SAY'}:
        queryset = queryset.filter(gender=gender_filter)

    # Age group filter (server-side DOB boundary calculation)
    age_group = query_params.get('age_group', '').strip().lower()
    if age_group in {'under_18', 'adult'}:
        today = timezone.now().date()
        try:
            cutoff = today.replace(year=today.year - 18)
        except ValueError:
            # Leap day fallback (Feb 29 -> Feb 28)
            cutoff = today.replace(year=today.year - 18, day=28)
        if age_group == 'under_18':
            queryset = queryset.filter(date_of_birth__isnull=False, date_of_birth__gt=cutoff)
        else:
            queryset = queryset.filter(date_of_birth__isnull=False, date_of_birth__lte=cutoff)

    # Guardian details presence filter
    has_guardian = query_params.get('has_guardian', '').strip().lower()
    if has_guardian in {'true', 'yes', '1', 'with'}:
        queryset = queryset.filter(guardian__isnull=False)
    elif has_guardian in {'false', 'no', '0', 'without'}:
        queryset = queryset.filter(guardian__isnull=True)

    # Consent filter
    consent_filter = query_params.get('consent', '').strip().lower()
    if consent_filter == 'email':
        queryset = queryset.filter(consent_email_transactional=True)
    elif consent_filter == 'whatsapp':
        queryset = queryset.filter(consent_whatsapp_transactional=True)
    elif consent_filter == 'marketing':
        queryset = queryset.filter(consent_marketing=True)

    # Sorting
    raw_ordering = query_params.get('ordering', '-created_at').strip()
    order_field = ALLOWED_CUSTOMER_ORDERING.get(raw_ordering, '-created_at')
    return queryset.distinct().order_by(order_field)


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
        queryset = User.objects.all().prefetch_related('orders', 'ban_history').select_related('guardian')
        return _apply_customer_filters(queryset, self.request.query_params)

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

        serializer = AdminCustomerDetailSerializer(instance, context={'request': request})
        return Response(serializer.data, status=status.HTTP_200_OK)

    @transaction.atomic
    def delete(self, request, *args, **kwargs):
        from apps.recycle_bin.services import record_recycle_entry

        instance = self.get_object()
        if instance.is_deleted:
            return Response(
                {'error': 'This customer account is already in the Recycle Bin.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        cid = instance.id
        customer_label = instance.full_name or instance.email or f'Customer #{cid}'
        prev_active = instance.is_active
        now = timezone.now()
        admin_username = request.admin_user.get('username', 'admin')

        instance.is_deleted = True
        instance.deleted_at = now
        instance.is_active = False
        instance.save(update_fields=['is_deleted', 'deleted_at', 'is_active', 'updated_at'])

        entry = record_recycle_entry(
            item_type='CUSTOMER',
            original_id=cid,
            item_name=customer_label,
            original_section='Customers',
            deleted_by=admin_username,
            metadata={
                'email': instance.email or '',
                'phone': instance.phone or '',
                'was_active': prev_active,
            },
        )

        # Audit log
        try:
            from apps.admin_auth.mongo import get_admin_logs_collection
            get_admin_logs_collection().insert_one({
                'admin': admin_username,
                'admin_id': str(request.admin_user.get('_id', '')),
                'action': 'CUSTOMER_MOVED_TO_RECYCLE_BIN',
                'customer_id': cid,
                'record_type': 'User',
                'record_id': str(cid),
                'timestamp': now,
            })
        except Exception:
            pass

        msg = f'Customer "{customer_label}" moved to the Recycle Bin.'
        return Response({
            'message': msg,
            'customer_id': cid,
            'recycle_bin_entry_id': entry.id,
        }, status=status.HTTP_200_OK)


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
            'customer': AdminCustomerDetailSerializer(customer, context={'request': request}).data,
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
            description=f'Customer "{user.full_name or user.email}" banned ({ban_type}).',
            previous_state={'unbanned_at': None, 'superseded_bans': previous_active_bans},
            restoration_data={'unbanned_at': None},
            expiry_at=timezone.now() + timezone.timedelta(seconds=UNDO_WINDOW_SECONDS),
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
            'expires_in_seconds': UNDO_WINDOW_SECONDS,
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
            'customer': AdminCustomerDetailSerializer(user, context={'request': request}).data,
        }, status=status.HTTP_200_OK)


# ============================================================================
# CSV Export for Customers (Streaming, UTF-8 BOM, Formula-Injection Safe)
# ============================================================================

class _EchoWriter:
    """Pseudo-buffer that returns the written value for StreamingHttpResponse."""
    def write(self, value):
        return value


@method_decorator(never_cache, name='dispatch')
class CustomerExportCsvView(APIView):
    """
    GET /api/admin-portal/customers/export.csv
    Streams filtered customer records as UTF-8 BOM CSV with full customer info,
    every unique order shipping/billing address (one row per customer-address pair
    so no addresses are dropped), and guardian details (RBAC-checked, no OTP fields).
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def get(self, request):
        from .serializers import (
            _can_admin_view_guardian,
            _extract_unique_shipping_addresses,
            _get_guardian_object,
        )
        from utils.security_validation import sanitize_csv_cell

        queryset = User.objects.all().select_related('guardian').prefetch_related('orders', 'ban_history')
        queryset = _apply_customer_filters(queryset, request.query_params)

        ids_param = request.query_params.get('ids', '').strip()
        if ids_param:
            try:
                selected_ids = [int(x.strip()) for x in ids_param.split(',') if x.strip()]
            except ValueError:
                return Response({'error': 'Invalid customer IDs filter.'}, status=status.HTTP_400_BAD_REQUEST)
            if selected_ids:
                queryset = queryset.filter(id__in=selected_ids)

        include_guardian = _can_admin_view_guardian(request)

        # Audit log for sensitive export (never log customer or guardian PII)
        try:
            from apps.admin_auth.mongo import get_admin_logs_collection
            get_admin_logs_collection().insert_one({
                'admin': getattr(request, 'admin_user', {}).get('username', 'admin'),
                'admin_id': str(getattr(request, 'admin_user', {}).get('_id', '')),
                'action': 'CUSTOMERS_EXPORTED_CSV',
                'filters': {
                    'status': request.query_params.get('status', 'all'),
                    'gender': request.query_params.get('gender', ''),
                    'age_group': request.query_params.get('age_group', ''),
                    'has_guardian': request.query_params.get('has_guardian', ''),
                    'consent': request.query_params.get('consent', ''),
                    'has_search': bool(request.query_params.get('search', '').strip()),
                    'selected_ids_count': len(ids_param.split(',')) if ids_param else 0,
                },
                'timestamp': timezone.now(),
            })
        except Exception:
            pass

        headers = [
            # Basic customer info
            'Customer ID',
            'Full Name',
            'Email',
            'Phone Number',
            'WhatsApp Country Code',
            'WhatsApp Number',
            'Date of Birth',
            'Age',
            'Age Category',
            'Gender',
            'Account Status',
            'Is Active',
            'Is Deleted',
            'Deleted At',
            'Registration Date',
            'Updated Date',
            # Order summary
            'Total Orders',
            'Total Spent (INR)',
            'Last Order Date',
            # Address info (actual fields from orders_order; 1 row per unique address)
            'Address Index',
            'Total Unique Addresses',
            'Address Source Order ID',
            'Recipient Name',
            'Delivery Phone',
            'Shipping Address',
            'Billing Address',
            'City',
            'PIN Code',
            'Address Last Used At',
            # Guardian / Parent info (no removed OTP fields)
            'Guardian Status',
            'Guardian Name',
            'Guardian Email',
            'Guardian Phone',
            'Guardian Relationship',
            'Consent Version',
            'Consent IP Address',
            'Consent User Agent',
            'Consent Created Date',
            'Consent Updated Date',
            'Consent Withdrawal Date',
            'Withdrawal Reason',
            'Guardian Order Placed Notification',
            'Guardian Order Status Notification',
            'Guardian Payment Notification',
            # Communication preferences & admin notes
            'Transactional Email Consent',
            'Transactional WhatsApp Consent',
            'Marketing Consent',
            'Admin Notes',
        ]

        def _fmt_dt(val):
            return val.strftime('%Y-%m-%d %H:%M') if val else ''

        def _fmt_bool(val):
            if val is None:
                return ''
            return 'Yes' if val else 'No'

        def _format_customer_rows(u, writer):
            orders = list(u.orders.all()) if hasattr(u.orders, 'all') else []
            total_orders = len(orders)
            total_spent = sum(float(o.total_amount) for o in orders if o.status != 'CANCELLED')
            last_order = max(orders, key=lambda o: o.created_at) if orders else None
            last_order_str = _fmt_dt(last_order.created_at) if last_order else ''

            addresses = _extract_unique_shipping_addresses(u) if orders else []
            total_addrs = len(addresses)

            guardian = _get_guardian_object(u)
            if not guardian:
                guardian_status = 'MISSING' if getattr(u, 'is_under_18', False) else 'NOT_APPLICABLE'
            elif guardian.withdrawn_at is not None:
                guardian_status = 'WITHDRAWN'
            else:
                guardian_status = 'PROVIDED'

            if guardian and include_guardian:
                guardian_cols = [
                    guardian_status,
                    sanitize_csv_cell(guardian.guardian_name),
                    sanitize_csv_cell(guardian.guardian_email),
                    sanitize_csv_cell(guardian.guardian_phone),
                    sanitize_csv_cell(guardian.get_relationship_display() if hasattr(guardian, 'get_relationship_display') else guardian.relationship),
                    sanitize_csv_cell(guardian.consent_version),
                    sanitize_csv_cell(guardian.consent_ip_address or ''),
                    sanitize_csv_cell((guardian.consent_user_agent or '').replace('\r', ' ').replace('\n', ' ')),
                    _fmt_dt(guardian.created_at),
                    _fmt_dt(guardian.updated_at),
                    _fmt_dt(guardian.withdrawn_at),
                    sanitize_csv_cell((guardian.withdrawal_reason or '').replace('\r', ' ').replace('\n', ' ')),
                    _fmt_bool(guardian.notify_order_placed),
                    _fmt_bool(guardian.notify_order_status),
                    _fmt_bool(guardian.notify_payment),
                ]
            else:
                guardian_cols = [guardian_status] + [''] * 14

            gender_display = ''
            if getattr(u, 'gender', ''):
                gender_display = u.get_gender_display() if hasattr(u, 'get_gender_display') else u.gender

            dob_val = getattr(u, 'date_of_birth', None)
            age_val = getattr(u, 'age', None)
            age_out = age_val if isinstance(age_val, int) else ''
            age_cat = getattr(u, 'age_category', '') if isinstance(getattr(u, 'age_category', ''), str) else ''

            base_prefix = [
                u.id,
                sanitize_csv_cell(u.full_name or ''),
                sanitize_csv_cell(u.email or ''),
                sanitize_csv_cell(u.phone or ''),
                sanitize_csv_cell(getattr(u, 'whatsapp_country_code', '') or ''),
                sanitize_csv_cell(getattr(u, 'whatsapp_number', '') or ''),
                dob_val.isoformat() if dob_val else '',
                age_out,
                sanitize_csv_cell(age_cat),
                sanitize_csv_cell(gender_display),
                sanitize_csv_cell(u.account_status),
                _fmt_bool(getattr(u, 'is_active', True)),
                _fmt_bool(getattr(u, 'is_deleted', False)),
                _fmt_dt(getattr(u, 'deleted_at', None)),
                _fmt_dt(getattr(u, 'created_at', None)),
                _fmt_dt(getattr(u, 'updated_at', None)),
                total_orders,
                f"{total_spent:.2f}",
                last_order_str,
            ]

            tail_cols = guardian_cols + [
                _fmt_bool(getattr(u, 'consent_email_transactional', None)),
                _fmt_bool(getattr(u, 'consent_whatsapp_transactional', None)),
                _fmt_bool(getattr(u, 'consent_marketing', None)),
                sanitize_csv_cell((getattr(u, 'admin_notes', '') or '').replace('\r', ' ').replace('\n', ' ')),
            ]

            if addresses:
                for idx, addr in enumerate(addresses, start=1):
                    addr_cols = [
                        idx,
                        total_addrs,
                        addr['order_id'],
                        sanitize_csv_cell(addr['recipient_name']),
                        sanitize_csv_cell(addr['phone']),
                        sanitize_csv_cell(addr['address'].replace('\r', ' ').replace('\n', ' ')),
                        sanitize_csv_cell(addr['billing_address'].replace('\r', ' ').replace('\n', ' ')),
                        sanitize_csv_cell(addr['city']),
                        sanitize_csv_cell(addr['pincode']),
                        _fmt_dt(addr['last_used_at']),
                    ]
                    yield writer.writerow(base_prefix + addr_cols + tail_cols)
            else:
                addr_cols = ['', 0, '', '', '', '', '', '', '', '']
                yield writer.writerow(base_prefix + addr_cols + tail_cols)

        def _row_generator():
            pseudo_buffer = _EchoWriter()
            writer = csv.writer(pseudo_buffer)
            # UTF-8 BOM for Microsoft Excel compatibility
            yield '\ufeff'
            yield writer.writerow(headers)

            # Stream in prefetched batches to preserve select_related/prefetch_related (no N+1)
            # while bounding memory on large customer datasets.
            if hasattr(queryset, 'values_list'):
                ordered_ids = list(queryset.values_list('id', flat=True))
                batch_size = 200
                for start in range(0, len(ordered_ids), batch_size):
                    batch_ids = ordered_ids[start:start + batch_size]
                    batch_qs = (
                        User.objects.filter(id__in=batch_ids)
                        .select_related('guardian')
                        .prefetch_related('orders', 'ban_history')
                    )
                    by_id = {obj.id: obj for obj in batch_qs}
                    for cid in batch_ids:
                        u = by_id.get(cid)
                        if u is not None:
                            yield from _format_customer_rows(u, writer)
            else:
                for u in queryset:
                    yield from _format_customer_rows(u, writer)

        filename = f"peekpage_customers_{timezone.now().strftime('%Y-%m-%d')}.csv"
        response = StreamingHttpResponse(_row_generator(), content_type='text/csv; charset=utf-8')
        response['Content-Disposition'] = f'attachment; filename="{filename}"'
        response['X-Content-Type-Options'] = 'nosniff'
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
        bulk_deleted_snapshots = []

        for cid in ids:
            try:
                with transaction.atomic():
                    customer = User.objects.select_for_update().get(pk=cid)
                    label = customer.full_name or customer.email or f'Customer #{cid}'

                    if action == 'delete':
                        if customer.is_deleted:
                            failed_count += 1
                            results.append({'id': cid, 'label': label, 'status': 'failed', 'message': 'Customer is already in the Recycle Bin.'})
                            continue
                        from apps.recycle_bin.services import record_recycle_entry
                        prev_active = customer.is_active
                        bulk_deleted_snapshots.append({'id': customer.id, 'is_active': prev_active})
                        customer.is_deleted = True
                        customer.deleted_at = timezone.now()
                        customer.is_active = False
                        customer.save(update_fields=['is_deleted', 'deleted_at', 'is_active', 'updated_at'])
                        record_recycle_entry(
                            item_type='CUSTOMER',
                            original_id=customer.id,
                            item_name=label,
                            original_section='Customers',
                            deleted_by=admin_username,
                            metadata={
                                'email': customer.email or '',
                                'phone': customer.phone or '',
                                'was_active': prev_active,
                            },
                        )
                        try:
                            from apps.admin_auth.mongo import get_admin_logs_collection
                            get_admin_logs_collection().insert_one({
                                'admin': admin_username,
                                'admin_id': admin_id,
                                'action': 'CUSTOMER_MOVED_TO_RECYCLE_BIN',
                                'customer_id': customer.id,
                                'record_type': 'User',
                                'record_id': str(customer.id),
                                'bulk': True,
                                'timestamp': timezone.now(),
                            })
                        except Exception:
                            pass
                        succeeded_count += 1
                        results.append({'id': cid, 'label': label, 'status': 'success', 'message': 'Moved to Recycle Bin.'})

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

        response_body = {
            'total': len(ids),
            'succeeded_count': succeeded_count,
            'failed_count': failed_count,
            'results': results,
        }
        if action == 'delete' and bulk_deleted_snapshots:
            response_body['message'] = f'{len(bulk_deleted_snapshots)} customer(s) moved to the Recycle Bin.'

        return Response(response_body, status=status.HTTP_200_OK)



ONGOING_ORDER_STATUSES = (
    'PENDING',
    'CONFIRMED',
    'PROCESSING',
    'PACKED',
    'SHIPPED',
    'OUT_FOR_DELIVERY',
    'FAILED_DELIVERY',
)


class CustomerAddressDeleteView(APIView):
    """
    DELETE /api/admin-portal/customers/<pk>/addresses/<address_id>/
    Safely deletes a customer's saved shipping address (CustomerAddress).
    - Blocks deletion (409) if any ongoing order references source_address_id.
    - Allows deletion for addresses only referenced by completed/delivered/cancelled orders.
    - NEVER modifies or deletes Order or OrderShippingAddressSnapshot rows.
    - Safely promotes another saved address to default if the deleted one was default.
    - Records deletion metadata in MongoDB admin audit logs.
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def delete(self, request, pk, address_id):
        from apps.orders.models import Order
        from .models import CustomerAddress

        with transaction.atomic():
            address = (
                CustomerAddress.objects.select_for_update()
                .filter(pk=address_id, user_id=pk)
                .first()
            )
            if not address:
                return Response(
                    {'error': 'Saved shipping address not found for this customer.'},
                    status=status.HTTP_404_NOT_FOUND,
                )

            ongoing_orders = list(
                Order.objects.filter(
                    user_id=pk,
                    source_address_id=address.id,
                    status__in=ONGOING_ORDER_STATUSES,
                ).values('id', 'order_number', 'status')
            )
            if ongoing_orders:
                refs = [o['order_number'] or f"#{o['id']}" for o in ongoing_orders[:5]]
                return Response(
                    {
                        'error': (
                            'Cannot delete this shipping address because it is linked to '
                            f"{len(ongoing_orders)} active/ongoing order(s): {', '.join(refs)}. "
                            'Wait until those orders are completed or cancelled before deleting.'
                        ),
                        'code': 'address_in_use_by_ongoing_order',
                        'ongoing_order_numbers': refs,
                        'ongoing_orders_count': len(ongoing_orders),
                    },
                    status=status.HTTP_409_CONFLICT,
                )

            completed_count = Order.objects.filter(
                user_id=pk,
                source_address_id=address.id,
            ).exclude(status__in=ONGOING_ORDER_STATUSES).count()

            was_default = bool(address.is_default)
            audit_meta = {
                'customer_id': pk,
                'address_id': address.id,
                'address_type': address.address_type,
                'city': address.city,
                'pincode': address.pincode,
                'was_default': was_default,
                'completed_orders_count': completed_count,
            }
            address.delete()

            new_default_id = None
            if was_default:
                replacement = (
                    CustomerAddress.objects.filter(user_id=pk)
                    .order_by('-updated_at', '-id')
                    .first()
                )
                if replacement:
                    replacement.is_default = True
                    replacement.save(update_fields=['is_default', 'updated_at'])
                    new_default_id = replacement.id

        try:
            from apps.admin_auth.mongo import get_admin_logs_collection
            admin_username = getattr(request, 'admin_user', {}).get('username', 'admin')
            get_admin_logs_collection().insert_one({
                'admin': admin_username,
                'action': 'CUSTOMER_ADDRESS_DELETED',
                **audit_meta,
                'new_default_address_id': new_default_id,
                'timestamp': timezone.now(),
            })
        except Exception:
            pass

        return Response(
            {
                'message': (
                    'Saved shipping address deleted successfully. '
                    'Existing order records and invoices remain unchanged.'
                ),
                'deleted_address_id': address_id,
                'was_default': was_default,
                'new_default_address_id': new_default_id,
                'preserved_completed_orders_count': completed_count,
            },
            status=status.HTTP_200_OK,
        )
