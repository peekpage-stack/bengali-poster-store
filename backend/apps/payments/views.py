"""
Payments Management API Views
-----------------------------
Handles listing payments, dashboard metrics, transaction verification,
and provider-confirmed refund processing.
"""

from decimal import Decimal
import logging
from django.db import transaction
from django.db.models import Sum, Count, Q
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from rest_framework import generics, status
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.pagination import PageNumberPagination
from rest_framework.exceptions import ValidationError

from .models import PaymentTransaction, RefundRequest, PaymentMethod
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


logger = logging.getLogger(__name__)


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
        qs = PaymentTransaction.objects.all()

        # Aggregations
        successful = qs.filter(status='SUCCESS').aggregate(count=Count('id'), total=Sum('amount'))
        pending = qs.filter(status='PENDING').aggregate(count=Count('id'), total=Sum('amount'))
        failed = qs.filter(status='FAILED').aggregate(count=Count('id'), total=Sum('amount'))
        refunded = qs.aggregate(total=Sum('refunded_amount'))

        cod = qs.filter(payment_method='COD').aggregate(count=Count('id'), total=Sum('amount'))
        online = qs.exclude(payment_method='COD').aggregate(count=Count('id'), total=Sum('amount'))

        pending_refunds = RefundRequest.objects.filter(status='PENDING').count()
        completed_refunds = RefundRequest.objects.filter(status='COMPLETED').count()

        return Response({
            'successful': {
                'count': successful['count'] or 0,
                'total': float(successful['total'] or 0),
            },
            'pending': {
                'count': pending['count'] or 0,
                'total': float(pending['total'] or 0),
            },
            'failed': {
                'count': failed['count'] or 0,
                'total': float(failed['total'] or 0),
            },
            'refunded_amount': float(refunded['total'] or 0),
            'cod': {
                'count': cod['count'] or 0,
                'total': float(cod['total'] or 0),
            },
            'online': {
                'count': online['count'] or 0,
                'total': float(online['total'] or 0),
            },
            'pending_refunds_count': pending_refunds,
            'completed_refunds_count': completed_refunds,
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

        return queryset.order_by('-created_at')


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

        try:
            result = verify_gateway_payment(payment, actor_username=request.admin_user['username'])
        except PaymentGatewayError as error:
            return Response(
                {'error': error.detail, 'code': error.code},
                status=error.status_code,
            )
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

        try:
            with transaction.atomic():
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
                result = execute_gateway_refund(
                    refund_req,
                    actor_username=request.admin_user['username'],
                )
            return Response(result, status=status.HTTP_200_OK)
        except RefundError as e:
            return Response({'error': e.detail, 'code': e.code}, status=e.status_code)
        except PaymentGatewayError as e:
            return Response({'error': e.detail, 'code': e.code}, status=e.status_code)
        except Exception as error:
            logger.error(
                'Refund initiation failed.',
                extra={
                    'event': 'refund_initiation_failed',
                    'exception_type': type(error).__name__,
                },
            )
            return Response(
                {'error': 'Refund processing failed. Please try again or contact support.'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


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
        except PaymentGatewayError as e:
            return Response({'error': e.detail, 'code': e.code}, status=e.status_code)
        except Exception as error:
            logger.error(
                'Refund approval failed.',
                extra={
                    'event': 'refund_approval_failed',
                    'exception_type': type(error).__name__,
                },
            )
            return Response(
                {'error': 'Refund processing failed. Please try again or contact support.'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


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
