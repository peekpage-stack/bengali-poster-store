"""
Payments Management API Views
-----------------------------
Handles listing payments, dashboard metrics, transaction verification,
and provider-confirmed refund processing.
"""

from decimal import Decimal
import csv
from django.db import transaction
from django.db.models import Sum, Count, Q
from django.http import HttpResponse
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from rest_framework import generics, status
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.pagination import PageNumberPagination
from rest_framework.exceptions import ValidationError

from .models import PaymentTransaction, RefundRequest, PaymentMethod, PaymentSettings
from .serializers import (
    PaymentTransactionSerializer,
    RefundRequestSerializer,
    RefundCreateSerializer,
    RefundRejectSerializer,
    RefundApproveSerializer,
)
from .services.gateway import (
    verify_gateway_payment,
    execute_gateway_refund,
    reject_gateway_refund,
    RefundError,
    PaymentGatewayError,
)
from apps.admin_auth.permissions import IsMongoDBAdminAuthenticated


class PaymentPagination(PageNumberPagination):
    page_size = 15
    page_size_query_param = 'page_size'
    max_page_size = 100


@method_decorator(never_cache, name='dispatch')
class PaymentDashboardStatsView(APIView):
    """
    GET /api/admin-portal/payments/dashboard/
    Returns summary counters for payments, refunds, and methods.
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def get(self, request):
        # Collapsed from 11 separate queries down to 2 conditional-aggregate SQL queries
        success_q = Q(status__in=['SUCCESS', 'CAPTURED', 'COLLECTED'])
        pending_q = Q(status__in=['PENDING', 'CREATED', 'AUTHORIZED'])
        failed_q = Q(status__in=['FAILED', 'CANCELLED'])
        cod_q = Q(payment_method='COD')
        online_q = ~Q(payment_method='COD')

        agg = PaymentTransaction.objects.aggregate(
            total_count=Count('id'),
            total_sum=Sum('amount'),
            successful_count=Count('id', filter=success_q),
            successful_sum=Sum('amount', filter=success_q),
            pending_count=Count('id', filter=pending_q),
            pending_sum=Sum('amount', filter=pending_q),
            failed_count=Count('id', filter=failed_q),
            failed_sum=Sum('amount', filter=failed_q),
            refunded_sum=Sum('refunded_amount'),
            cod_count=Count('id', filter=cod_q),
            cod_sum=Sum('amount', filter=cod_q),
            cod_pending_count=Count('id', filter=cod_q & Q(status='PENDING')),
            cod_pending_sum=Sum('amount', filter=cod_q & Q(status='PENDING')),
            cod_collected_count=Count('id', filter=cod_q & Q(status__in=['COLLECTED', 'SUCCESS'])),
            cod_collected_sum=Sum('amount', filter=cod_q & Q(status__in=['COLLECTED', 'SUCCESS'])),
            online_count=Count('id', filter=online_q),
            online_sum=Sum('amount', filter=online_q),
            online_collected_count=Count('id', filter=online_q & Q(status__in=['SUCCESS', 'CAPTURED'])),
            online_collected_sum=Sum('amount', filter=online_q & Q(status__in=['SUCCESS', 'CAPTURED'])),
        )

        ref_agg = RefundRequest.objects.aggregate(
            pending_refunds=Count('id', filter=Q(status__in=['PENDING', 'PROCESSING'])),
            completed_refunds=Count('id', filter=Q(status='COMPLETED')),
        )

        return Response({
            'total_payments': {'count': agg['total_count'] or 0, 'total': float(agg['total_sum'] or 0)},
            'successful': {'count': agg['successful_count'] or 0, 'total': float(agg['successful_sum'] or 0)},
            'pending': {'count': agg['pending_count'] or 0, 'total': float(agg['pending_sum'] or 0)},
            'failed': {'count': agg['failed_count'] or 0, 'total': float(agg['failed_sum'] or 0)},
            'refunded_amount': float(agg['refunded_sum'] or 0),
            'cod': {'count': agg['cod_count'] or 0, 'total': float(agg['cod_sum'] or 0)},
            'cod_pending': {'count': agg['cod_pending_count'] or 0, 'total': float(agg['cod_pending_sum'] or 0)},
            'cod_collected': {'count': agg['cod_collected_count'] or 0, 'total': float(agg['cod_collected_sum'] or 0)},
            'online': {'count': agg['online_count'] or 0, 'total': float(agg['online_sum'] or 0)},
            'online_collected': {'count': agg['online_collected_count'] or 0, 'total': float(agg['online_collected_sum'] or 0)},
            'pending_refunds_count': ref_agg['pending_refunds'] or 0,
            'completed_refunds_count': ref_agg['completed_refunds'] or 0,
        }, status=status.HTTP_200_OK)


@method_decorator(never_cache, name='dispatch')
class PaymentListView(generics.ListAPIView):
    """
    GET /api/admin-portal/payments/ - List all payment transactions
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]
    serializer_class = PaymentTransactionSerializer
    pagination_class = PaymentPagination

    def get_queryset(self):
        queryset = PaymentTransaction.objects.select_related('order__user').prefetch_related('refund_requests')
        status_filter = self.request.query_params.get('status')
        method_filter = self.request.query_params.get('method') or self.request.query_params.get('payment_method')
        search = self.request.query_params.get('search', '').strip()
        date_from = self.request.query_params.get('date_from', '').strip()
        date_to = self.request.query_params.get('date_to', '').strip()

        if status_filter and status_filter != 'ALL':
            queryset = queryset.filter(status=status_filter)
        if method_filter and method_filter != 'ALL':
            queryset = queryset.filter(payment_method=method_filter)

        if search:
            if search.startswith('#'):
                search = search[1:]
            q = (
                Q(transaction_id__icontains=search)
                | Q(razorpay_payment_id__icontains=search)
                | Q(razorpay_order_id__icontains=search)
                | Q(order__order_number__icontains=search)
                | Q(order__full_name__icontains=search)
                | Q(order__phone__icontains=search)
                | Q(order__user__email__icontains=search)
                | Q(order__user__full_name__icontains=search)
            )
            if search.isdecimal():
                q |= Q(order__id=int(search)) | Q(id=int(search))
            queryset = queryset.filter(q).distinct()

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

        amount_min = self.request.query_params.get('amount_min', '').strip()
        amount_max = self.request.query_params.get('amount_max', '').strip()
        if amount_min:
            try:
                queryset = queryset.filter(amount__gte=Decimal(amount_min))
            except Exception:
                pass
        if amount_max:
            try:
                queryset = queryset.filter(amount__lte=Decimal(amount_max))
            except Exception:
                pass

        ordering = self.request.query_params.get('ordering', '-created_at').strip()
        allowed_ordering = {'created_at', '-created_at', 'amount', '-amount', 'status', '-status'}
        if ordering not in allowed_ordering:
            ordering = '-created_at'
        return queryset.order_by(ordering)


@method_decorator(never_cache, name='dispatch')
class PaymentDetailView(generics.RetrieveAPIView):
    """
    GET /api/admin-portal/payments/<id>/ - Get payment transaction details
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]
    serializer_class = PaymentTransactionSerializer

    def get_queryset(self):
        return PaymentTransaction.objects.select_related('order__user').prefetch_related('refund_requests')


@method_decorator(never_cache, name='dispatch')
class PaymentVerifyView(APIView):
    """
    POST /api/admin-portal/payments/<id>/verify/
    Verifies actual payment status with the backend or payment provider.
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def post(self, request, pk):
        try:
            payment = PaymentTransaction.objects.select_related('order').get(pk=pk)
        except PaymentTransaction.DoesNotExist:
            return Response({'error': 'Payment transaction not found.'}, status=status.HTTP_404_NOT_FOUND)

        result = verify_gateway_payment(payment, actor_username=request.admin_user['username'])
        try:
            from apps.notifications.models import NotificationType
            from apps.notifications.services import create_admin_notification
            if result.get('status') == 'SUCCESS':
                create_admin_notification(
                    NotificationType.PAYMENT_SUCCESS,
                    f"Payment verified for Order #{payment.order_id}",
                    f"Transaction {payment.transaction_id} (₹{payment.amount}) confirmed successful.",
                    actor=request.admin_user['username'],
                    related_order=payment.order,
                    metadata={'transaction_id': payment.transaction_id, 'amount': str(payment.amount)},
                )
            elif result.get('status') == 'FAILED':
                create_admin_notification(
                    NotificationType.PAYMENT_FAILED,
                    f"Payment failed for Order #{payment.order_id}",
                    f"Transaction {payment.transaction_id} (₹{payment.amount}) failed verification.",
                    actor=request.admin_user['username'],
                    related_order=payment.order,
                    metadata={'transaction_id': payment.transaction_id, 'amount': str(payment.amount)},
                )
        except Exception:
            pass
        return Response(result, status=status.HTTP_200_OK)


@method_decorator(never_cache, name='dispatch')
class PaymentInitiateRefundView(APIView):
    """
    POST /api/admin-portal/payments/<id>/refund/
    Initiates and processes a full or partial refund for a transaction.
    STRICT: Never marks refund successful without backend verification.
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def post(self, request, pk):
        try:
            payment = PaymentTransaction.objects.select_related('order').get(pk=pk)
        except PaymentTransaction.DoesNotExist:
            return Response({'error': 'Payment transaction not found.'}, status=status.HTTP_404_NOT_FOUND)

        serializer = RefundCreateSerializer(data={'payment_id': payment.id, **request.data})
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        amount = serializer.validated_data['amount']
        reason = serializer.validated_data['reason']

        # Pre-validate status & remaining balance before creating RefundRequest (avoids orphaned PENDING rows)
        if payment.status not in ('SUCCESS', 'CAPTURED', 'PARTIALLY_REFUNDED'):
            return Response(
                {
                    'error': f"Cannot refund transaction in status '{payment.status}'. Only captured/successful payments can be refunded.",
                    'code': 'invalid_payment_status',
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        from django.db.models import Sum
        total_paise = int(round(Decimal(str(payment.amount)) * 100))
        refunded_paise = int(round(Decimal(str(payment.refunded_amount)) * 100))
        inflight_dec = (
            RefundRequest.objects.filter(payment=payment, status='PROCESSING')
            .aggregate(total=Sum('amount'))['total']
            or Decimal('0.00')
        )
        inflight_paise = int(round(Decimal(str(inflight_dec)) * 100))
        remaining_paise = max(0, total_paise - refunded_paise - inflight_paise)
        req_paise = int(round(Decimal(str(amount)) * 100))
        if req_paise <= 0 or req_paise > remaining_paise:
            return Response(
                {
                    'error': f"Refund amount (₹{amount}) exceeds remaining refundable balance of ₹{Decimal(remaining_paise) / Decimal('100'):.2f}.",
                    'code': 'amount_exceeds_balance',
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Create refund request record
        refund_req = RefundRequest.objects.create(
            payment=payment,
            amount=amount,
            reason=reason,
            status='PENDING',
            requested_by=request.admin_user['username'],
        )
        try:
            from apps.notifications.models import NotificationType
            from apps.notifications.services import create_admin_notification
            create_admin_notification(
                NotificationType.REFUND_REQUEST,
                f"Refund requested for Order #{payment.order_id}",
                f"Refund of ₹{amount} requested. Reason: {reason}",
                actor=request.admin_user['username'],
                related_order=payment.order,
                metadata={'refund_id': refund_req.id, 'amount': str(amount)},
            )
        except Exception:
            pass

        # Execute refund through backend payment verification
        try:
            result = execute_gateway_refund(refund_req, actor_username=request.admin_user['username'])
            return Response(result, status=status.HTTP_200_OK)
        except RefundError as e:
            return Response({'error': e.detail, 'code': e.code}, status=e.status_code)
        except Exception as e:
            return Response({'error': f'Refund processing failed: {str(e)}'}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


@method_decorator(never_cache, name='dispatch')
class RefundRequestListView(generics.ListCreateAPIView):
    """
    GET  /api/admin-portal/refunds/ - List refund requests with filters
    POST /api/admin-portal/refunds/ - Create a pending refund request
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]
    serializer_class = RefundRequestSerializer
    pagination_class = PaymentPagination

    def get_queryset(self):
        queryset = RefundRequest.objects.select_related('payment__order__user')
        status_filter = self.request.query_params.get('status')
        search = self.request.query_params.get('search', '').strip()

        if status_filter and status_filter != 'ALL':
            queryset = queryset.filter(status=status_filter)

        if search:
            if search.startswith('#'):
                search = search[1:]
            q = (
                Q(payment__transaction_id__icontains=search)
                | Q(refund_transaction_id__icontains=search)
                | Q(payment__order__full_name__icontains=search)
                | Q(reason__icontains=search)
            )
            if search.isdecimal():
                q |= Q(payment__order__id=int(search)) | Q(id=int(search))
            queryset = queryset.filter(q).distinct()

        return queryset.order_by('-requested_at')

    def create(self, request, *args, **kwargs):
        serializer = RefundCreateSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        try:
            payment = PaymentTransaction.objects.get(id=serializer.validated_data['payment_id'])
        except PaymentTransaction.DoesNotExist:
            return Response({'error': 'Payment transaction not found.'}, status=status.HTTP_404_NOT_FOUND)

        refund = RefundRequest.objects.create(
            payment=payment,
            amount=serializer.validated_data['amount'],
            reason=serializer.validated_data['reason'],
            status='PENDING',
            requested_by=request.admin_user['username'],
        )

        return Response(RefundRequestSerializer(refund).data, status=status.HTTP_201_CREATED)


@method_decorator(never_cache, name='dispatch')
class RefundApproveView(APIView):
    """
    POST /api/admin-portal/refunds/<id>/approve/
    Approves and verifies refund execution with backend provider.
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def post(self, request, pk):
        try:
            refund_req = RefundRequest.objects.select_related('payment__order').get(pk=pk)
        except RefundRequest.DoesNotExist:
            return Response({'error': 'Refund request not found.'}, status=status.HTTP_404_NOT_FOUND)

        try:
            result = execute_gateway_refund(refund_req, actor_username=request.admin_user['username'])
            return Response(result, status=status.HTTP_200_OK)
        except RefundError as e:
            return Response({'error': e.detail, 'code': e.code}, status=e.status_code)
        except Exception as e:
            return Response({'error': f'Failed to process refund: {str(e)}'}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


@method_decorator(never_cache, name='dispatch')
class RefundRejectView(APIView):
    """
    POST /api/admin-portal/refunds/<id>/reject/
    Rejects a pending refund request with recorded reason.
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def post(self, request, pk):
        try:
            refund_req = RefundRequest.objects.get(pk=pk)
        except RefundRequest.DoesNotExist:
            return Response({'error': 'Refund request not found.'}, status=status.HTTP_404_NOT_FOUND)

        serializer = RefundRejectSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        reason = serializer.validated_data.get('rejection_reason', '')

        try:
            result = reject_gateway_refund(refund_req, actor_username=request.admin_user['username'], rejection_reason=reason)
            return Response(result, status=status.HTTP_200_OK)
        except RefundError as e:
            return Response({'error': e.detail, 'code': e.code}, status=e.status_code)


@method_decorator(never_cache, name='dispatch')
class PaymentSettingsAdminView(APIView):
    """
    GET/PATCH /api/admin-portal/payment-settings/
    Persistent PostgreSQL configuration for COD & Prepaid / Razorpay toggles.
    Records every change in the MongoDB admin audit log.
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def get(self, request):
        cfg = PaymentSettings.get_settings()
        from apps.orders.razorpay_views import _has_razorpay_keys
        return Response({
            'cod_enabled': bool(cfg.cod_enabled),
            'prepaid_enabled': bool(cfg.prepaid_enabled),
            'razorpay_configured': _has_razorpay_keys(),
            'updated_by': cfg.updated_by,
            'updated_at': cfg.updated_at.isoformat() if cfg.updated_at else None,
        }, status=status.HTTP_200_OK)

    def patch(self, request):
        cfg = PaymentSettings.get_settings()
        previous = {'cod_enabled': cfg.cod_enabled, 'prepaid_enabled': cfg.prepaid_enabled}
        changed = False
        if 'cod_enabled' in request.data:
            cfg.cod_enabled = bool(request.data.get('cod_enabled'))
            changed = True
        if 'prepaid_enabled' in request.data:
            cfg.prepaid_enabled = bool(request.data.get('prepaid_enabled'))
            changed = True
        if not changed:
            return Response({'error': 'Provide cod_enabled and/or prepaid_enabled.'}, status=status.HTTP_400_BAD_REQUEST)
        admin_username = request.admin_user.get('username', 'admin')
        cfg.updated_by = admin_username
        cfg.save(update_fields=['cod_enabled', 'prepaid_enabled', 'updated_by', 'updated_at'])

        try:
            from apps.admin_auth.mongo import get_admin_logs_collection
            get_admin_logs_collection().insert_one({
                'admin': admin_username,
                'action': 'PAYMENT_SETTINGS_UPDATED',
                'previous': previous,
                'current': {'cod_enabled': cfg.cod_enabled, 'prepaid_enabled': cfg.prepaid_enabled},
                'timestamp': timezone.now(),
            })
        except Exception:
            pass

        from apps.orders.razorpay_views import _has_razorpay_keys
        return Response({
            'message': 'Payment settings updated.',
            'cod_enabled': bool(cfg.cod_enabled),
            'prepaid_enabled': bool(cfg.prepaid_enabled),
            'razorpay_configured': _has_razorpay_keys(),
            'updated_by': cfg.updated_by,
            'updated_at': cfg.updated_at.isoformat() if cfg.updated_at else None,
        }, status=status.HTTP_200_OK)


@method_decorator(never_cache, name='dispatch')
class PaymentRefreshStatusView(APIView):
    """
    POST /api/admin-portal/payments/refresh-status/
    Refreshes real payment status directly from Razorpay API using the DB's
    razorpay_payment_id. Never allows manually marking an unverified payment paid.
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def post(self, request):
        payment_id = request.data.get('payment_id')
        if not payment_id:
            return Response({'error': 'payment_id is required.'}, status=status.HTTP_400_BAD_REQUEST)
        txn = PaymentTransaction.objects.select_related('order').filter(pk=payment_id).first()
        if not txn:
            return Response({'error': 'Payment transaction not found.'}, status=status.HTTP_404_NOT_FOUND)
        if txn.payment_method == 'COD':
            return Response({
                'payment_id': txn.id,
                'status': txn.status,
                'message': 'COD payments are managed via the Mark Collected workflow.',
            }, status=status.HTTP_200_OK)

        rzp_pay_id = (txn.razorpay_payment_id or getattr(txn.order, 'razorpay_payment_id', '') or '').strip()
        if not rzp_pay_id:
            return Response({'error': 'No Razorpay payment ID is recorded for this transaction yet.'}, status=status.HTTP_400_BAD_REQUEST)

        from apps.orders.razorpay_views import _has_razorpay_keys, get_razorpay_client, _mark_order_paid
        if not _has_razorpay_keys():
            return Response({'error': 'Razorpay credentials are not configured on the server.'}, status=status.HTTP_503_SERVICE_UNAVAILABLE)

        try:
            client = get_razorpay_client()
            fetched = client.payment.fetch(rzp_pay_id)
        except Exception as exc:
            return Response({'error': f'Unable to fetch status from Razorpay: {str(exc)}'}, status=status.HTTP_502_BAD_GATEWAY)

        gw_status = str((fetched or {}).get('status') or '').lower()
        txn.gateway_status = gw_status
        if gw_status == 'captured':
            _mark_order_paid(txn.order, rzp_pay_id, gateway_status='captured')
            txn.refresh_from_db()
        elif gw_status == 'authorized':
            txn.status = 'AUTHORIZED'
            txn.verification_status = 'VERIFIED'
            txn.save(update_fields=['status', 'gateway_status', 'verification_status', 'updated_at'])
            txn.order.payment_status = 'AUTHORIZED'
            txn.order.save(update_fields=['payment_status', 'updated_at'])
        elif gw_status == 'failed':
            txn.status = 'FAILED'
            txn.failure_reason = str((fetched or {}).get('error_description') or 'Failed at Razorpay')[:1000]
            txn.save(update_fields=['status', 'gateway_status', 'failure_reason', 'updated_at'])
            if txn.order.payment_status not in ('PAID', 'CAPTURED', 'REFUNDED'):
                txn.order.payment_status = 'FAILED'
                txn.order.save(update_fields=['payment_status', 'updated_at'])
        elif gw_status == 'refunded':
            txn.status = 'REFUNDED'
            txn.save(update_fields=['status', 'gateway_status', 'updated_at'])
            txn.order.payment_status = 'REFUNDED'
            txn.order.save(update_fields=['payment_status', 'updated_at'])
        else:
            txn.save(update_fields=['gateway_status', 'updated_at'])

        return Response({
            'payment_id': txn.id,
            'gateway_status': gw_status,
            'status': txn.status,
            'order_payment_status': txn.order.payment_status,
        }, status=status.HTTP_200_OK)


@method_decorator(never_cache, name='dispatch')
class CodMarkCollectedView(APIView):
    """
    POST /api/admin-portal/payments/cod/mark-collected/
    Marks a pending COD payment as COLLECTED without changing order fulfillment status.
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    @transaction.atomic
    def post(self, request):
        payment_id = request.data.get('payment_id')
        order_id = request.data.get('order_id')
        if not payment_id and not order_id:
            return Response({'error': 'payment_id or order_id is required.'}, status=status.HTTP_400_BAD_REQUEST)

        txn = (
            PaymentTransaction.objects.select_for_update().select_related('order').filter(pk=payment_id).first()
            if payment_id
            else PaymentTransaction.objects.select_for_update().select_related('order').filter(order_id=order_id, payment_method='COD').first()
        )
        if not txn:
            return Response({'error': 'COD payment record not found.'}, status=status.HTTP_404_NOT_FOUND)
        if txn.payment_method != 'COD':
            return Response({'error': 'Only Cash on Delivery (COD) payments can be marked collected.'}, status=status.HTTP_400_BAD_REQUEST)
        if txn.status == 'COLLECTED':
            return Response({'message': 'COD payment is already marked collected.', 'status': 'COLLECTED'}, status=status.HTTP_200_OK)

        now = timezone.now()
        admin_username = request.admin_user.get('username', 'admin')
        txn.status = 'COLLECTED'
        txn.verification_status = 'VERIFIED'
        txn.paid_at = now
        txn.cod_collected_by = admin_username
        txn.cod_collected_at = now
        txn.save(update_fields=['status', 'verification_status', 'paid_at', 'cod_collected_by', 'cod_collected_at', 'updated_at'])

        # Keep fulfillment status (order.status) strictly untouched!
        txn.order.payment_status = 'COLLECTED'
        txn.order.save(update_fields=['payment_status', 'updated_at'])

        try:
            from apps.admin_auth.mongo import get_admin_logs_collection
            get_admin_logs_collection().insert_one({
                'admin': admin_username,
                'action': 'COD_PAYMENT_COLLECTED',
                'payment_id': txn.id,
                'order_id': txn.order_id,
                'amount': float(txn.amount),
                'timestamp': now,
            })
        except Exception:
            pass

        return Response({
            'success': True,
            'message': f'COD payment of ₹{txn.amount} marked as collected.',
            'payment_id': txn.id,
            'status': 'COLLECTED',
            'order_payment_status': 'COLLECTED',
            'cod_collected_by': admin_username,
            'cod_collected_at': now.isoformat(),
        }, status=status.HTTP_200_OK)


@method_decorator(never_cache, name='dispatch')
class PaymentExportCsvView(APIView):
    """GET /api/admin-portal/payments/export/ — Exports filtered PostgreSQL payments as CSV."""
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def get(self, request):
        qs = PaymentTransaction.objects.select_related('order__user').order_by('-created_at')
        method_filter = request.query_params.get('method', '').strip()
        status_filter = request.query_params.get('status', '').strip()
        search = request.query_params.get('search', '').strip()
        date_from = request.query_params.get('date_from', '').strip()
        date_to = request.query_params.get('date_to', '').strip()
        amount_min = request.query_params.get('amount_min', '').strip()
        amount_max = request.query_params.get('amount_max', '').strip()

        if method_filter and method_filter != 'ALL':
            qs = qs.filter(payment_method=method_filter)
        if status_filter and status_filter != 'ALL':
            qs = qs.filter(status=status_filter)
        if search:
            if search.startswith('#'):
                search = search[1:]
            q = (
                Q(transaction_id__icontains=search)
                | Q(razorpay_payment_id__icontains=search)
                | Q(razorpay_order_id__icontains=search)
                | Q(order__order_number__icontains=search)
                | Q(order__full_name__icontains=search)
                | Q(order__phone__icontains=search)
                | Q(order__user__email__icontains=search)
            )
            if search.isdecimal():
                q |= Q(order__id=int(search)) | Q(id=int(search))
            qs = qs.filter(q).distinct()
        if date_from:
            try:
                qs = qs.filter(created_at__date__gte=date_from)
            except Exception:
                pass
        if date_to:
            try:
                qs = qs.filter(created_at__date__lte=date_to)
            except Exception:
                pass
        if amount_min:
            try:
                qs = qs.filter(amount__gte=Decimal(amount_min))
            except Exception:
                pass
        if amount_max:
            try:
                qs = qs.filter(amount__lte=Decimal(amount_max))
            except Exception:
                pass

        response = HttpResponse(content_type='text/csv')
        response['Content-Disposition'] = 'attachment; filename="peekpage_payments_export.csv"'
        writer = csv.writer(response)
        writer.writerow([
            'Payment ID', 'Order Number', 'Customer Name', 'Customer Email',
            'Method', 'Gateway', 'Razorpay Order ID', 'Razorpay Payment ID',
            'Amount (INR)', 'Refunded (INR)', 'Payment Status', 'Order Status',
            'Verification Status', 'COD Collected By', 'COD Collected At',
            'Paid At', 'Created At',
        ])
        for t in qs:
            writer.writerow([
                t.transaction_id,
                t.order.order_number or f'PP-{t.order_id}',
                t.order.full_name,
                t.order.user.email if t.order.user else '',
                t.payment_method,
                t.payment_gateway,
                t.razorpay_order_id,
                t.razorpay_payment_id,
                f'{t.amount:.2f}',
                f'{t.refunded_amount:.2f}',
                t.status,
                t.order.status,
                t.verification_status,
                t.cod_collected_by,
                t.cod_collected_at.isoformat() if t.cod_collected_at else '',
                t.paid_at.isoformat() if t.paid_at else '',
                t.created_at.isoformat() if t.created_at else '',
            ])
        return response
