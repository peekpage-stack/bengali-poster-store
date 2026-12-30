import hashlib
import hmac
import json
import logging
import uuid
from decimal import Decimal, InvalidOperation

import razorpay
from django.conf import settings
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.db.models import Count, Q, Sum
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from rest_framework import status
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from apps.admin_auth.permissions import IsMongoDBAdminAuthenticated
from apps.payments.models import (
    PaymentSettings,
    PaymentTransaction,
    RazorpayWebhookEvent,
    RefundRequest,
)
from .models import Order

logger = logging.getLogger(__name__)


def _has_razorpay_keys():
    return bool(
        (getattr(settings, "RAZORPAY_KEY_ID", "") or "").strip()
        and (getattr(settings, "RAZORPAY_KEY_SECRET", "") or "").strip()
    )


def get_razorpay_client():
    key_id = (getattr(settings, "RAZORPAY_KEY_ID", "") or "").strip()
    key_secret = (getattr(settings, "RAZORPAY_KEY_SECRET", "") or "").strip()
    if not key_id or not key_secret:
        raise RuntimeError("Razorpay API credentials are not configured.")
    return razorpay.Client(auth=(key_id, key_secret))


def _get_order_amount_paise(order):
    """Converts PostgreSQL Order.total_amount (INR) to integer paise."""
    amount = Decimal(str(order.total_amount))
    return int(round(amount * 100))


def _upsert_razorpay_payment_txn(
    order,
    *,
    rzp_order_id="",
    rzp_payment_id="",
    txn_status="CREATED",
    gateway_status="",
    verification_status="UNVERIFIED",
    failure_reason="",
    paid_at=None,
    gateway_response=None,
):
    """Safely creates or updates the single Razorpay PaymentTransaction for an order."""
    txn = None
    if rzp_payment_id:
        txn = PaymentTransaction.objects.filter(razorpay_payment_id=rzp_payment_id).first()
    if not txn and rzp_order_id:
        txn = PaymentTransaction.objects.filter(razorpay_order_id=rzp_order_id).first()
    if not txn:
        txn = (
            PaymentTransaction.objects.filter(order=order, payment_gateway="RAZORPAY")
            .order_by("-created_at")
            .first()
        )

    txn_ref = rzp_payment_id or rzp_order_id or f"RZP-{order.order_number or order.id}"

    if not txn:
        txn = PaymentTransaction.objects.create(
            order=order,
            transaction_id=txn_ref[:100],
            payment_method="RAZORPAY",
            payment_gateway="RAZORPAY",
            razorpay_order_id=rzp_order_id or order.razorpay_order_id or "",
            razorpay_payment_id=rzp_payment_id or "",
            amount=order.total_amount,
            currency="INR",
            status=txn_status,
            gateway_status=gateway_status,
            verification_status=verification_status,
            failure_reason=(failure_reason or "")[:1000],
            paid_at=paid_at,
            gateway_response=gateway_response if isinstance(gateway_response, dict) else {},
        )
        return txn

    if rzp_order_id:
        txn.razorpay_order_id = rzp_order_id
    if rzp_payment_id:
        txn.razorpay_payment_id = rzp_payment_id
        # Keep unique transaction_id aligned with real Razorpay payment ID if not colliding
        if not PaymentTransaction.objects.exclude(pk=txn.pk).filter(transaction_id=rzp_payment_id).exists():
            txn.transaction_id = rzp_payment_id[:100]
    txn.payment_gateway = "RAZORPAY"
    txn.status = txn_status
    if gateway_status:
        txn.gateway_status = gateway_status
    if verification_status:
        txn.verification_status = verification_status
    if failure_reason:
        txn.failure_reason = str(failure_reason)[:1000]
    if paid_at and not txn.paid_at:
        txn.paid_at = paid_at
    if isinstance(gateway_response, dict) and gateway_response:
        merged = dict(txn.gateway_response or {})
        merged.update(gateway_response)
        txn.gateway_response = merged
    txn.save()
    return txn


def _mark_order_paid(order, payment_id, signature=None, gateway_status="captured"):
    """
    Marks the order PAID idempotently and synchronizes the PaymentTransaction row.
    """
    already_paid = order.payment_status in ("PAID", "CAPTURED")
    now = timezone.now()

    if not already_paid:
        order.razorpay_payment_id = payment_id
        if signature:
            order.razorpay_signature = signature
        order.payment_status = "PAID"
        order.payment_method = "RAZORPAY"

        update_fields = ["razorpay_payment_id", "payment_status", "payment_method"]
        if signature:
            update_fields.append("razorpay_signature")
        order.save(update_fields=update_fields)

    _upsert_razorpay_payment_txn(
        order,
        rzp_order_id=order.razorpay_order_id or "",
        rzp_payment_id=order.razorpay_payment_id or payment_id,
        txn_status="CAPTURED",
        gateway_status=gateway_status or "captured",
        verification_status="VERIFIED",
        paid_at=now,
    )
    return not already_paid


@api_view(["GET"])
@authentication_classes([])
@permission_classes([AllowAny])
def public_payment_configuration(request):
    """
    GET /api/payments/configuration/
    Public read-only endpoint returning active payment methods. Never exposes secrets.
    """
    cfg = PaymentSettings.get_settings()
    return Response(
        {
            "cod_enabled": bool(cfg.cod_enabled),
            "prepaid_enabled": bool(cfg.prepaid_enabled),
            "razorpay_configured": _has_razorpay_keys(),
            "currency": "INR",
        },
        status=status.HTTP_200_OK,
    )


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def create_razorpay_order(request):
    """
    POST /api/payments/razorpay/create-order/
    Body: { "order_id": <db order id> }
    """
    cfg = PaymentSettings.get_settings()
    if not cfg.prepaid_enabled:
        return Response(
            {"error": "Online prepaid payments are currently disabled by the store administrator."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    if not _has_razorpay_keys():
        return Response(
            {"error": "Razorpay is not configured on the server."},
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )

    order_id = request.data.get("order_id")
    if not order_id:
        return Response(
            {"error": "order_id is required"},
            status=status.HTTP_400_BAD_REQUEST,
        )

    try:
        order = Order.objects.get(id=order_id, user=request.user)
    except Order.DoesNotExist:
        return Response(
            {"error": "Order not found"},
            status=status.HTTP_404_NOT_FOUND,
        )

    if order.payment_status in ("PAID", "CAPTURED"):
        return Response(
            {"error": "Order is already paid"},
            status=status.HTTP_400_BAD_REQUEST,
        )

    amount_paise = _get_order_amount_paise(order)
    if amount_paise <= 0:
        return Response(
            {"error": "Invalid order amount"},
            status=status.HTTP_400_BAD_REQUEST,
        )

    # Reuse an existing eligible pending Razorpay order for the same amount to avoid duplicates
    existing_rzp_id = (order.razorpay_order_id or "").strip()
    if existing_rzp_id and order.payment_status in ("PENDING", "FAILED"):
        existing_txn = (
            PaymentTransaction.objects.filter(
                order=order,
                razorpay_order_id=existing_rzp_id,
                payment_gateway="RAZORPAY",
            )
            .order_by("-created_at")
            .first()
        )
        if existing_txn and int(round(Decimal(str(existing_txn.amount)) * 100)) == amount_paise:
            if existing_txn.status in ("CREATED", "PENDING", "FAILED"):
                return Response(
                    {
                        "key": settings.RAZORPAY_KEY_ID,
                        "razorpay_order_id": existing_rzp_id,
                        "amount": amount_paise,
                        "currency": "INR",
                        "order_number": order.order_number,
                        "reused": True,
                    },
                    status=status.HTTP_200_OK,
                )

    try:
        client = get_razorpay_client()
        rzp_order = client.order.create(
            {
                "amount": amount_paise,
                "currency": "INR",
                "receipt": str(order.order_number)[:40],
                "notes": {
                    "db_order_id": str(order.id),
                    "order_number": str(order.order_number),
                },
            }
        )
    except Exception:
        error_ref = uuid.uuid4().hex[:10].upper()
        logger.exception("Razorpay order creation failed [ref=%s] for order %s", error_ref, order.id)
        return Response(
            {
                "error": "Unable to initialize online payment right now. Please try again.",
                "error_ref": error_ref,
            },
            status=status.HTTP_502_BAD_GATEWAY,
        )

    order.razorpay_order_id = rzp_order["id"]
    order.payment_method = "RAZORPAY"
    order.save(update_fields=["razorpay_order_id", "payment_method"])

    _upsert_razorpay_payment_txn(
        order,
        rzp_order_id=rzp_order["id"],
        txn_status="CREATED",
        gateway_status=rzp_order.get("status", "created"),
        verification_status="UNVERIFIED",
        gateway_response={"razorpay_order_status": rzp_order.get("status", "created")},
    )

    return Response(
        {
            "key": settings.RAZORPAY_KEY_ID,
            "razorpay_order_id": rzp_order["id"],
            "amount": rzp_order["amount"],
            "currency": rzp_order["currency"],
            "order_number": order.order_number,
        },
        status=status.HTTP_200_OK,
    )


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def verify_razorpay_payment(request):
    """
    POST /api/payments/razorpay/verify/
    Body: {
        "order_id": <db order id>,
        "razorpay_payment_id": "pay_...",
        "razorpay_signature": "..."
    }
    """
    if not _has_razorpay_keys():
        return Response(
            {"error": "Razorpay is not configured on the server."},
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )

    order_id = request.data.get("order_id")
    razorpay_payment_id = request.data.get("razorpay_payment_id")
    razorpay_signature = request.data.get("razorpay_signature")

    if not all([order_id, razorpay_payment_id, razorpay_signature]):
        return Response(
            {"error": "order_id, razorpay_payment_id, and razorpay_signature are required"},
            status=status.HTTP_400_BAD_REQUEST,
        )

    client = get_razorpay_client()

    try:
        with transaction.atomic():
            order = Order.objects.select_for_update().get(id=order_id, user=request.user)

            if order.payment_status in ("PAID", "CAPTURED"):
                return Response(
                    {"status": "already_paid", "order_number": order.order_number},
                    status=status.HTTP_200_OK,
                )

            if not order.razorpay_order_id:
                return Response(
                    {"error": "No Razorpay order found for this order"},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            # Always use razorpay_order_id from PostgreSQL, never from the browser
            client.utility.verify_payment_signature(
                {
                    "razorpay_order_id": order.razorpay_order_id,
                    "razorpay_payment_id": razorpay_payment_id,
                    "razorpay_signature": razorpay_signature,
                }
            )

            # Check capture status from Razorpay API when returned as a dict
            # (never treat an 'authorized'-only payment as captured/paid)
            gw_status = "captured"
            gw_amount = None
            try:
                fetched = client.payment.fetch(razorpay_payment_id)
                if isinstance(fetched, dict):
                    gw_status = str(fetched.get("status") or "captured").lower()
                    gw_amount = fetched.get("amount")
            except Exception:
                # If payment.fetch is unavailable, rely on verified signature and webhook reconciliation
                pass

            expected_paise = _get_order_amount_paise(order)
            if isinstance(gw_amount, (int, float)) and int(gw_amount) != expected_paise:
                _upsert_razorpay_payment_txn(
                    order,
                    rzp_order_id=order.razorpay_order_id,
                    rzp_payment_id=razorpay_payment_id,
                    txn_status="FAILED",
                    gateway_status="amount_mismatch",
                    verification_status="FAILED",
                    failure_reason="Gateway payment amount does not match server order total.",
                )
                return Response(
                    {"error": "Payment amount mismatch detected. Order was not marked paid."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            if gw_status == "authorized":
                order.razorpay_payment_id = razorpay_payment_id
                order.razorpay_signature = razorpay_signature
                order.payment_status = "AUTHORIZED"
                order.save(update_fields=["razorpay_payment_id", "razorpay_signature", "payment_status"])
                _upsert_razorpay_payment_txn(
                    order,
                    rzp_order_id=order.razorpay_order_id,
                    rzp_payment_id=razorpay_payment_id,
                    txn_status="AUTHORIZED",
                    gateway_status="authorized",
                    verification_status="VERIFIED",
                )
                return Response(
                    {
                        "status": "authorized",
                        "message": "Payment is authorized and awaiting capture confirmation.",
                        "order_number": order.order_number,
                    },
                    status=status.HTTP_200_OK,
                )

            _mark_order_paid(order, razorpay_payment_id, razorpay_signature, gateway_status=gw_status)

    except Order.DoesNotExist:
        return Response(
            {"error": "Order not found"},
            status=status.HTTP_404_NOT_FOUND,
        )
    except razorpay.errors.SignatureVerificationError:
        logger.warning("Invalid Razorpay signature for order %s", order_id)
        return Response(
            {"error": "Payment signature verification failed"},
            status=status.HTTP_400_BAD_REQUEST,
        )

    return Response(
        {"status": "paid", "order_number": order.order_number},
        status=status.HTTP_200_OK,
    )


@csrf_exempt
def razorpay_webhook(request):
    """
    POST /api/payments/razorpay/webhook/
    Verifies HMAC SHA256 signature against exact raw body, records sanitized
    webhook metadata for idempotent retries, and dispatches all enabled
    payment/refund/dispute/downtime/health events via process_razorpay_event.
    """
    from apps.payments.services.webhook_processor import (
        process_razorpay_event,
        record_security_alert,
        sanitize_webhook_payload,
    )

    if request.method != "POST":
        return JsonResponse({"error": "Method not allowed"}, status=405)

    webhook_secret = (getattr(settings, "RAZORPAY_WEBHOOK_SECRET", "") or "").strip()
    if not webhook_secret:
        logger.error("RAZORPAY_WEBHOOK_SECRET is missing or empty; rejecting webhook safely.")
        return JsonResponse(
            {"error": "Razorpay webhook secret is not configured on the server."},
            status=503,
        )

    signature = (request.headers.get("X-Razorpay-Signature") or "").strip()
    if not signature:
        return JsonResponse({"error": "Missing X-Razorpay-Signature header"}, status=400)

    raw_bytes = request.body or b""
    try:
        raw_body = raw_bytes.decode("utf-8")
    except UnicodeDecodeError:
        return JsonResponse({"error": "Invalid UTF-8 body"}, status=400)

    try:
        if _has_razorpay_keys():
            client = get_razorpay_client()
            client.utility.verify_webhook_signature(
                raw_body,
                signature,
                webhook_secret,
            )
        else:
            expected_signature = hmac.new(
                webhook_secret.encode("utf-8"),
                raw_bytes,
                hashlib.sha256,
            ).hexdigest()
            if not hmac.compare_digest(expected_signature, signature):
                raise razorpay.errors.SignatureVerificationError("Invalid webhook signature")
    except razorpay.errors.SignatureVerificationError:
        logger.warning("Invalid Razorpay webhook signature")
        sig_hash = hashlib.sha256(raw_bytes).hexdigest()[:24]
        record_security_alert(
            "INVALID_WEBHOOK_SIGNATURE",
            "Rejected Razorpay webhook due to invalid HMAC SHA256 signature.",
            severity="CRITICAL",
            event_id=f"invalid-sig-{sig_hash}",
            details={"signature_present": True},
        )
        return JsonResponse({"error": "Invalid webhook signature"}, status=400)
    except Exception:
        logger.exception("Razorpay webhook signature verification error")
        return JsonResponse({"error": "Unable to verify webhook signature"}, status=400)

    try:
        payload = json.loads(raw_body)
    except json.JSONDecodeError:
        return JsonResponse({"error": "Invalid JSON"}, status=400)

    if not isinstance(payload, dict):
        return JsonResponse({"error": "Invalid webhook payload structure"}, status=400)

    event = str(payload.get("event") or "").strip()
    inner = payload.get("payload", {}) if isinstance(payload.get("payload"), dict) else {}
    payment_entity = (inner.get("payment") or {}).get("entity") or {}
    order_entity = (inner.get("order") or {}).get("entity") or {}
    refund_entity = (inner.get("refund") or {}).get("entity") or {}
    dispute_entity = (inner.get("dispute") or {}).get("entity") or {}
    rzp_order_id = str(payment_entity.get("order_id") or order_entity.get("id") or "")
    rzp_payment_id = str(
        payment_entity.get("id")
        or refund_entity.get("payment_id")
        or dispute_entity.get("payment_id")
        or ""
    )
    sanitized = sanitize_webhook_payload(payload)

    event_id = (request.headers.get("X-Razorpay-Event-Id") or "").strip()
    if not event_id:
        event_id = "sha256-" + hashlib.sha256(raw_bytes).hexdigest()[:48]

    try:
        with transaction.atomic():
            wh_event, created = RazorpayWebhookEvent.objects.select_for_update().get_or_create(
                event_id=event_id[:120],
                defaults={
                    "event_type": event[:80],
                    "razorpay_order_id": rzp_order_id[:100],
                    "razorpay_payment_id": rzp_payment_id[:100],
                    "payload_snapshot": sanitized,
                    "status": "PROCESSING",
                },
            )
            if not created and wh_event.status == "PROCESSED":
                return JsonResponse({"status": "duplicate_ignored"}, status=200)
            if not created and not wh_event.payload_snapshot and sanitized:
                wh_event.payload_snapshot = sanitized
                wh_event.save(update_fields=["payload_snapshot"])

            result = process_razorpay_event(wh_event, payload)
    except IntegrityError:
        # Concurrent duplicate delivery won the UNIQUE(event_id) race safely
        return JsonResponse({"status": "duplicate_ignored"}, status=200)

    return JsonResponse(result["body"], status=result["http_status"])


@api_view(["POST"])
@authentication_classes([])
@permission_classes([IsMongoDBAdminAuthenticated])
def admin_razorpay_refund(request):
    """
    POST /api/admin-portal/payments/refund/
    Admin-only Razorpay refund endpoint.
    Body: { "order_id": <db order id>, "amount": <optional INR partial amount> }
    """
    if not _has_razorpay_keys():
        return Response(
            {"error": "Razorpay is not configured on the server."},
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )

    order_id = request.data.get("order_id")
    if not order_id:
        return Response(
            {"error": "order_id is required."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    raw_amount = request.data.get("amount")

    with transaction.atomic():
        try:
            order = Order.objects.select_for_update().get(id=order_id)
        except Order.DoesNotExist:
            return Response(
                {"error": "Order not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        if order.payment_status == "REFUNDED":
            return Response(
                {"error": "Order is already refunded.", "status": "already_refunded"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if order.payment_status not in ("PAID", "CAPTURED", "PARTIALLY_REFUNDED"):
            return Response(
                {"error": f"Cannot refund order with payment status '{order.payment_status}'."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        payment_id = (order.razorpay_payment_id or "").strip()
        if not payment_id:
            return Response(
                {"error": "No Razorpay payment ID recorded for this order."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        txn = PaymentTransaction.objects.select_for_update().filter(order=order, razorpay_payment_id=payment_id).first()
        max_paise = _get_order_amount_paise(order)
        already_refunded_paise = int(round(Decimal(str(txn.refunded_amount)) * 100)) if txn else 0
        inflight_paise = 0
        if txn:
            inflight_dec = (
                RefundRequest.objects.filter(payment=txn, status="PROCESSING")
                .aggregate(total=Sum("amount"))["total"]
                or Decimal("0.00")
            )
            inflight_paise = int(round(Decimal(str(inflight_dec)) * 100))
        remaining_paise = max(0, max_paise - already_refunded_paise - inflight_paise)

        if raw_amount is None or str(raw_amount).strip() == "":
            amount_paise = remaining_paise
        else:
            try:
                dec_amount = Decimal(str(raw_amount))
                amount_paise = int(round(dec_amount * 100))
            except (InvalidOperation, ValueError, TypeError):
                return Response(
                    {"error": "Invalid refund amount."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        if amount_paise <= 0 or amount_paise > remaining_paise:
            return Response(
                {
                    "error": f"Refund amount must be positive and cannot exceed remaining refundable balance of ₹{Decimal(remaining_paise) / Decimal('100'):.2f}."
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            client = get_razorpay_client()
            rzp_refund = client.payment.refund(payment_id, {"amount": amount_paise})
        except Exception as exc:
            logger.exception("Razorpay refund failed for order %s", order.id)
            return Response(
                {"error": f"Unable to process Razorpay refund: {str(exc)}"},
                status=status.HTTP_502_BAD_GATEWAY,
            )

        refund_id = str(rzp_refund.get("id") or "")
        gw_refund_status = str(rzp_refund.get("status") or "pending").strip().lower()
        refund_dec = Decimal(amount_paise) / Decimal("100")

        if gw_refund_status == "processed":
            total_refunded_paise = min(max_paise, already_refunded_paise + amount_paise)
            new_status = "REFUNDED" if total_refunded_paise >= max_paise else "PARTIALLY_REFUNDED"
            order.payment_status = new_status
            order.save(update_fields=["payment_status", "updated_at"])
            if txn:
                txn.refunded_amount = Decimal(total_refunded_paise) / Decimal("100")
                txn.status = new_status
                txn.save(update_fields=["refunded_amount", "status", "updated_at"])
                RefundRequest.objects.get_or_create(
                    refund_transaction_id=refund_id,
                    defaults={
                        "payment": txn,
                        "amount": refund_dec,
                        "reason": "Admin Razorpay refund.",
                        "status": "COMPLETED",
                        "requested_by": request.admin_user.get("username", "admin") if getattr(request, "admin_user", None) else "admin",
                        "processed_at": timezone.now(),
                    },
                )
        else:
            new_status = order.payment_status
            if txn and refund_id:
                RefundRequest.objects.get_or_create(
                    refund_transaction_id=refund_id,
                    defaults={
                        "payment": txn,
                        "amount": refund_dec,
                        "reason": "Admin Razorpay refund (awaiting webhook confirmation).",
                        "status": "PROCESSING",
                        "requested_by": request.admin_user.get("username", "admin") if getattr(request, "admin_user", None) else "admin",
                    },
                )

    return Response(
        {
            "success": True,
            "refund_id": refund_id,
            "refund_status": "COMPLETED" if gw_refund_status == "processed" else "PROCESSING",
            "gateway_status": gw_refund_status,
            "order_id": order.id,
            "order_number": order.order_number,
            "amount_paise": amount_paise,
            "remaining_paise": max(0, remaining_paise - amount_paise),
            "payment_status": new_status,
        },
        status=status.HTTP_200_OK,
    )


def _serialize_customer_payment(txn, include_order_details=False):
    order = txn.order
    can_retry = (
        txn.payment_method != "COD"
        and order.payment_status in ("PENDING", "FAILED")
        and order.status not in ("CANCELLED", "REFUNDED")
    )
    refunds = list(txn.refund_requests.all()) if hasattr(txn, "_prefetched_objects_cache") and "refund_requests" in txn._prefetched_objects_cache else []
    latest_refund = refunds[0] if refunds else None
    payload = {
        "id": txn.id,
        "order_id": order.id,
        "order_number": order.order_number or f"PP-{order.id}",
        "order_status": order.status,
        "transaction_id": txn.transaction_id,
        "razorpay_order_id": txn.razorpay_order_id or order.razorpay_order_id or "",
        "razorpay_payment_id": txn.razorpay_payment_id or order.razorpay_payment_id or "",
        "payment_method": txn.payment_method,
        "payment_gateway": txn.payment_gateway or ("RAZORPAY" if txn.payment_method != "COD" else "COD"),
        "amount": f"{txn.amount:.2f}",
        "currency": txn.currency or "INR",
        "status": txn.status,
        "order_payment_status": order.payment_status,
        "verification_status": txn.verification_status,
        "refunded_amount": f"{txn.refunded_amount:.2f}",
        "failure_reason": txn.failure_reason or "",
        "can_retry": can_retry,
        "paid_at": txn.paid_at.isoformat() if txn.paid_at else None,
        "cod_collected_at": txn.cod_collected_at.isoformat() if txn.cod_collected_at else None,
        "created_at": txn.created_at.isoformat() if txn.created_at else None,
        "updated_at": txn.updated_at.isoformat() if txn.updated_at else None,
        "refund_info": (
            {
                "status": latest_refund.status,
                "amount": f"{latest_refund.amount:.2f}",
                "reference": latest_refund.refund_transaction_id or f"REF-{latest_refund.id}",
                "reason": latest_refund.reason,
                "processed_at": latest_refund.processed_at.isoformat() if latest_refund.processed_at else None,
            }
            if latest_refund else None
        ),
    }
    if include_order_details:
        items_qs = order.items.all()
        items_data = [
            {
                "id": it.id,
                "title": it.poster_title or (it.poster.title if it.poster_id and it.poster else "Poster"),
                "quantity": it.quantity,
                "size": it.size,
                "is_framed": it.is_framed,
                "frame_type": it.frame_type,
                "price": f"{it.price:.2f}",
                "total_price": f"{(it.total_price if it.total_price is not None else it.price * it.quantity):.2f}",
            }
            for it in items_qs
        ]
        subtotal = sum((Decimal(it["total_price"]) for it in items_data), Decimal("0.00"))
        payload["order_details"] = {
            "customer_name": order.full_name,
            "phone": order.phone,
            "shipping_charge": f"{order.shipping_charge:.2f}",
            "discount_amount": f"{order.discount_amount:.2f}",
            "coupon_code": order.coupon_code or "",
            "subtotal": f"{subtotal:.2f}",
            "total_amount": f"{order.total_amount:.2f}",
            "created_at": order.created_at.isoformat() if order.created_at else None,
            "items": items_data,
        }
    return payload


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def customer_payment_history(request):
    """
    GET /api/orders/payments/
    Paginated, filterable, owner-scoped payment history with single-query KPI summary.
    """
    base_qs = (
        PaymentTransaction.objects.select_related("order")
        .prefetch_related("refund_requests", "order__items__poster")
        .filter(order__user=request.user)
    )

    # Single-query conditional aggregate KPIs (unpaid COD is NEVER counted as paid!)
    paid_filter = Q(status__in=["CAPTURED", "SUCCESS", "COLLECTED"])
    pending_filter = Q(status__in=["PENDING", "CREATED", "AUTHORIZED"])
    failed_filter = Q(status__in=["FAILED", "CANCELLED"])
    refunded_filter = Q(status__in=["REFUNDED", "PARTIALLY_REFUNDED"]) | Q(refunded_amount__gt=0)

    agg = base_qs.aggregate(
        total_count=Count("id"),
        paid_count=Count("id", filter=paid_filter),
        pending_count=Count("id", filter=pending_filter),
        failed_count=Count("id", filter=failed_filter),
        refunded_count=Count("id", filter=refunded_filter),
        total_paid_amount=Sum("amount", filter=paid_filter),
        total_refunded_amount=Sum("refunded_amount"),
    )
    summary = {
        "total_payments": agg["total_count"] or 0,
        "successful_payments": agg["paid_count"] or 0,
        "pending_payments": agg["pending_count"] or 0,
        "failed_payments": agg["failed_count"] or 0,
        "refunded_payments": agg["refunded_count"] or 0,
        "total_amount_paid": float(agg["total_paid_amount"] or 0),
        "total_refunded": float(agg["total_refunded_amount"] or 0),
    }

    qs = base_qs
    status_filter = (request.query_params.get("status") or "").strip().upper()
    if status_filter and status_filter != "ALL":
        if status_filter == "SUCCESSFUL":
            qs = qs.filter(paid_filter)
        elif status_filter == "PENDING":
            qs = qs.filter(pending_filter)
        elif status_filter == "FAILED":
            qs = qs.filter(failed_filter)
        elif status_filter == "REFUNDED":
            qs = qs.filter(refunded_filter)
        else:
            qs = qs.filter(status=status_filter)

    method_filter = (request.query_params.get("method") or "").strip().upper()
    if method_filter and method_filter != "ALL":
        if method_filter == "COD":
            qs = qs.filter(payment_method="COD")
        elif method_filter in ("RAZORPAY", "PREPAID"):
            qs = qs.exclude(payment_method="COD")

    search = (request.query_params.get("search") or "").strip()
    if search:
        qs = qs.filter(
            Q(order__order_number__icontains=search)
            | Q(transaction_id__icontains=search)
            | Q(razorpay_payment_id__icontains=search)
            | Q(razorpay_order_id__icontains=search)
        )

    date_from = (request.query_params.get("date_from") or "").strip()
    if date_from:
        qs = qs.filter(created_at__date__gte=date_from)
    date_to = (request.query_params.get("date_to") or "").strip()
    if date_to:
        qs = qs.filter(created_at__date__lte=date_to)

    ordering = (request.query_params.get("ordering") or "newest").strip().lower()
    order_map = {
        "newest": "-created_at",
        "oldest": "created_at",
        "amount_desc": "-amount",
        "amount_asc": "amount",
    }
    qs = qs.order_by(order_map.get(ordering, "-created_at"), "-id")

    try:
        page_num = max(1, int(request.query_params.get("page", 1)))
    except (TypeError, ValueError):
        page_num = 1
    try:
        page_size = min(50, max(1, int(request.query_params.get("page_size", 10))))
    except (TypeError, ValueError):
        page_size = 10

    paginator = Paginator(qs, page_size)
    page_obj = paginator.get_page(page_num)

    return Response(
        {
            "summary": summary,
            "count": paginator.count,
            "page": page_obj.number,
            "total_pages": paginator.num_pages,
            "results": [_serialize_customer_payment(t, include_order_details=True) for t in page_obj.object_list],
        },
        status=status.HTTP_200_OK,
    )


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def customer_payment_detail(request, pk):
    """
    GET /api/orders/payments/<id>/
    Strictly owner-scoped; returns 404 for another customer's payment.
    """
    txn = (
        PaymentTransaction.objects.select_related("order")
        .prefetch_related("refund_requests", "order__items__poster")
        .filter(pk=pk, order__user=request.user)
        .first()
    )
    if not txn:
        return Response({"error": "Payment record not found."}, status=status.HTTP_404_NOT_FOUND)
    return Response(_serialize_customer_payment(txn, include_order_details=True), status=status.HTTP_200_OK)
