"""
Advanced Razorpay Payment Monitoring, Disputes, Security Alerts,
Gateway Health & Webhook Logs Admin APIs.
All endpoints require IsMongoDBAdminAuthenticated and read real PostgreSQL rows.
"""

from decimal import Decimal

from django.db import transaction
from django.db.models import Count, Q, Sum
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from rest_framework import status
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.admin_auth.permissions import IsMongoDBAdminAuthenticated
from apps.payments.models import (
    PaymentDispute,
    PaymentGatewayEvent,
    PaymentSecurityAlert,
    PaymentTransaction,
    RazorpayWebhookEvent,
)
from apps.payments.services.webhook_processor import process_razorpay_event


class MonitoringPagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = 'page_size'
    max_page_size = 100


@method_decorator(never_cache, name='dispatch')
class PaymentMonitoringOverviewView(APIView):
    """
    GET /api/admin-portal/payments/monitoring/
    Returns real database-calculated monitoring KPIs distinguishing
    CAPTURED vs AUTHORIZED vs PENDING vs FAILED vs REFUNDED.
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def get(self, request):
        agg = PaymentTransaction.objects.aggregate(
            total_count=Count('id'),
            captured_count=Count('id', filter=Q(status__in=['CAPTURED', 'SUCCESS', 'COLLECTED'])),
            captured_sum=Sum('amount', filter=Q(status__in=['CAPTURED', 'SUCCESS', 'COLLECTED'])),
            authorized_count=Count('id', filter=Q(status='AUTHORIZED')),
            authorized_sum=Sum('amount', filter=Q(status='AUTHORIZED')),
            failed_count=Count('id', filter=Q(status='FAILED')),
            failed_sum=Sum('amount', filter=Q(status='FAILED')),
            pending_count=Count('id', filter=Q(status__in=['PENDING', 'CREATED'])),
            pending_sum=Sum('amount', filter=Q(status__in=['PENDING', 'CREATED'])),
            refunded_sum=Sum('refunded_amount'),
            partial_refund_count=Count('id', filter=Q(status='PARTIALLY_REFUNDED')),
            full_refund_count=Count('id', filter=Q(status='REFUNDED')),
            total_volume=Sum('amount', filter=Q(status__in=['CAPTURED', 'SUCCESS', 'COLLECTED', 'PARTIALLY_REFUNDED', 'REFUNDED'])),
        )
        captured_n = agg['captured_count'] or 0
        failed_n = agg['failed_count'] or 0
        denom = captured_n + failed_n
        success_rate = round((captured_n / denom) * 100, 2) if denom > 0 else 0.0
        failed_rate = round((failed_n / denom) * 100, 2) if denom > 0 else 0.0

        active_downtime = PaymentGatewayEvent.objects.filter(category='DOWNTIME', status='ACTIVE').count()
        scheduled_downtime = PaymentGatewayEvent.objects.filter(category='DOWNTIME', status='SCHEDULED').count()
        active_health_alerts = PaymentGatewayEvent.objects.exclude(category='DOWNTIME').filter(status='ACTIVE').count()
        open_disputes = PaymentDispute.objects.exclude(status__in=['WON', 'LOST', 'CLOSED']).count()
        action_req_disputes = PaymentDispute.objects.filter(action_required=True).count()
        open_security_alerts = PaymentSecurityAlert.objects.exclude(status='RESOLVED').count()
        failed_webhooks = RazorpayWebhookEvent.objects.filter(status='FAILED').count()

        recent_webhooks = list(
            RazorpayWebhookEvent.objects.order_by('-received_at')[:10].values(
                'id', 'event_id', 'event_type', 'razorpay_order_id',
                'razorpay_payment_id', 'status', 'retry_count',
                'error_message', 'received_at', 'processed_at',
            )
        )
        downtime_alerts = list(
            PaymentGatewayEvent.objects.filter(category='DOWNTIME', status__in=['ACTIVE', 'SCHEDULED'])
            .order_by('-updated_at')[:5]
            .values('id', 'incident_id', 'event_type', 'status', 'severity', 'method', 'message', 'started_at', 'updated_at')
        )

        return Response({
            'captured': {'count': captured_n, 'total': float(agg['captured_sum'] or 0)},
            'authorized': {'count': agg['authorized_count'] or 0, 'total': float(agg['authorized_sum'] or 0)},
            'failed': {'count': failed_n, 'total': float(agg['failed_sum'] or 0)},
            'pending': {'count': agg['pending_count'] or 0, 'total': float(agg['pending_sum'] or 0)},
            'refunded_total': float(agg['refunded_sum'] or 0),
            'partial_refund_count': agg['partial_refund_count'] or 0,
            'full_refund_count': agg['full_refund_count'] or 0,
            'payment_volume': float(agg['total_volume'] or 0),
            'success_rate': success_rate,
            'failed_rate': failed_rate,
            'counts': {
                'active_downtime': active_downtime,
                'scheduled_downtime': scheduled_downtime,
                'active_health_alerts': active_health_alerts,
                'open_disputes': open_disputes,
                'action_required_disputes': action_req_disputes,
                'open_security_alerts': open_security_alerts,
                'failed_webhooks': failed_webhooks,
            },
            'recent_webhooks': recent_webhooks,
            'downtime_alerts': downtime_alerts,
        })


@method_decorator(never_cache, name='dispatch')
class WebhookEventListView(APIView):
    """GET /api/admin-portal/payments/webhooks/"""
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def get(self, request):
        qs = RazorpayWebhookEvent.objects.all().order_by('-received_at')
        event_type = request.query_params.get('event_type', '').strip()
        status_f = request.query_params.get('status', '').strip()
        payment_id = request.query_params.get('payment_id', '').strip()
        order_id = request.query_params.get('order_id', '').strip()
        date_from = request.query_params.get('date_from', '').strip()
        date_to = request.query_params.get('date_to', '').strip()

        if event_type and event_type != 'ALL':
            qs = qs.filter(event_type=event_type)
        if status_f and status_f != 'ALL':
            qs = qs.filter(status=status_f)
        if payment_id:
            qs = qs.filter(razorpay_payment_id__icontains=payment_id)
        if order_id:
            qs = qs.filter(razorpay_order_id__icontains=order_id)
        if date_from:
            qs = qs.filter(received_at__date__gte=date_from)
        if date_to:
            qs = qs.filter(received_at__date__lte=date_to)

        paginator = MonitoringPagination()
        page = paginator.paginate_queryset(qs, request)
        results = [
            {
                'id': ev.id,
                'event_id': ev.event_id,
                'event_type': ev.event_type,
                'razorpay_order_id': ev.razorpay_order_id,
                'razorpay_payment_id': ev.razorpay_payment_id,
                'gateway_entity_id': ev.gateway_entity_id,
                'status': ev.status,
                'retry_count': ev.retry_count,
                'error_message': ev.error_message,
                'received_at': ev.received_at.isoformat() if ev.received_at else None,
                'processed_at': ev.processed_at.isoformat() if ev.processed_at else None,
                'can_retry': ev.status == 'FAILED' and bool(ev.payload_snapshot),
            }
            for ev in page
        ]
        return paginator.get_paginated_response(results)


@method_decorator(never_cache, name='dispatch')
class WebhookEventRetryView(APIView):
    """
    POST /api/admin-portal/payments/webhooks/<id>/retry/
    Safely retries a FAILED webhook event through the idempotent processor.
    Never allows editing verified payment records.
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def post(self, request, pk):
        with transaction.atomic():
            try:
                ev = RazorpayWebhookEvent.objects.select_for_update().get(pk=pk)
            except RazorpayWebhookEvent.DoesNotExist:
                return Response({'error': 'Webhook event not found.'}, status=status.HTTP_404_NOT_FOUND)

            if ev.status == 'PROCESSED':
                return Response({'error': 'Event has already been processed successfully.'}, status=status.HTTP_400_BAD_REQUEST)
            if not ev.payload_snapshot:
                return Response({'error': 'No sanitized payload snapshot available to retry this event.'}, status=status.HTTP_400_BAD_REQUEST)

            actor = request.admin_user.get('username', 'admin') if getattr(request, 'admin_user', None) else 'admin'
            ev.retry_count += 1
            ev.status = 'PROCESSING'
            ev.save(update_fields=['retry_count', 'status'])
            result = process_razorpay_event(ev, ev.payload_snapshot)

        try:
            from apps.admin_auth.mongo import get_admin_logs_collection
            get_admin_logs_collection().insert_one({
                'admin': actor,
                'action': 'WEBHOOK_EVENT_MANUAL_RETRY',
                'webhook_event_id': ev.event_id,
                'event_type': ev.event_type,
                'retry_count': ev.retry_count,
                'outcome_status': ev.status,
                'timestamp': timezone.now(),
            })
        except Exception:
            pass

        return Response({
            'success': result['outcome'] in ('processed', 'ignored'),
            'status': ev.status,
            'retry_count': ev.retry_count,
            'retried_by': actor,
            'error_message': ev.error_message,
        }, status=status.HTTP_200_OK if result['http_status'] == 200 else result['http_status'])


@method_decorator(never_cache, name='dispatch')
class PaymentDisputeListView(APIView):
    """GET /api/admin-portal/payments/disputes/"""
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def get(self, request):
        qs = PaymentDispute.objects.select_related('order', 'payment').order_by('-action_required', '-created_at')
        status_f = request.query_params.get('status', '').strip()
        action_only = request.query_params.get('action_required', '').strip().lower()
        search = request.query_params.get('search', '').strip()

        if status_f and status_f != 'ALL':
            qs = qs.filter(status=status_f)
        if action_only in ('1', 'true', 'yes'):
            qs = qs.filter(action_required=True)
        if search:
            qs = qs.filter(
                Q(dispute_id__icontains=search)
                | Q(razorpay_payment_id__icontains=search)
                | Q(razorpay_order_id__icontains=search)
                | Q(order__order_number__icontains=search)
            )

        paginator = MonitoringPagination()
        page = paginator.paginate_queryset(qs, request)
        results = [
            {
                'id': d.id,
                'dispute_id': d.dispute_id,
                'order_id': d.order_id,
                'order_number': d.order.order_number if d.order else None,
                'payment_id': d.payment_id,
                'razorpay_payment_id': d.razorpay_payment_id,
                'razorpay_order_id': d.razorpay_order_id,
                'amount': float(d.amount),
                'currency': d.currency,
                'status': d.status,
                'reason_code': d.reason_code,
                'latest_event': d.latest_event,
                'action_required': d.action_required,
                'respond_by': d.respond_by.isoformat() if d.respond_by else None,
                'admin_notes': d.admin_notes,
                'created_at': d.created_at.isoformat() if d.created_at else None,
                'updated_at': d.updated_at.isoformat() if d.updated_at else None,
            }
            for d in page
        ]
        return paginator.get_paginated_response(results)


@method_decorator(never_cache, name='dispatch')
class PaymentDisputeUpdateView(APIView):
    """PATCH /api/admin-portal/payments/disputes/<id>/ — internal notes only."""
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def patch(self, request, pk):
        try:
            dispute = PaymentDispute.objects.get(pk=pk)
        except PaymentDispute.DoesNotExist:
            return Response({'error': 'Dispute not found.'}, status=status.HTTP_404_NOT_FOUND)
        dispute.admin_notes = str(request.data.get('admin_notes', dispute.admin_notes))[:4000]
        dispute.save(update_fields=['admin_notes', 'updated_at'])
        return Response({'id': dispute.id, 'admin_notes': dispute.admin_notes})


@method_decorator(never_cache, name='dispatch')
class PaymentSecurityAlertListView(APIView):
    """GET /api/admin-portal/payments/security-alerts/"""
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def get(self, request):
        qs = PaymentSecurityAlert.objects.select_related('order', 'payment', 'customer').order_by('-created_at')
        status_f = request.query_params.get('status', '').strip()
        severity_f = request.query_params.get('severity', '').strip()
        type_f = request.query_params.get('alert_type', '').strip()
        search = request.query_params.get('search', '').strip()

        if status_f and status_f != 'ALL':
            qs = qs.filter(status=status_f)
        if severity_f and severity_f != 'ALL':
            qs = qs.filter(severity=severity_f)
        if type_f and type_f != 'ALL':
            qs = qs.filter(alert_type=type_f)
        if search:
            qs = qs.filter(
                Q(summary__icontains=search)
                | Q(razorpay_order_id__icontains=search)
                | Q(razorpay_payment_id__icontains=search)
                | Q(order__order_number__icontains=search)
                | Q(customer__email__icontains=search)
            )

        paginator = MonitoringPagination()
        page = paginator.paginate_queryset(qs, request)
        results = [
            {
                'id': a.id,
                'alert_type': a.alert_type,
                'severity': a.severity,
                'status': a.status,
                'summary': a.summary,
                'details': a.details,
                'order_id': a.order_id,
                'order_number': a.order.order_number if a.order else None,
                'payment_id': a.payment_id,
                'customer_id': a.customer_id,
                'customer_email': a.customer.email if a.customer else None,
                'razorpay_order_id': a.razorpay_order_id,
                'razorpay_payment_id': a.razorpay_payment_id,
                'admin_notes': a.admin_notes,
                'resolved_by': a.resolved_by,
                'resolved_at': a.resolved_at.isoformat() if a.resolved_at else None,
                'created_at': a.created_at.isoformat() if a.created_at else None,
            }
            for a in page
        ]
        return paginator.get_paginated_response(results)


@method_decorator(never_cache, name='dispatch')
class PaymentSecurityAlertUpdateView(APIView):
    """PATCH /api/admin-portal/payments/security-alerts/<id>/"""
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def patch(self, request, pk):
        try:
            alert = PaymentSecurityAlert.objects.get(pk=pk)
        except PaymentSecurityAlert.DoesNotExist:
            return Response({'error': 'Security alert not found.'}, status=status.HTTP_404_NOT_FOUND)

        allowed = {'OPEN', 'INVESTIGATING', 'RESOLVED'}
        new_status = str(request.data.get('status') or alert.status).upper()
        if new_status not in allowed:
            return Response({'error': 'Invalid status.'}, status=status.HTTP_400_BAD_REQUEST)

        alert.status = new_status
        if 'admin_notes' in request.data:
            alert.admin_notes = str(request.data.get('admin_notes') or '')[:4000]
        if new_status == 'RESOLVED':
            alert.resolved_by = request.admin_user.get('username', 'admin') if getattr(request, 'admin_user', None) else 'admin'
            alert.resolved_at = timezone.now()
        else:
            alert.resolved_by = ''
            alert.resolved_at = None
        alert.save(update_fields=['status', 'admin_notes', 'resolved_by', 'resolved_at', 'updated_at'])
        return Response({
            'id': alert.id,
            'status': alert.status,
            'admin_notes': alert.admin_notes,
            'resolved_by': alert.resolved_by,
            'resolved_at': alert.resolved_at.isoformat() if alert.resolved_at else None,
        })


@method_decorator(never_cache, name='dispatch')
class PaymentGatewayHealthView(APIView):
    """
    GET /api/admin-portal/payments/gateway-health/
    Returns real Razorpay webhook-reported downtime and health decline events.
    Never invents live gateway health when no events have been received.
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def get(self, request):
        def _ser(qs):
            return list(qs.values(
                'id', 'incident_id', 'category', 'event_type', 'status',
                'severity', 'method', 'message', 'started_at', 'resolved_at',
                'created_at', 'updated_at',
            ))

        all_ev = PaymentGatewayEvent.objects.all()
        last_wh = RazorpayWebhookEvent.objects.order_by('-received_at').values('received_at', 'event_type', 'status').first()
        recent_wh_failures = list(
            RazorpayWebhookEvent.objects.filter(status='FAILED')
            .order_by('-received_at')[:10]
            .values('id', 'event_id', 'event_type', 'error_message', 'retry_count', 'received_at')
        )
        return Response({
            'has_events': all_ev.exists(),
            'gateway_status_label': (
                'Active Downtime Reported' if all_ev.filter(category='DOWNTIME', status='ACTIVE').exists()
                else 'Scheduled Downtime Reported' if all_ev.filter(category='DOWNTIME', status='SCHEDULED').exists()
                else 'Health Decline Alert Active' if all_ev.exclude(category='DOWNTIME').filter(status='ACTIVE').exists()
                else 'Unknown / No Active Alerts Reported' if not all_ev.exists()
                else 'No Active Incidents (From Received Events)'
            ),
            'last_webhook_received_at': last_wh['received_at'].isoformat() if last_wh and last_wh.get('received_at') else None,
            'last_webhook_event_type': last_wh['event_type'] if last_wh else None,
            'recent_webhook_failures': recent_wh_failures,
            'active_downtime': _ser(all_ev.filter(category='DOWNTIME', status='ACTIVE').order_by('-updated_at')),
            'scheduled_downtime': _ser(all_ev.filter(category='DOWNTIME', status='SCHEDULED').order_by('-updated_at')),
            'resolved_downtime': _ser(all_ev.filter(category='DOWNTIME', status__in=['RESOLVED', 'CANCELLED']).order_by('-updated_at')[:30]),
            'active_health_alerts': _ser(all_ev.exclude(category='DOWNTIME').filter(status='ACTIVE').order_by('-updated_at')),
            'historical_health_alerts': _ser(all_ev.exclude(category='DOWNTIME').filter(status='RESOLVED').order_by('-updated_at')[:30]),
        })


@method_decorator(never_cache, name='dispatch')
class PaymentReconciliationView(APIView):
    """
    POST /api/admin-portal/payments/reconcile/
    Controlled, admin-triggered reconciliation (zero background polling!).
    Compares explicitly selected local PaymentTransaction rows against Razorpay API.
    Defaults to read-only discrepancy report (apply_safe_fixes=False).
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def post(self, request):
        from apps.orders.razorpay_views import (
            _get_order_amount_paise,
            _has_razorpay_keys,
            _mark_order_paid,
            get_razorpay_client,
        )

        if not _has_razorpay_keys():
            return Response(
                {'error': 'Razorpay API credentials are not configured on the server.'},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        raw_ids = request.data.get('payment_ids')
        if not raw_ids and request.data.get('payment_id'):
            raw_ids = [request.data.get('payment_id')]
        if not isinstance(raw_ids, list) or not raw_ids:
            return Response(
                {'error': 'Provide payment_id or a non-empty payment_ids list.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        payment_ids = [int(i) for i in raw_ids[:25] if str(i).isdigit()]
        if not payment_ids:
            return Response({'error': 'No valid numeric payment IDs supplied.'}, status=status.HTTP_400_BAD_REQUEST)

        apply_fixes = bool(request.data.get('apply_safe_fixes', False))
        actor = request.admin_user.get('username', 'admin') if getattr(request, 'admin_user', None) else 'admin'
        client = get_razorpay_client()
        txns = list(PaymentTransaction.objects.select_related('order').filter(pk__in=payment_ids))

        results = []
        for txn in txns:
            order = txn.order
            rzp_pay_id = (txn.razorpay_payment_id or (order.razorpay_payment_id if order else '') or '').strip()
            rzp_ord_id = (txn.razorpay_order_id or (order.razorpay_order_id if order else '') or '').strip()
            entry = {
                'payment_id': txn.id,
                'order_id': order.id if order else None,
                'order_number': order.order_number if order else None,
                'local_status': txn.status,
                'local_order_payment_status': order.payment_status if order else None,
                'razorpay_payment_id': rzp_pay_id,
                'razorpay_order_id': rzp_ord_id,
                'gateway_status': None,
                'discrepancies': [],
                'fixed': False,
            }
            if not rzp_pay_id:
                entry['discrepancies'].append('MISSING_RAZORPAY_PAYMENT_ID')
                results.append(entry)
                continue

            try:
                gw = client.payment.fetch(rzp_pay_id)
            except Exception as exc:
                entry['discrepancies'].append(f'GATEWAY_FETCH_ERROR: {str(exc)[:120]}')
                results.append(entry)
                continue

            if not isinstance(gw, dict):
                entry['discrepancies'].append('INVALID_GATEWAY_RESPONSE')
                results.append(entry)
                continue

            gw_status = str(gw.get('status') or '').lower()
            gw_amount = gw.get('amount')
            gw_refunded = gw.get('amount_refunded')
            entry['gateway_status'] = gw_status

            expected_paise = _get_order_amount_paise(order) if order else int(round(Decimal(str(txn.amount)) * 100))
            if gw_amount is not None and int(gw_amount) != expected_paise:
                entry['discrepancies'].append(f'AMOUNT_MISMATCH (local={expected_paise}, gateway={gw_amount})')

            local_refunded_paise = int(round(Decimal(str(txn.refunded_amount)) * 100))
            if gw_refunded is not None and int(gw_refunded) != local_refunded_paise:
                entry['discrepancies'].append(f'REFUND_OUTDATED (local={local_refunded_paise}, gateway={gw_refunded})')

            if gw_status == 'captured' and txn.status not in ('CAPTURED', 'SUCCESS', 'PARTIALLY_REFUNDED', 'REFUNDED'):
                entry['discrepancies'].append('CAPTURED_NOT_MARKED_PAID')
                if apply_fixes and order and (gw_amount is None or int(gw_amount) == expected_paise):
                    with transaction.atomic():
                        _mark_order_paid(order, rzp_pay_id, gateway_status='captured')
                    entry['fixed'] = True
            elif gw_status in ('failed', 'refunded') and txn.status in ('CAPTURED', 'SUCCESS'):
                entry['discrepancies'].append(f'STATUS_MISMATCH (local={txn.status}, gateway={gw_status})')

            results.append(entry)

        try:
            from apps.admin_auth.mongo import get_admin_logs_collection
            get_admin_logs_collection().insert_one({
                'admin': actor,
                'action': 'PAYMENT_RECONCILIATION_RUN',
                'payment_ids': payment_ids,
                'apply_safe_fixes': apply_fixes,
                'discrepancy_count': sum(1 for r in results if r['discrepancies']),
                'timestamp': timezone.now(),
            })
        except Exception:
            pass

        return Response({
            'checked_count': len(results),
            'discrepancy_count': sum(1 for r in results if r['discrepancies']),
            'apply_safe_fixes': apply_fixes,
            'results': results,
        })
