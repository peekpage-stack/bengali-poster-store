"""
Centralized Event-Driven Razorpay Webhook Processor
----------------------------------------------------
Handles ALL enabled Razorpay lifecycle events idempotently inside atomic
savepoints:
  - Payment lifecycle: payment.authorized, payment.captured, payment.failed, order.paid
  - Refund lifecycle: refund.created, refund.processed, refund.failed, refund.speed_changed
  - Disputes: payment.dispute.{created,under_review,action_required,won,lost,closed}
  - Gateway downtime: payment.downtime.{started,updated,resolved,scheduled,cancelled}
  - Health monitoring: health.payment_{success_rate,volume}_decline.{created,updated,resolved}

Reused by BOTH live webhook intake and admin retry endpoints so duplicate or
retried events never repeat business operations or notifications.
"""

import logging
from datetime import datetime, timezone as dt_timezone
from decimal import Decimal

from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from apps.notifications.models import Notification, NotificationType
from apps.orders.models import Order
from apps.payments.models import (
    PaymentDispute,
    PaymentGatewayEvent,
    PaymentSecurityAlert,
    PaymentSettings,
    PaymentTransaction,
    RefundRequest,
)

logger = logging.getLogger(__name__)

SUPPORTED_EVENTS = frozenset({
    # Payment lifecycle
    'payment.authorized',
    'payment.captured',
    'payment.failed',
    'order.paid',
    # Refund lifecycle
    'refund.created',
    'refund.processed',
    'refund.failed',
    'refund.speed_changed',
    # Disputes
    'payment.dispute.created',
    'payment.dispute.under_review',
    'payment.dispute.action_required',
    'payment.dispute.won',
    'payment.dispute.lost',
    'payment.dispute.closed',
    # Gateway downtime
    'payment.downtime.started',
    'payment.downtime.updated',
    'payment.downtime.resolved',
    'payment.downtime.scheduled',
    'payment.downtime.cancelled',
    # Health monitoring
    'health.payment_success_rate_decline.created',
    'health.payment_success_rate_decline.updated',
    'health.payment_success_rate_decline.resolved',
    'health.payment_volume_decline.created',
    'health.payment_volume_decline.updated',
    'health.payment_volume_decline.resolved',
})

_SAFE_ENTITY_KEYS = (
    'id', 'order_id', 'payment_id', 'amount', 'amount_paid', 'currency',
    'status', 'speed', 'speed_processed', 'speed_requested', 'reason_code',
    'respond_by', 'error_description', 'error_reason', 'method', 'begin',
    'end', 'scheduled', 'severity', 'description', 'instrument', 'message',
)


def _sanitize_entity(entity):
    if not isinstance(entity, dict):
        return {}
    return {k: entity[k] for k in _SAFE_ENTITY_KEYS if k in entity and entity[k] is not None}


def sanitize_webhook_payload(payload):
    """Stores only allow-listed metadata (never secrets, cards, or PII blobs)."""
    if not isinstance(payload, dict):
        return {}
    inner = payload.get('payload') if isinstance(payload.get('payload'), dict) else {}
    out = {'event': str(payload.get('event') or '')[:80]}
    for section in ('payment', 'order', 'refund', 'dispute', 'payment_downtime', 'downtime', 'alert', 'health'):
        node = inner.get(section)
        if isinstance(node, dict):
            entity = node.get('entity') if isinstance(node.get('entity'), dict) else node
            cleaned = _sanitize_entity(entity)
            if cleaned:
                out[section] = cleaned
    return out


def _unix_to_dt(value):
    if value in (None, ''):
        return None
    if isinstance(value, datetime):
        return value if timezone.is_aware(value) else timezone.make_aware(value, dt_timezone.utc)
    try:
        ts = float(value)
        if ts > 0:
            return datetime.fromtimestamp(ts, tz=dt_timezone.utc)
    except (TypeError, ValueError, OSError):
        pass
    return None


def emit_unique_notification(notification_type, title, message, *, event_id='', actor='razorpay_webhook', related_order=None, related_customer=None, metadata=None):
    """Creates an admin Notification at most once per (notification_type, event_id)."""
    try:
        if event_id and Notification.objects.filter(
            notification_type=notification_type,
            metadata__webhook_event_id=event_id,
        ).exists():
            return None
        meta = dict(metadata or {})
        if event_id:
            meta['webhook_event_id'] = event_id
        return Notification.objects.create(
            notification_type=notification_type,
            title=str(title)[:250],
            message=str(message)[:1000],
            actor=actor,
            related_order=related_order,
            related_customer=related_customer,
            metadata=meta,
        )
    except Exception:
        logger.exception("Failed creating admin notification for event %s", event_id)
        return None


def record_security_alert(
    alert_type,
    summary,
    *,
    severity='HIGH',
    order=None,
    payment=None,
    customer=None,
    rzp_order_id='',
    rzp_payment_id='',
    event_id='',
    details=None,
):
    """Records a payment security alert without banning customers or cancelling orders."""
    try:
        if event_id and PaymentSecurityAlert.objects.filter(
            alert_type=alert_type,
            event_id=event_id[:120],
        ).exists():
            return None
        cust = customer or (order.user if order and getattr(order, 'user_id', None) else None)
        alert = PaymentSecurityAlert.objects.create(
            alert_type=alert_type,
            severity=severity,
            status='OPEN',
            order=order,
            payment=payment,
            customer=cust,
            razorpay_order_id=str(rzp_order_id or '')[:100],
            razorpay_payment_id=str(rzp_payment_id or '')[:100],
            event_id=str(event_id or '')[:120],
            summary=str(summary)[:255],
            details=details if isinstance(details, dict) else {},
        )
        if severity in ('HIGH', 'CRITICAL'):
            emit_unique_notification(
                NotificationType.PAYMENT_SECURITY,
                f"Security Alert: {alert_type.replace('_', ' ').title()}",
                summary,
                event_id=f"sec:{event_id}" if event_id else f"sec-alert:{alert.id}",
                related_order=order,
                related_customer=cust,
                metadata={'alert_id': alert.id, 'alert_type': alert_type, 'severity': severity},
            )
        return alert
    except Exception:
        logger.exception("Failed recording security alert %s", alert_type)
        return None


def _extract_entities(payload):
    """Normalizes both live Razorpay webhooks and sanitized retry snapshots."""
    inner = payload.get('payload') if isinstance(payload.get('payload'), dict) else payload
    def _ent(key):
        node = inner.get(key)
        if not isinstance(node, dict):
            return {}
        return node.get('entity') if isinstance(node.get('entity'), dict) else node

    payment_ent = _ent('payment')
    order_ent = _ent('order')
    refund_ent = _ent('refund')
    dispute_ent = _ent('dispute')
    downtime_ent = _ent('payment_downtime') or _ent('downtime')
    health_ent = _ent('alert') or _ent('health')
    return payment_ent, order_ent, refund_ent, dispute_ent, downtime_ent, health_ent


def _process_dispute(event, dispute_ent, event_id):
    dispute_id = str(dispute_ent.get('id') or '').strip()
    if not dispute_id:
        return {'outcome': 'ignored', 'reason': 'missing_dispute_id'}

    status_map = {
        'payment.dispute.created': 'CREATED',
        'payment.dispute.under_review': 'UNDER_REVIEW',
        'payment.dispute.action_required': 'ACTION_REQUIRED',
        'payment.dispute.won': 'WON',
        'payment.dispute.lost': 'LOST',
        'payment.dispute.closed': 'CLOSED',
    }
    new_status = status_map[event]
    rzp_payment_id = str(dispute_ent.get('payment_id') or '').strip()
    txn = PaymentTransaction.objects.filter(razorpay_payment_id=rzp_payment_id).select_related('order').first() if rzp_payment_id else None
    order = txn.order if txn else (Order.objects.filter(razorpay_payment_id=rzp_payment_id).first() if rzp_payment_id else None)
    rzp_order_id = (txn.razorpay_order_id if txn else (order.razorpay_order_id if order else '')) or ''
    amount_dec = Decimal(int(dispute_ent.get('amount') or 0)) / Decimal('100') if dispute_ent.get('amount') else (txn.amount if txn else Decimal('0.00'))
    currency = str(dispute_ent.get('currency') or 'INR').upper()[:10]
    reason_code = str(dispute_ent.get('reason_code') or '')[:120]
    respond_by = _unix_to_dt(dispute_ent.get('respond_by'))
    action_req = new_status == 'ACTION_REQUIRED'

    dispute, created = PaymentDispute.objects.select_for_update().get_or_create(
        dispute_id=dispute_id,
        defaults={
            'payment': txn,
            'order': order,
            'razorpay_payment_id': rzp_payment_id,
            'razorpay_order_id': rzp_order_id,
            'amount': amount_dec,
            'currency': currency,
            'status': new_status,
            'reason_code': reason_code,
            'latest_event': event,
            'action_required': action_req,
            'respond_by': respond_by,
            'metadata': _sanitize_entity(dispute_ent),
        },
    )
    if not created:
        # Preserve terminal WON/LOST/CLOSED states against stale earlier events
        terminal = {'WON', 'LOST', 'CLOSED'}
        if dispute.status not in terminal or new_status in terminal:
            dispute.status = new_status
            dispute.action_required = action_req
        if reason_code:
            dispute.reason_code = reason_code
        if respond_by:
            dispute.respond_by = respond_by
        if amount_dec > 0 and dispute.amount == 0:
            dispute.amount = amount_dec
        if txn and not dispute.payment_id:
            dispute.payment = txn
        if order and not dispute.order_id:
            dispute.order = order
        dispute.latest_event = event
        dispute.save()

    if event in ('payment.dispute.created', 'payment.dispute.action_required', 'payment.dispute.under_review', 'payment.dispute.lost'):
        urgency = 'URGENT: ' if event in ('payment.dispute.created', 'payment.dispute.action_required', 'payment.dispute.lost') else ''
        emit_unique_notification(
            NotificationType.PAYMENT_DISPUTE,
            f"{urgency}Dispute {new_status.replace('_', ' ')}: {dispute_id}",
            f"Dispute for payment {rzp_payment_id or 'N/A'} (₹{dispute.amount:.2f}) updated via {event}.",
            event_id=event_id,
            related_order=order,
            metadata={'dispute_id': dispute_id, 'status': new_status, 'action_required': action_req},
        )
    return {'outcome': 'processed', 'entity_id': dispute_id}


def _process_downtime(event, downtime_ent, event_id):
    incident_id = str(downtime_ent.get('id') or f"dt-{event_id}").strip()[:120]
    status_map = {
        'payment.downtime.started': 'ACTIVE',
        'payment.downtime.updated': 'ACTIVE',
        'payment.downtime.scheduled': 'SCHEDULED',
        'payment.downtime.resolved': 'RESOLVED',
        'payment.downtime.cancelled': 'CANCELLED',
    }
    new_status = status_map[event]
    method = str(downtime_ent.get('method') or downtime_ent.get('instrument') or '')[:80]
    severity = str(downtime_ent.get('severity') or ('CRITICAL' if new_status == 'ACTIVE' else 'INFO')).upper()
    if severity not in ('INFO', 'WARNING', 'CRITICAL'):
        severity = 'WARNING'
    message = str(downtime_ent.get('description') or downtime_ent.get('message') or f"Razorpay downtime event: {event}")[:1000]
    started_at = _unix_to_dt(downtime_ent.get('begin')) or timezone.now()
    resolved_at = _unix_to_dt(downtime_ent.get('end')) if new_status in ('RESOLVED', 'CANCELLED') else None
    if new_status in ('RESOLVED', 'CANCELLED') and not resolved_at:
        resolved_at = timezone.now()

    inc, created = PaymentGatewayEvent.objects.select_for_update().get_or_create(
        incident_id=incident_id,
        defaults={
            'category': 'DOWNTIME',
            'event_type': event,
            'status': new_status,
            'severity': severity,
            'method': method,
            'message': message,
            'started_at': started_at,
            'resolved_at': resolved_at,
            'metadata': _sanitize_entity(downtime_ent),
        },
    )
    if not created:
        if inc.status not in ('RESOLVED', 'CANCELLED') or new_status in ('RESOLVED', 'CANCELLED'):
            inc.status = new_status
        inc.event_type = event
        inc.severity = severity
        if method:
            inc.method = method
        inc.message = message
        if resolved_at:
            inc.resolved_at = resolved_at
        inc.metadata = _sanitize_entity(downtime_ent)
        inc.save()

    if event in ('payment.downtime.started', 'payment.downtime.scheduled', 'payment.downtime.resolved'):
        emit_unique_notification(
            NotificationType.GATEWAY_DOWNTIME,
            f"Razorpay Downtime {new_status.title()}{f' ({method})' if method else ''}",
            message,
            event_id=event_id,
            metadata={'incident_id': incident_id, 'status': new_status, 'category': 'DOWNTIME'},
        )
    return {'outcome': 'processed', 'entity_id': incident_id}


def _process_health(event, health_ent, event_id):
    is_volume = 'volume_decline' in event
    category = 'HEALTH_VOLUME' if is_volume else 'HEALTH_SUCCESS_RATE'
    label = 'Payment Volume Decline' if is_volume else 'Payment Success-Rate Decline'
    incident_id = str(health_ent.get('id') or f"hlth-{category.lower()}-{event_id}").strip()[:120]
    new_status = 'RESOLVED' if event.endswith('.resolved') else 'ACTIVE'
    severity = 'INFO' if new_status == 'RESOLVED' else 'WARNING'
    message = str(health_ent.get('description') or health_ent.get('message') or f"{label} alert ({event})")[:1000]
    resolved_at = timezone.now() if new_status == 'RESOLVED' else None

    inc, created = PaymentGatewayEvent.objects.select_for_update().get_or_create(
        incident_id=incident_id,
        defaults={
            'category': category,
            'event_type': event,
            'status': new_status,
            'severity': severity,
            'message': message,
            'started_at': timezone.now(),
            'resolved_at': resolved_at,
            'metadata': _sanitize_entity(health_ent),
        },
    )
    if not created:
        inc.status = new_status
        inc.event_type = event
        inc.severity = severity
        inc.message = message
        if resolved_at:
            inc.resolved_at = resolved_at
        inc.metadata = _sanitize_entity(health_ent)
        inc.save()

    if event.endswith('.created') or event.endswith('.resolved'):
        emit_unique_notification(
            NotificationType.GATEWAY_DOWNTIME,
            f"Razorpay Health {new_status.title()}: {label}",
            message,
            event_id=event_id,
            metadata={'incident_id': incident_id, 'status': new_status, 'category': category},
        )
    return {'outcome': 'processed', 'entity_id': incident_id}


def process_razorpay_event(wh_event, payload):
    """
    Executes business logic for a single locked RazorpayWebhookEvent inside a
    savepoint. Returns a dict: {'http_status': int, 'body': dict, 'outcome': str}.
    """
    from apps.orders.razorpay_views import (
        _get_order_amount_paise,
        _mark_order_paid,
        _upsert_razorpay_payment_txn,
    )

    event = str(wh_event.event_type or payload.get('event') or '').strip()
    event_id = wh_event.event_id
    payment_ent, order_ent, refund_ent, dispute_ent, downtime_ent, health_ent = _extract_entities(payload)
    rzp_order_id = str(payment_ent.get('order_id') or order_ent.get('id') or wh_event.razorpay_order_id or '')
    rzp_payment_id = str(payment_ent.get('id') or refund_ent.get('payment_id') or dispute_ent.get('payment_id') or wh_event.razorpay_payment_id or '')
    gw_currency = str(payment_ent.get('currency') or order_ent.get('currency') or 'INR').strip().upper()
    raw_gw_amount = payment_ent.get('amount')
    if raw_gw_amount is None and event == 'order.paid':
        raw_gw_amount = order_ent.get('amount_paid') or order_ent.get('amount')

    if event not in SUPPORTED_EVENTS:
        wh_event.status = 'IGNORED'
        wh_event.error_message = f"Unsupported/unenabled event type: {event}"
        wh_event.processed_at = timezone.now()
        wh_event.save(update_fields=['status', 'error_message', 'processed_at'])
        return {'http_status': 200, 'body': {'status': 'ignored', 'event': event}, 'outcome': 'ignored'}

    try:
        with transaction.atomic():
            entity_id = ''

            # A. Payment lifecycle
            if event in ('order.paid', 'payment.captured'):
                if not rzp_order_id:
                    wh_event.status = 'IGNORED'
                    wh_event.error_message = 'Missing Razorpay order_id in webhook payload.'
                    wh_event.processed_at = timezone.now()
                    wh_event.save(update_fields=['status', 'error_message', 'processed_at'])
                    return {'http_status': 200, 'body': {'status': 'ignored', 'reason': 'missing_order_id'}, 'outcome': 'ignored'}

                order = Order.objects.select_for_update().filter(razorpay_order_id=rzp_order_id).first()
                if not order:
                    record_security_alert(
                        'UNMATCHED_ORDER_ID',
                        f"Webhook {event} received for unmatched Razorpay order {rzp_order_id}.",
                        severity='MEDIUM',
                        rzp_order_id=rzp_order_id,
                        rzp_payment_id=rzp_payment_id,
                        event_id=event_id,
                        details={'event': event},
                    )
                else:
                    expected_paise = _get_order_amount_paise(order)
                    if gw_currency != 'INR':
                        record_security_alert(
                            'CURRENCY_MISMATCH',
                            f"Order {order.order_number}: expected INR, got {gw_currency}.",
                            severity='CRITICAL',
                            order=order,
                            rzp_order_id=rzp_order_id,
                            rzp_payment_id=rzp_payment_id,
                            event_id=event_id,
                            details={'expected': 'INR', 'received': gw_currency, 'event': event},
                        )
                        _upsert_razorpay_payment_txn(
                            order,
                            rzp_order_id=rzp_order_id,
                            rzp_payment_id=rzp_payment_id,
                            txn_status='FAILED',
                            gateway_status='currency_mismatch',
                            verification_status='FAILED',
                            failure_reason=f"Unexpected currency {gw_currency} (expected INR).",
                        )
                        wh_event.status = 'FAILED'
                        wh_event.error_message = f"Currency mismatch: {gw_currency}"
                        wh_event.save(update_fields=['status', 'error_message'])
                        return {'http_status': 400, 'body': {'error': 'Currency mismatch'}, 'outcome': 'failed'}

                    if raw_gw_amount is not None:
                        try:
                            gw_paise = int(raw_gw_amount)
                        except (TypeError, ValueError):
                            gw_paise = -1
                        if gw_paise != expected_paise:
                            record_security_alert(
                                'AMOUNT_MISMATCH',
                                f"Order {order.order_number}: expected {expected_paise} paise, got {raw_gw_amount} paise.",
                                severity='CRITICAL',
                                order=order,
                                rzp_order_id=rzp_order_id,
                                rzp_payment_id=rzp_payment_id,
                                event_id=event_id,
                                details={'expected_paise': expected_paise, 'received_paise': raw_gw_amount, 'event': event},
                            )
                            _upsert_razorpay_payment_txn(
                                order,
                                rzp_order_id=rzp_order_id,
                                rzp_payment_id=rzp_payment_id,
                                txn_status='FAILED',
                                gateway_status='amount_mismatch',
                                verification_status='FAILED',
                                failure_reason=f"Gateway amount ({raw_gw_amount}) does not match order total ({expected_paise}).",
                            )
                            wh_event.status = 'FAILED'
                            wh_event.error_message = f"Amount mismatch: expected {expected_paise}, got {raw_gw_amount}"
                            wh_event.save(update_fields=['status', 'error_message'])
                            return {'http_status': 400, 'body': {'error': 'Amount mismatch'}, 'outcome': 'failed'}

                    if rzp_payment_id:
                        # Detect duplicate payment ID attached to a different order
                        other_order = Order.objects.exclude(pk=order.pk).filter(razorpay_payment_id=rzp_payment_id).first()
                        if other_order:
                            record_security_alert(
                                'DUPLICATE_PAYMENT_ID',
                                f"Razorpay payment {rzp_payment_id} already linked to order {other_order.order_number}, received for {order.order_number}.",
                                severity='CRITICAL',
                                order=order,
                                rzp_order_id=rzp_order_id,
                                rzp_payment_id=rzp_payment_id,
                                event_id=event_id,
                            )
                        elif order.payment_status in ('PAID', 'CAPTURED') and order.razorpay_payment_id and order.razorpay_payment_id != rzp_payment_id:
                            record_security_alert(
                                'DUPLICATE_PAYMENT_ATTEMPT',
                                f"Order {order.order_number} already paid ({order.razorpay_payment_id}); second captured payment {rzp_payment_id} received.",
                                severity='HIGH',
                                order=order,
                                rzp_order_id=rzp_order_id,
                                rzp_payment_id=rzp_payment_id,
                                event_id=event_id,
                            )

                        was_newly_paid = _mark_order_paid(order, rzp_payment_id, gateway_status='captured')
                        entity_id = rzp_payment_id
                        if was_newly_paid:
                            logger.info("Order %s marked PAID via webhook %s (%s)", order.order_number or order.id, event_id, event)
                            emit_unique_notification(
                                NotificationType.PAYMENT_SUCCESS,
                                f"Payment Captured: Order {order.order_number or order.id}",
                                f"₹{order.total_amount} captured via Razorpay ({rzp_payment_id}).",
                                event_id=event_id,
                                related_order=order,
                                metadata={'razorpay_payment_id': rzp_payment_id, 'amount': str(order.total_amount)},
                            )

            elif event == 'payment.authorized':
                if rzp_order_id and rzp_payment_id:
                    order = Order.objects.select_for_update().filter(razorpay_order_id=rzp_order_id).first()
                    if order and order.payment_status not in ('PAID', 'CAPTURED', 'REFUNDED'):
                        order.razorpay_payment_id = rzp_payment_id
                        order.payment_status = 'AUTHORIZED'
                        order.save(update_fields=['razorpay_payment_id', 'payment_status'])
                        _upsert_razorpay_payment_txn(
                            order,
                            rzp_order_id=rzp_order_id,
                            rzp_payment_id=rzp_payment_id,
                            txn_status='AUTHORIZED',
                            gateway_status='authorized',
                            verification_status='VERIFIED',
                        )
                        entity_id = rzp_payment_id

            elif event == 'payment.failed':
                if rzp_order_id:
                    order = Order.objects.select_for_update().filter(razorpay_order_id=rzp_order_id).first()
                    if order:
                        if order.payment_status in ('PAID', 'CAPTURED', 'REFUNDED'):
                            record_security_alert(
                                'UNEXPECTED_STATUS_TRANSITION',
                                f"Received payment.failed for already-{order.payment_status} order {order.order_number}.",
                                severity='LOW',
                                order=order,
                                rzp_order_id=rzp_order_id,
                                rzp_payment_id=rzp_payment_id,
                                event_id=event_id,
                            )
                        else:
                            reason = (
                                payment_ent.get('error_description')
                                or payment_ent.get('error_reason')
                                or 'Payment failed at gateway.'
                            )
                            order.payment_status = 'FAILED'
                            order.save(update_fields=['payment_status'])
                            txn = _upsert_razorpay_payment_txn(
                                order,
                                rzp_order_id=rzp_order_id,
                                rzp_payment_id=rzp_payment_id,
                                txn_status='FAILED',
                                gateway_status='failed',
                                verification_status='FAILED',
                                failure_reason=reason,
                            )
                            entity_id = rzp_payment_id
                            emit_unique_notification(
                                NotificationType.PAYMENT_FAILED,
                                f"Payment Failed: Order {order.order_number or order.id}",
                                str(reason)[:250],
                                event_id=event_id,
                                related_order=order,
                                metadata={'razorpay_payment_id': rzp_payment_id, 'reason': str(reason)[:200]},
                            )
                            # Fraud threshold check for multiple failed attempts on same order
                            from apps.payments.models import RazorpayWebhookEvent
                            threshold = max(2, int(PaymentSettings.get_settings().max_failed_attempts_alert or 3))
                            fail_count = RazorpayWebhookEvent.objects.filter(
                                event_type='payment.failed',
                                razorpay_order_id=rzp_order_id,
                            ).count()
                            if fail_count >= threshold:
                                record_security_alert(
                                    'MULTIPLE_FAILED_ATTEMPTS',
                                    f"Order {order.order_number} has {fail_count} failed payment attempts (threshold {threshold}).",
                                    severity='MEDIUM',
                                    order=order,
                                    payment=txn,
                                    rzp_order_id=rzp_order_id,
                                    rzp_payment_id=rzp_payment_id,
                                    event_id=event_id,
                                    details={'failed_attempts': fail_count, 'threshold': threshold},
                                )

            # B. Refund lifecycle
            elif event in ('refund.created', 'refund.processed', 'refund.failed', 'refund.speed_changed'):
                refund_id = str(refund_ent.get('id') or '').strip()
                refund_amount_paise = int(refund_ent.get('amount') or 0)
                refund_amount = Decimal(refund_amount_paise) / Decimal('100')
                refund_speed = str(refund_ent.get('speed_processed') or refund_ent.get('speed') or refund_ent.get('speed_requested') or '')[:32]
                entity_id = refund_id
                txn = (
                    PaymentTransaction.objects.select_for_update()
                    .filter(razorpay_payment_id=rzp_payment_id)
                    .first()
                    if rzp_payment_id else None
                )
                if txn and refund_id:
                    rf_req = RefundRequest.objects.select_for_update().filter(refund_transaction_id=refund_id).first()
                    order = txn.order
                    total_paise = int(round(Decimal(str(txn.amount)) * 100))

                    if event == 'refund.created':
                        if not rf_req:
                            RefundRequest.objects.create(
                                payment=txn,
                                amount=refund_amount,
                                reason='Refund created at Razorpay gateway.',
                                status='PROCESSING',
                                refund_transaction_id=refund_id,
                                refund_speed=refund_speed,
                                requested_by='razorpay_webhook',
                            )
                        elif rf_req.status == 'PENDING':
                            rf_req.status = 'PROCESSING'
                            if refund_speed:
                                rf_req.refund_speed = refund_speed
                            rf_req.save(update_fields=['status', 'refund_speed'])

                    elif event == 'refund.speed_changed':
                        if rf_req:
                            rf_req.refund_speed = refund_speed
                            rf_req.save(update_fields=['refund_speed'])

                    elif event == 'refund.processed':
                        already_completed = bool(rf_req and rf_req.status == 'COMPLETED')
                        if not rf_req:
                            rf_req = RefundRequest.objects.create(
                                payment=txn,
                                amount=refund_amount,
                                reason='Refund processed via Razorpay webhook.',
                                status='COMPLETED',
                                refund_transaction_id=refund_id,
                                refund_speed=refund_speed,
                                requested_by='razorpay_webhook',
                                processed_at=timezone.now(),
                            )
                        elif not already_completed:
                            rf_req.status = 'COMPLETED'
                            rf_req.processed_at = timezone.now()
                            if refund_speed:
                                rf_req.refund_speed = refund_speed
                            rf_req.save(update_fields=['status', 'processed_at', 'refund_speed'])

                        if not already_completed and refund_amount_paise > 0:
                            current_refunded_paise = int(round(Decimal(str(txn.refunded_amount)) * 100))
                            new_refunded_paise = min(total_paise, current_refunded_paise + refund_amount_paise)
                            txn.refunded_amount = Decimal(new_refunded_paise) / Decimal('100')
                            txn.status = 'REFUNDED' if new_refunded_paise >= total_paise else 'PARTIALLY_REFUNDED'
                            txn.save(update_fields=['refunded_amount', 'status', 'updated_at'])
                            if order:
                                order.payment_status = txn.status
                                order.save(update_fields=['payment_status', 'updated_at'])
                            emit_unique_notification(
                                NotificationType.PAYMENT_REFUND,
                                f"Refund Completed: ₹{refund_amount:.2f}",
                                f"Refund {refund_id} processed for order {order.order_number if order else 'N/A'}.",
                                event_id=event_id,
                                related_order=order,
                                metadata={'refund_id': refund_id, 'amount': f"{refund_amount:.2f}", 'status': txn.status},
                            )

                    elif event == 'refund.failed':
                        if not rf_req:
                            RefundRequest.objects.create(
                                payment=txn,
                                amount=refund_amount,
                                reason='Refund failed at Razorpay gateway.',
                                status='FAILED',
                                refund_transaction_id=refund_id,
                                refund_speed=refund_speed,
                                requested_by='razorpay_webhook',
                                rejection_reason='Refund failed at Razorpay gateway.',
                            )
                        elif rf_req.status != 'COMPLETED':
                            rf_req.status = 'FAILED'
                            rf_req.rejection_reason = 'Refund failed at Razorpay gateway.'
                            rf_req.save(update_fields=['status', 'rejection_reason'])
                        emit_unique_notification(
                            NotificationType.PAYMENT_REFUND,
                            f"Refund Failed: {refund_id}",
                            f"Refund of ₹{refund_amount:.2f} failed at Razorpay for order {order.order_number if order else 'N/A'}.",
                            event_id=event_id,
                            related_order=order,
                            metadata={'refund_id': refund_id, 'status': 'FAILED'},
                        )

            # C. Payment disputes
            elif event.startswith('payment.dispute.'):
                res = _process_dispute(event, dispute_ent, event_id)
                entity_id = res.get('entity_id', '')

            # D. Gateway downtime
            elif event.startswith('payment.downtime.'):
                res = _process_downtime(event, downtime_ent, event_id)
                entity_id = res.get('entity_id', '')

            # E. Payment health monitoring
            elif event.startswith('health.'):
                res = _process_health(event, health_ent, event_id)
                entity_id = res.get('entity_id', '')

        wh_event.status = 'PROCESSED'
        wh_event.error_message = ''
        if entity_id:
            wh_event.gateway_entity_id = str(entity_id)[:120]
        if rzp_order_id and not wh_event.razorpay_order_id:
            wh_event.razorpay_order_id = rzp_order_id[:100]
        if rzp_payment_id and not wh_event.razorpay_payment_id:
            wh_event.razorpay_payment_id = rzp_payment_id[:100]
        wh_event.processed_at = timezone.now()
        wh_event.save(update_fields=['status', 'error_message', 'gateway_entity_id', 'razorpay_order_id', 'razorpay_payment_id', 'processed_at'])
        return {'http_status': 200, 'body': {'status': 'ok', 'event': event}, 'outcome': 'processed'}
    except Exception as exc:
        logger.exception("Error processing Razorpay webhook event %s", event_id)
        wh_event.status = 'FAILED'
        wh_event.error_message = str(exc)[:500]
        wh_event.save(update_fields=['status', 'error_message'])
        return {'http_status': 500, 'body': {'error': 'Webhook processing failed'}, 'outcome': 'failed'}
