"""
Orders Admin Portal Views
-------------------------
Dedicated admin-only endpoints served under /api/admin-portal/orders/.
These views complement the existing /api/orders/admin/* endpoints and add:

  • Richer list filtering (date range, city, customer e-mail)
  • Dedicated status-only PATCH (simpler payload for the admin panel status widget)
  • Dedicated courier/AWB PATCH (update shipment details without touching status)
  • Dedicated cancellation endpoint (POST .../cancel/) with undo window
  • Status history sub-resource
  • Customer-order sub-resource (all orders belonging to one customer)

All views require IsMongoDBAdminAuthenticated and emit MongoDB audit logs.
"""

import csv
from datetime import datetime, timezone as dt_timezone
from io import StringIO

from django.db.models import Q
from django.http import HttpResponse
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from rest_framework import generics, status
from rest_framework.exceptions import ValidationError
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import (
    Order,
    OrderStatusHistory,
    OrderShippingAddressSnapshot,
    OrderAddressChangeHistory,
    ReturnRequest,
)
from .serializers import (
    AdminOrderDeliveryUpdateSerializer,
    AdminOrderDetailSerializer,
    AdminOrderListSerializer,
    AdminOrderStatusHistorySerializer,
    AdminOrderShippingAddressUpdateSerializer,
    OrderAddressChangeHistorySerializer,
    ReturnRequestSerializer,
    ReturnRequestReviewSerializer,
)
from .services.audit import write_order_audit
from .services.deletion import (
    OrderDeletionConflict,
    OrderDeletionExpired,
    cancel_order_deletion,
    finalize_expired_order_deletions,
    schedule_order_deletion,
    serialize_pending_deletion,
)
from .services.fulfillment import FulfillmentError, update_order_fulfillment
from .services.documents import (
    get_invoice_data,
    render_invoice_html,
    get_packing_slip_data,
    render_packing_slip_html,
)
from apps.admin_auth.permissions import IsMongoDBAdminAuthenticated


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _log_order_action(*, admin_username, order, action, previous_status, changed_fields, client_ip):
    """Thin wrapper around write_order_audit that swallows failures gracefully."""
    return write_order_audit(
        admin_username=admin_username,
        order_id=order.pk,
        action=action,
        previous_status=previous_status,
        new_status=order.status,
        changed_fields=changed_fields,
        client_ip=client_ip,
    )


def _audit_action_label(result):
    if result['cancelled']:
        return 'ORDER_CANCELLED'
    if result['status_changed']:
        return 'ORDER_STATUS_UPDATED'
    return 'ORDER_DELIVERY_DETAILS_UPDATED'


# ---------------------------------------------------------------------------
# Pagination
# ---------------------------------------------------------------------------

class AdminPortalOrderPagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = 'page_size'
    max_page_size = 100


# ---------------------------------------------------------------------------
# List + search
# ---------------------------------------------------------------------------

@method_decorator(never_cache, name='dispatch')
class AdminPortalOrderListView(generics.ListAPIView):
    """
    GET /api/admin-portal/orders/

    Query parameters
    ----------------
    status          – e.g. PENDING, SHIPPED, CANCELLED
    search          – searches id, name, e-mail, phone, tracking number, city
    city            – exact case-insensitive city filter
    date_from       – ISO-8601 date string (inclusive, UTC)
    date_to         – ISO-8601 date string (inclusive, UTC)
    ordering        – 'created_at' or '-created_at' (default: -created_at)
    has_tracking    – 'true' / 'false' – filter orders with/without AWB
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]
    serializer_class = AdminOrderListSerializer
    pagination_class = AdminPortalOrderPagination

    def get_queryset(self):
        finalize_expired_order_deletions()
        qs = (
            Order.objects.select_related('user')
            .prefetch_related('items__poster')
            .order_by('-created_at', '-pk')
        )

        # -- soft deletion filter --
        include_deleted = self.request.query_params.get('include_deleted', 'false').strip().lower() == 'true'
        deleted_only = self.request.query_params.get('deleted_only', 'false').strip().lower() == 'true'
        if deleted_only:
            qs = qs.filter(is_deleted=True)
        elif not include_deleted:
            qs = qs.filter(is_deleted=False, deletion_scheduled_for__isnull=True)

        # -- status filter --
        status_filter = self.request.query_params.get('status', '').strip().upper()
        if status_filter:
            allowed = {c[0] for c in Order.STATUS_CHOICES}
            if status_filter not in allowed:
                raise ValidationError({'status': f"Invalid status. Choices: {', '.join(sorted(allowed))}"})
            qs = qs.filter(status=status_filter)

        # -- payment status filter --
        payment_status_filter = self.request.query_params.get('payment_status', '').strip().upper()
        if payment_status_filter:
            allowed_payments = {c[0] for c in Order.PAYMENT_STATUS_CHOICES}
            if payment_status_filter not in allowed_payments:
                raise ValidationError({'payment_status': f"Invalid payment status. Choices: {', '.join(sorted(allowed_payments))}"})
            qs = qs.filter(payment_status=payment_status_filter)

        # -- search --
        search = self.request.query_params.get('search', '').strip()
        if search.startswith('#'):
            search = search[1:]
        if len(search) > 100:
            raise ValidationError({'search': 'Search term must be 100 characters or fewer.'})
        if search:
            q = (
                Q(full_name__icontains=search)
                | Q(user__full_name__icontains=search)
                | Q(user__email__icontains=search)
                | Q(phone__icontains=search)
                | Q(tracking_number__icontains=search)
                | Q(city__icontains=search)
                | Q(courier_name__icontains=search)
            )
            if search.isdecimal():
                q |= Q(pk=int(search))
            qs = qs.filter(q).distinct()

        # -- city --
        city = self.request.query_params.get('city', '').strip()
        if city:
            qs = qs.filter(city__iexact=city)

        # -- courier company filter --
        courier = self.request.query_params.get('courier', '').strip()
        if courier:
            qs = qs.filter(courier_name__iexact=courier)

        # -- date range --
        date_from = self.request.query_params.get('date_from', '').strip()
        date_to = self.request.query_params.get('date_to', '').strip()
        if date_from:
            try:
                qs = qs.filter(created_at__date__gte=date_from)
            except (ValueError, TypeError):
                raise ValidationError({'date_from': 'Enter a valid ISO-8601 date (YYYY-MM-DD).'})
        if date_to:
            try:
                qs = qs.filter(created_at__date__lte=date_to)
            except (ValueError, TypeError):
                raise ValidationError({'date_to': 'Enter a valid ISO-8601 date (YYYY-MM-DD).'})

        # -- tracking filter --
        has_tracking = self.request.query_params.get('has_tracking', '').strip().lower()
        if has_tracking == 'true':
            qs = qs.exclude(tracking_number__isnull=True).exclude(tracking_number='')
        elif has_tracking == 'false':
            qs = qs.filter(Q(tracking_number__isnull=True) | Q(tracking_number=''))

        # -- ordering --
        ordering = self.request.query_params.get('ordering', '-created_at').strip()
        if ordering not in ('created_at', '-created_at', 'total_amount', '-total_amount'):
            ordering = '-created_at'
        qs = qs.order_by(ordering, '-pk')

        return qs


# ---------------------------------------------------------------------------
# Detail
# ---------------------------------------------------------------------------

@method_decorator(never_cache, name='dispatch')
class AdminPortalOrderDetailView(generics.RetrieveAPIView):
    """
    GET /api/admin-portal/orders/<pk>/

    Returns full order detail including status timeline, all items, courier
    info, and the set of allowed next statuses.
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]
    serializer_class = AdminOrderDetailSerializer

    def get_queryset(self):
        finalize_expired_order_deletions()
        return (
            Order.objects.select_related('user', 'shipping_snapshot')
            .prefetch_related('items__poster', 'status_history', 'address_change_history')
        )


# ---------------------------------------------------------------------------
# Generic PATCH (status + courier/AWB together)  — mirrors existing endpoint
# ---------------------------------------------------------------------------

@method_decorator(never_cache, name='dispatch')
class AdminPortalOrderUpdateView(APIView):
    """
    PATCH /api/admin-portal/orders/<pk>/

    Accepts any combination of fulfilment fields in a single payload.
    Requires `expected_updated_at` for optimistic-concurrency locking.

    Writable fields
    ---------------
    status                – new order status (must follow allowed transitions)
    courier_name          – logistics provider name
    tracking_number       – AWB / consignment ID  (also accepted as `awb_number`)
    tracking_url          – deep-link to courier tracking page
    delivery_notes        – customer-visible note
    internal_notes        – private admin note
    cancellation_reason   – required when status == CANCELLED
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def patch(self, request, pk):
        serializer = AdminOrderDeliveryUpdateSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        try:
            result = update_order_fulfillment(
                pk,
                request.admin_user['username'],
                serializer.validated_data,
                request.admin_user.get('_id', ''),
            )
        except Order.DoesNotExist:
            return Response(
                {'error': 'Order not found.', 'code': 'order_not_found'},
                status=status.HTTP_404_NOT_FOUND,
            )
        except FulfillmentError as error:
            resp = {'error': error.detail, 'code': error.code}
            if error.field_errors:
                resp['field_errors'] = error.field_errors
            if error.current_order is not None:
                resp['current_order'] = AdminOrderDetailSerializer(
                    error.current_order, context={'request': request}
                ).data
            return Response(resp, status=error.status_code)

        order = result['order']
        audit_recorded = None
        if result['changed_fields']:
            audit_recorded = _log_order_action(
                admin_username=request.admin_user['username'],
                order=order,
                action=_audit_action_label(result),
                previous_status=result['previous_status'],
                changed_fields=result['changed_fields'],
                client_ip=request.META.get('REMOTE_ADDR'),
            )

        resp_data = {
            'order': AdminOrderDetailSerializer(order, context={'request': request}).data,
            'audit': {
                'recorded': audit_recorded,
                'not_required': not result['changed_fields'],
            },
        }
        if result.get('undo_action_id'):
            resp_data['message'] = f'Order #{order.pk} cancellation completed.'
            resp_data['undo'] = {
                'action_id': result['undo_action_id'],
                'expires_in_seconds': 5,
            }
        if audit_recorded is False:
            resp_data['audit']['warning'] = (
                'Order saved but its audit log entry could not be written to MongoDB. '
                'Manual reconciliation may be required.'
            )
        if serializer.validated_data.get('notify_customer'):
            try:
                from .services.notifications import send_shipping_notification
                resp_data['notification'] = send_shipping_notification(
                    order,
                    actor_username=request.admin_user['username'],
                    custom_note=serializer.validated_data.get('status_note') or serializer.validated_data.get('note'),
                )
            except Exception as notif_err:
                resp_data['notification'] = {'success': False, 'error': str(notif_err)}
        return Response(resp_data, status=status.HTTP_200_OK)


# ---------------------------------------------------------------------------
# Status-only PATCH
# ---------------------------------------------------------------------------

@method_decorator(never_cache, name='dispatch')
class AdminPortalOrderStatusView(APIView):
    """
    PATCH /api/admin-portal/orders/<pk>/status/

    Minimal payload for the admin panel status widget:
    {
        "status": "SHIPPED",
        "expected_updated_at": "<iso-datetime>"
    }
    Cancellation via this endpoint also requires `cancellation_reason`.
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def patch(self, request, pk):
        # Only pass status-related fields; delivery fields left untouched.
        allowed_keys = {'status', 'expected_updated_at', 'cancellation_reason', 'status_note', 'note', 'notify_customer'}
        payload = {k: v for k, v in request.data.items() if k in allowed_keys}

        serializer = AdminOrderDeliveryUpdateSerializer(data=payload)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        if 'status' not in serializer.validated_data:
            return Response(
                {'error': '`status` is required.', 'code': 'status_required'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            result = update_order_fulfillment(
                pk,
                request.admin_user['username'],
                serializer.validated_data,
                request.admin_user.get('_id', ''),
            )
        except Order.DoesNotExist:
            return Response(
                {'error': 'Order not found.', 'code': 'order_not_found'},
                status=status.HTTP_404_NOT_FOUND,
            )
        except FulfillmentError as error:
            resp = {'error': error.detail, 'code': error.code}
            if error.field_errors:
                resp['field_errors'] = error.field_errors
            if error.current_order is not None:
                resp['current_order'] = AdminOrderDetailSerializer(
                    error.current_order, context={'request': request}
                ).data
            return Response(resp, status=error.status_code)

        order = result['order']
        if result['changed_fields']:
            _log_order_action(
                admin_username=request.admin_user['username'],
                order=order,
                action=_audit_action_label(result),
                previous_status=result['previous_status'],
                changed_fields=result['changed_fields'],
                client_ip=request.META.get('REMOTE_ADDR'),
            )

        resp_data = {
            'order_id': order.pk,
            'status': order.status,
            'status_display': order.get_status_display(),
            'updated_at': order.updated_at,
            'allowed_next_statuses': [
                c[0] for c in Order.STATUS_CHOICES
                if c[0] in {'PENDING', 'PROCESSING', 'SHIPPED', 'OUT_FOR_DELIVERY', 'DELIVERED', 'CANCELLED'}
            ],
        }
        if result.get('undo_action_id'):
            resp_data['message'] = f'Order #{order.pk} cancellation completed.'
            resp_data['undo'] = {
                'action_id': result['undo_action_id'],
                'expires_in_seconds': 5,
            }

        if serializer.validated_data.get('notify_customer'):
            try:
                from .services.notifications import send_shipping_notification
                resp_data['notification'] = send_shipping_notification(
                    order,
                    actor_username=request.admin_user['username'],
                    custom_note=serializer.validated_data.get('status_note') or serializer.validated_data.get('note'),
                )
            except Exception as notif_err:
                resp_data['notification'] = {'success': False, 'error': str(notif_err)}

        return Response(resp_data, status=status.HTTP_200_OK)


# ---------------------------------------------------------------------------
# Courier / AWB PATCH
# ---------------------------------------------------------------------------

@method_decorator(never_cache, name='dispatch')
class AdminPortalOrderCourierView(APIView):
    """
    PATCH /api/admin-portal/orders/<pk>/courier/

    Update only the shipment-identification fields without changing order status.
    {
        "courier_name": "Delhivery",
        "tracking_number": "12345678",   // also accepted as awb_number
        "tracking_url": "https://...",
        "expected_updated_at": "<iso-datetime>"
    }
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def patch(self, request, pk):
        allowed_keys = {
            'courier_name', 'tracking_number', 'awb_number', 'tracking_url',
            'dispatch_date', 'delivery_notes', 'expected_updated_at', 'notify_customer',
        }
        payload = {k: v for k, v in request.data.items() if k in allowed_keys}

        serializer = AdminOrderDeliveryUpdateSerializer(data=payload)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        # Reject status changes via this endpoint
        if 'status' in serializer.validated_data:
            return Response(
                {'error': 'Status changes are not permitted via the courier endpoint.', 'code': 'invalid_field'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            result = update_order_fulfillment(
                pk,
                request.admin_user['username'],
                serializer.validated_data,
                request.admin_user.get('_id', ''),
            )
        except Order.DoesNotExist:
            return Response(
                {'error': 'Order not found.', 'code': 'order_not_found'},
                status=status.HTTP_404_NOT_FOUND,
            )
        except FulfillmentError as error:
            resp = {'error': error.detail, 'code': error.code}
            if error.field_errors:
                resp['field_errors'] = error.field_errors
            if error.current_order is not None:
                resp['current_order'] = AdminOrderDetailSerializer(
                    error.current_order, context={'request': request}
                ).data
            return Response(resp, status=error.status_code)

        order = result['order']
        if result['changed_fields']:
            _log_order_action(
                admin_username=request.admin_user['username'],
                order=order,
                action='ORDER_DELIVERY_DETAILS_UPDATED',
                previous_status=result['previous_status'],
                changed_fields=result['changed_fields'],
                client_ip=request.META.get('REMOTE_ADDR'),
            )

        resp_data = {
            'order_id': order.pk,
            'courier_name': order.courier_name,
            'tracking_number': order.tracking_number,
            'awb_number': order.tracking_number,  # UI-friendly alias
            'tracking_url': order.tracking_url,
            'dispatch_date': str(order.dispatch_date) if order.dispatch_date else None,
            'delivery_notes': order.delivery_notes,
            'updated_at': order.updated_at,
            'changed_fields': result['changed_fields'],
        }

        if serializer.validated_data.get('notify_customer'):
            try:
                from .services.notifications import send_shipping_notification
                resp_data['notification'] = send_shipping_notification(
                    order,
                    actor_username=request.admin_user['username'],
                )
            except Exception as notif_err:
                resp_data['notification'] = {'success': False, 'error': str(notif_err)}

        return Response(resp_data, status=status.HTTP_200_OK)


@method_decorator(never_cache, name='dispatch')
class AdminPortalOrderNotifyCustomerView(APIView):
    """
    POST /api/admin-portal/orders/<pk>/notify-customer/

    Explicitly sends a customer notification containing:
    - Order ID
    - Courier company name
    - AWB number
    - Tracking link
    - Current status
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def post(self, request, pk):
        try:
            order = Order.objects.select_related('user').get(pk=pk)
        except Order.DoesNotExist:
            return Response(
                {'error': 'Order not found.', 'code': 'order_not_found'},
                status=status.HTTP_404_NOT_FOUND,
            )

        custom_note = request.data.get('note') or request.data.get('custom_note')

        from .services.notifications import send_shipping_notification, NotificationError
        try:
            result = send_shipping_notification(
                order,
                actor_username=request.admin_user['username'],
                custom_note=custom_note,
            )
            return Response(result, status=status.HTTP_200_OK)
        except NotificationError as e:
            return Response(
                {'error': e.detail, 'code': e.code, 'success': False},
                status=e.status_code,
            )
        except Exception as e:
            return Response(
                {'error': f'Failed to deliver customer notification: {str(e)}', 'code': 'notification_dispatch_error', 'success': False},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


# ---------------------------------------------------------------------------
# Explicit cancellation endpoint
# ---------------------------------------------------------------------------

@method_decorator(never_cache, name='dispatch')
class AdminPortalOrderCancelView(APIView):
    """
    POST /api/admin-portal/orders/<pk>/cancel/

    Explicit cancellation endpoint. Payload:
    {
        "cancellation_reason": "Customer requested cancellation",
        "expected_updated_at": "<iso-datetime>"
    }

    On success, returns the updated order and an undo token valid for 5 seconds.
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def post(self, request, pk):
        reason = str(request.data.get('cancellation_reason', '')).strip()
        expected_updated_at = request.data.get('expected_updated_at')

        if not reason:
            return Response(
                {'error': 'A cancellation reason is required.', 'code': 'cancellation_reason_required'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if not expected_updated_at:
            return Response(
                {'error': '`expected_updated_at` is required for concurrency safety.', 'code': 'expected_updated_at_required'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        payload = {
            'status': 'CANCELLED',
            'cancellation_reason': reason,
            'expected_updated_at': expected_updated_at,
        }
        serializer = AdminOrderDeliveryUpdateSerializer(data=payload)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        try:
            result = update_order_fulfillment(
                pk,
                request.admin_user['username'],
                serializer.validated_data,
                request.admin_user.get('_id', ''),
            )
        except Order.DoesNotExist:
            return Response(
                {'error': 'Order not found.', 'code': 'order_not_found'},
                status=status.HTTP_404_NOT_FOUND,
            )
        except FulfillmentError as error:
            resp = {'error': error.detail, 'code': error.code}
            if error.field_errors:
                resp['field_errors'] = error.field_errors
            if error.current_order is not None:
                resp['current_order'] = AdminOrderDetailSerializer(
                    error.current_order, context={'request': request}
                ).data
            return Response(resp, status=error.status_code)

        order = result['order']
        _log_order_action(
            admin_username=request.admin_user['username'],
            order=order,
            action='ORDER_CANCELLED',
            previous_status=result['previous_status'],
            changed_fields=result['changed_fields'],
            client_ip=request.META.get('REMOTE_ADDR'),
        )

        resp_data = {
            'order': AdminOrderDetailSerializer(order, context={'request': request}).data,
        }
        if result.get('undo_action_id'):
            resp_data['message'] = f'Order #{order.pk} cancelled successfully.'
            resp_data['undo'] = {
                'action_id': result['undo_action_id'],
                'expires_in_seconds': 30,
                'hint': (
                    f"POST /api/admin-portal/undo/{result['undo_action_id']}/ "
                    "within 30 seconds to reverse this cancellation."
                ),
            }
        return Response(resp_data, status=status.HTTP_200_OK)


# ---------------------------------------------------------------------------
# Status history sub-resource
# ---------------------------------------------------------------------------

@method_decorator(never_cache, name='dispatch')
class AdminPortalOrderStatusHistoryView(generics.ListAPIView):
    """
    GET /api/admin-portal/orders/<pk>/history/

    Returns the complete chronological status timeline for one order.
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]
    serializer_class = AdminOrderStatusHistorySerializer
    pagination_class = None  # Always return all history entries

    def get_queryset(self):
        pk = self.kwargs['pk']
        # 404 if order doesn't exist
        if not Order.objects.filter(pk=pk).exists():
            raise ValidationError({'detail': 'Order not found.'})
        return OrderStatusHistory.objects.filter(order_id=pk).order_by('changed_at', 'pk')


# ---------------------------------------------------------------------------
# Customer orders sub-resource
# ---------------------------------------------------------------------------

@method_decorator(never_cache, name='dispatch')
class AdminPortalCustomerOrdersView(generics.ListAPIView):
    """
    GET /api/admin-portal/orders/by-customer/<customer_id>/

    Lists all orders placed by a specific customer (admin view, full fields).
    Useful when inspecting a customer's purchase history from the customer
    management section of the admin panel.
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]
    serializer_class = AdminOrderListSerializer
    pagination_class = AdminPortalOrderPagination

    def get_queryset(self):
        customer_id = self.kwargs['customer_id']
        return (
            Order.objects.filter(user_id=customer_id)
            .select_related('user')
            .prefetch_related('items__poster')
            .order_by('-created_at', '-pk')
        )


# ---------------------------------------------------------------------------
# Invoice & Packing Slip Views
# ---------------------------------------------------------------------------

@method_decorator(never_cache, name='dispatch')
class AdminPortalOrderInvoiceView(APIView):
    """
    GET /api/admin-portal/orders/<pk>/invoice/
    Returns structured invoice data or printable HTML (with ?format=html or ?type=html).
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def perform_content_negotiation(self, request, force=False):
        fmt = (request.query_params.get('format') or request.query_params.get('type') or '').lower()
        if fmt in ('html', 'pdf'):
            from rest_framework.renderers import BaseRenderer
            class PassthroughRenderer(BaseRenderer):
                media_type = 'application/pdf' if fmt == 'pdf' else 'text/html'
                format = fmt
                def render(self, data, accepted_media_type=None, renderer_context=None):
                    return data
            return PassthroughRenderer(), fmt
        return super().perform_content_negotiation(request, force=force)

    def get(self, request, pk):
        try:
            order = Order.objects.get(pk=pk)
        except Order.DoesNotExist:
            return Response({'error': 'Order not found.'}, status=status.HTTP_404_NOT_FOUND)

        data = get_invoice_data(order)
        requested_format = (request.query_params.get('format') or request.query_params.get('type') or '').lower()
        if requested_format == 'pdf':
            from .services.pdf_invoice import generate_invoice_pdf_bytes
            pdf_bytes = generate_invoice_pdf_bytes(data)
            safe_ref = (order.order_number or f'ORDER-{order.pk}').replace('/', '-').replace(' ', '_')
            resp = HttpResponse(pdf_bytes, content_type='application/pdf')
            resp['Content-Disposition'] = f'attachment; filename="PeekPage_Invoice_{safe_ref}.pdf"'
            resp['X-Content-Type-Options'] = 'nosniff'
            return resp
        if requested_format == 'html':
            html_content = render_invoice_html(data)
            return HttpResponse(html_content, content_type='text/html; charset=utf-8')

        return Response(data, status=status.HTTP_200_OK)


@method_decorator(never_cache, name='dispatch')
class AdminPortalOrderPackingSlipView(APIView):
    """
    GET /api/admin-portal/orders/<pk>/packing-slip/
    Returns warehouse dispatch packing slip data or printable HTML (with ?format=html or ?type=html).
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def perform_content_negotiation(self, request, force=False):
        if request.query_params.get('format', '').lower() == 'html':
            from rest_framework.renderers import BaseRenderer
            class PassthroughHTMLRenderer(BaseRenderer):
                media_type = 'text/html'
                format = 'html'
                def render(self, data, accepted_media_type=None, renderer_context=None):
                    return data
            return PassthroughHTMLRenderer(), 'text/html'
        return super().perform_content_negotiation(request, force=force)

    def get(self, request, pk):
        try:
            order = Order.objects.get(pk=pk)
        except Order.DoesNotExist:
            return Response({'error': 'Order not found.'}, status=status.HTTP_404_NOT_FOUND)

        data = get_packing_slip_data(order)
        requested_format = (request.query_params.get('format') or request.query_params.get('type') or '').lower()
        if requested_format == 'html':
            html_content = render_packing_slip_html(data)
            return HttpResponse(html_content, content_type='text/html; charset=utf-8')

        return Response(data, status=status.HTTP_200_OK)


# ---------------------------------------------------------------------------
# Return Request Views
# ---------------------------------------------------------------------------

@method_decorator(never_cache, name='dispatch')
class AdminPortalReturnRequestListView(generics.ListCreateAPIView):
    """
    GET  /api/admin-portal/orders/returns/ - List all returns across orders
    POST /api/admin-portal/orders/<pk>/returns/ - Create a return request for an order
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]
    serializer_class = ReturnRequestSerializer
    pagination_class = AdminPortalOrderPagination

    def get_queryset(self):
        qs = ReturnRequest.objects.select_related('order', 'customer').order_by('-requested_at')

        order_id = self.kwargs.get('pk') or self.request.query_params.get('order_id')
        if order_id:
            qs = qs.filter(order_id=order_id)

        status_filter = self.request.query_params.get('status', '').strip().upper()
        if status_filter:
            qs = qs.filter(status=status_filter)

        search = self.request.query_params.get('search', '').strip()
        if search:
            qs = qs.filter(
                Q(reason__icontains=search) |
                Q(customer__full_name__icontains=search) |
                Q(customer__email__icontains=search) |
                Q(order__full_name__icontains=search)
            )

        return qs

    def post(self, request, pk=None):
        order_id = pk or request.data.get('order_id')
        if not order_id:
            return Response({'error': 'Order ID is required.'}, status=status.HTTP_400_BAD_REQUEST)

        try:
            order = Order.objects.get(pk=order_id)
        except Order.DoesNotExist:
            return Response({'error': 'Order not found.'}, status=status.HTTP_404_NOT_FOUND)

        reason = request.data.get('reason', '').strip()
        if not reason:
            return Response({'reason': ['Return reason is required.']}, status=status.HTTP_400_BAD_REQUEST)

        refund_amount = request.data.get('refund_amount', order.total_amount)

        ret = ReturnRequest.objects.create(
            order=order,
            customer=order.user,
            reason=reason,
            refund_amount=refund_amount,
            status='PENDING',
        )

        return Response(ReturnRequestSerializer(ret).data, status=status.HTTP_201_CREATED)


@method_decorator(never_cache, name='dispatch')
class AdminPortalReturnRequestReviewView(APIView):
    """
    PATCH /api/admin-portal/orders/returns/<pk>/ - Review/update a return request
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def patch(self, request, pk):
        try:
            ret = ReturnRequest.objects.select_related('order').get(pk=pk)
        except ReturnRequest.DoesNotExist:
            return Response({'error': 'Return request not found.'}, status=status.HTTP_404_NOT_FOUND)

        serializer = ReturnRequestReviewSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        new_status = serializer.validated_data['status']
        admin_notes = serializer.validated_data.get('admin_notes', '')
        refund_amount = serializer.validated_data.get('refund_amount')

        ret.status = new_status
        if admin_notes:
            ret.admin_notes = admin_notes
        if refund_amount is not None:
            ret.refund_amount = refund_amount

        ret.reviewed_by = request.admin_user.get('username', 'admin')
        ret.reviewed_at = timezone.now()
        ret.save()

        order = ret.order
        previous_order_status = order.status
        # When return is received or completed, update order status accordingly
        if new_status == 'ITEMS_RECEIVED' and order.status != 'RETURNED':
            order.status = 'RETURNED'
            order.save(update_fields=['status', 'updated_at'])
            OrderStatusHistory.objects.create(
                order=order,
                previous_status=previous_order_status,
                new_status='RETURNED',
                actor_type='ADMIN',
                changed_by=request.admin_user.get('username', 'admin'),
                customer_visible_note='Return items received and verified at fulfillment center.',
            )
        elif new_status == 'COMPLETED':
            if order.status != 'REFUNDED':
                order.status = 'REFUNDED'
            order.payment_status = 'REFUNDED'
            order.save(update_fields=['status', 'payment_status', 'updated_at'])
            OrderStatusHistory.objects.create(
                order=order,
                previous_status=previous_order_status,
                new_status='REFUNDED',
                actor_type='ADMIN',
                changed_by=request.admin_user.get('username', 'admin'),
                customer_visible_note=f"Return completed and refund of ₹{ret.refund_amount:.2f} processed.",
            )

        return Response(ReturnRequestSerializer(ret).data, status=status.HTTP_200_OK)


# ---------------------------------------------------------------------------
# CSV Export for Orders
# ---------------------------------------------------------------------------

@method_decorator(never_cache, name='dispatch')
class AdminPortalOrderCsvExportView(APIView):
    """
    GET /api/admin-portal/orders/export.csv
    Exports filtered orders to CSV.
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def get(self, request):
        qs = Order.objects.select_related('user').prefetch_related('items__poster').order_by('-created_at')

        status_filter = request.query_params.get('status', '').strip().upper()
        if status_filter:
            qs = qs.filter(status=status_filter)

        payment_status_filter = request.query_params.get('payment_status', '').strip().upper()
        if payment_status_filter:
            qs = qs.filter(payment_status=payment_status_filter)

        search = request.query_params.get('search', '').strip()
        if search.startswith('#'):
            search = search[1:]
        if search:
            q = (
                Q(full_name__icontains=search)
                | Q(user__full_name__icontains=search)
                | Q(user__email__icontains=search)
                | Q(phone__icontains=search)
                | Q(tracking_number__icontains=search)
                | Q(city__icontains=search)
                | Q(courier_name__icontains=search)
            )
            if search.isdecimal():
                q |= Q(pk=int(search))
            qs = qs.filter(q).distinct()

        output = StringIO()
        writer = csv.writer(output)
        writer.writerow([
            'Order ID',
            'Order Date',
            'Customer Name',
            'Customer Email',
            'Phone',
            'City',
            'Pincode',
            'Order Status',
            'Payment Status',
            'Payment Method',
            'Items Count',
            'Subtotal (INR)',
            'Discount (INR)',
            'Shipping (INR)',
            'Tax (INR)',
            'Total Amount (INR)',
            'Courier',
            'AWB / Tracking Number',
            'Tracking URL',
            'Customer Note',
            'Internal Notes',
        ])

        from utils.security_validation import sanitize_csv_cell
        for o in qs:
            items = list(o.items.all())
            items_count = sum(item.quantity for item in items)
            subtotal = sum(float(item.price * item.quantity) for item in items)

            writer.writerow([
                o.id,
                o.created_at.strftime('%Y-%m-%d %H:%M') if o.created_at else '',
                sanitize_csv_cell(o.user.full_name if o.user else o.full_name),
                sanitize_csv_cell(o.user.email if o.user else ''),
                sanitize_csv_cell(o.phone),
                sanitize_csv_cell(o.city),
                sanitize_csv_cell(o.pincode),
                sanitize_csv_cell(o.get_status_display()),
                sanitize_csv_cell(o.get_payment_status_display() if hasattr(o, 'get_payment_status_display') else o.payment_status),
                sanitize_csv_cell(o.payment_method),
                items_count,
                f"{subtotal:.2f}",
                f"{float(o.discount_amount):.2f}",
                f"{float(o.shipping_charge):.2f}",
                f"{float(o.tax_amount):.2f}",
                f"{float(o.total_amount):.2f}",
                sanitize_csv_cell(o.courier_name or ''),
                sanitize_csv_cell(o.tracking_number or ''),
                sanitize_csv_cell(o.tracking_url or ''),
                sanitize_csv_cell((o.delivery_notes or '').replace('\n', ' ')),
                sanitize_csv_cell((o.internal_notes or '').replace('\n', ' ')),
            ])

        filename = f"orders_export_{timezone.now().strftime('%Y%m%d_%H%M%S')}.csv"
        response = HttpResponse(output.getvalue(), content_type='text/csv; charset=utf-8')
        response['Content-Disposition'] = f'attachment; filename="{filename}"'
        return response


# ---------------------------------------------------------------------------
# Order Soft-Deletion (Centralized Recycle Bin — immediate, no timer)
# ---------------------------------------------------------------------------

@method_decorator(never_cache, name='dispatch')
class AdminPortalOrderDeleteView(APIView):
    """
    DELETE /api/admin-portal/orders/<pk>/delete/
    Immediately soft-deletes an eligible order and moves it to the centralized Recycle Bin.
    Financial records, payment transactions, and order history are strictly preserved.
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def delete(self, request, pk):
        from apps.recycle_bin.services import record_recycle_entry
        from .services.deletion import INELIGIBLE_DELETION_STATUSES

        order = Order.objects.filter(pk=pk).first()
        if not order:
            return Response({'error': 'Order not found.'}, status=status.HTTP_404_NOT_FOUND)
        if order.is_deleted:
            return Response({'error': 'This order is already in the Recycle Bin.'}, status=status.HTTP_400_BAD_REQUEST)
        if order.status in INELIGIBLE_DELETION_STATUSES:
            return Response(
                {'error': f'Orders with status "{order.get_status_display()}" cannot be deleted. Only pre-shipment, cancelled, failed, returned, or refunded orders are eligible.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        now = timezone.now()
        admin_username = request.admin_user.get('username', 'admin')
        order.is_deleted = True
        order.deleted_at = now
        order.deletion_requested_at = now
        order.deletion_scheduled_for = None
        order.deletion_requested_by = admin_username
        order.save(update_fields=[
            'is_deleted', 'deleted_at', 'deletion_requested_at',
            'deletion_scheduled_for', 'deletion_requested_by', 'updated_at',
        ])

        order_label = order.order_number or f'Order #{order.id}'
        entry = record_recycle_entry(
            item_type='ORDER',
            original_id=order.id,
            item_name=f'{order_label} ({order.full_name or "Customer"})',
            original_section='Orders',
            deleted_by=admin_username,
            metadata={
                'order_number': order.order_number or '',
                'customer_name': order.full_name or '',
                'status': order.status,
                'payment_status': order.payment_status,
                'total_amount': str(order.total_amount),
            },
        )
        _log_order_action(
            admin_username=admin_username,
            order=order,
            action='ORDER_MOVED_TO_RECYCLE_BIN',
            previous_status=order.status,
            changed_fields={'is_deleted': True},
            client_ip=request.META.get('REMOTE_ADDR', ''),
        )
        return Response({
            'message': f'{order_label} moved to the Recycle Bin.',
            'order_id': order.id,
            'recycle_bin_entry_id': entry.id,
        }, status=status.HTTP_200_OK)


@method_decorator(never_cache, name='dispatch')
class AdminPortalOrderCancelDeletionView(APIView):
    """
    POST /api/admin-portal/orders/<pk>/cancel-deletion/
    Legacy endpoint kept for compatibility; restores a soft-deleted order from the Recycle Bin.
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def post(self, request, pk):
        from apps.recycle_bin.models import RecycleBinEntry
        from apps.recycle_bin.services import restore_recycle_entry

        order = Order.objects.filter(pk=pk).first()
        if not order:
            return Response({'error': 'Order not found.'}, status=status.HTTP_404_NOT_FOUND)
        entry = RecycleBinEntry.objects.filter(item_type='ORDER', original_id=str(order.id)).first()
        if entry:
            restore_recycle_entry(entry, request.admin_user.get('username', 'admin'))
            order.refresh_from_db()
        else:
            order.is_deleted = False
            order.deleted_at = None
            order.deletion_scheduled_for = None
            order.save(update_fields=['is_deleted', 'deleted_at', 'deletion_scheduled_for', 'updated_at'])

        return Response(
            {
                'message': f'Order #{order.id} restored from Recycle Bin.',
                'order_id': order.id,
                'order': AdminOrderDetailSerializer(order).data,
            },
            status=status.HTTP_200_OK,
        )


@method_decorator(never_cache, name='dispatch')
class AdminPortalOrderPendingDeletionsView(APIView):
    """
    GET /api/admin-portal/orders/pending-deletions/
    Deletion timers have been replaced by the centralized Recycle Bin, so this always returns empty.
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def get(self, request):
        return Response(
            {
                'server_now': timezone.now().isoformat(),
                'results': [],
            },
            status=status.HTTP_200_OK,
        )


@method_decorator(never_cache, name='dispatch')
class AdminPortalOrderBulkStatusView(APIView):
    """
    POST /api/admin-portal/orders/bulk-status/
    Per-record partial-success bulk order status update reusing update_order_fulfillment.
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def post(self, request):
        from django.utils.dateparse import parse_datetime
        from .services.fulfillment import ALLOWED_STATUS_TRANSITIONS

        raw_orders = request.data.get('orders')
        raw_ids = request.data.get('ids')
        target_status = str(request.data.get('status') or '').strip().upper()
        delivery_notes = str(request.data.get('delivery_notes') or '').strip()
        cancellation_reason = str(request.data.get('cancellation_reason') or '').strip()

        allowed_statuses = {c[0] for c in Order.STATUS_CHOICES}
        if target_status not in allowed_statuses:
            return Response(
                {'error': f'Invalid order status "{target_status}".'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if target_status == 'CANCELLED' and not cancellation_reason:
            return Response(
                {'error': 'A cancellation reason is required when bulk cancelling orders.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        items = []
        seen_ids = set()
        if isinstance(raw_orders, list) and raw_orders:
            for entry in raw_orders:
                if not isinstance(entry, dict):
                    return Response({'error': 'Each order entry must be an object.'}, status=status.HTTP_400_BAD_REQUEST)
                try:
                    oid = int(entry.get('id'))
                except (TypeError, ValueError):
                    return Response({'error': 'Invalid order ID in payload.'}, status=status.HTTP_400_BAD_REQUEST)
                if oid in seen_ids:
                    return Response({'error': f'Duplicate order ID #{oid} in bulk request.'}, status=status.HTTP_400_BAD_REQUEST)
                seen_ids.add(oid)
                items.append({'id': oid, 'expected_updated_at': entry.get('expected_updated_at')})
        elif isinstance(raw_ids, list) and raw_ids:
            for raw_id in raw_ids:
                try:
                    oid = int(raw_id)
                except (TypeError, ValueError):
                    return Response({'error': 'Invalid order ID in payload.'}, status=status.HTTP_400_BAD_REQUEST)
                if oid in seen_ids:
                    return Response({'error': f'Duplicate order ID #{oid} in bulk request.'}, status=status.HTTP_400_BAD_REQUEST)
                seen_ids.add(oid)
                items.append({'id': oid, 'expected_updated_at': None})
        else:
            return Response({'error': 'Provide a non-empty list of orders to update.'}, status=status.HTTP_400_BAD_REQUEST)

        finalize_expired_order_deletions()

        actor_username = request.admin_user.get('username', 'admin')
        actor_id = str(request.admin_user.get('_id', ''))
        results = []
        succeeded_count = 0
        failed_count = 0

        for entry in items:
            oid = entry['id']
            expected_raw = entry.get('expected_updated_at')
            try:
                order_obj = Order.objects.get(pk=oid)
            except Order.DoesNotExist:
                failed_count += 1
                results.append({'id': oid, 'label': f'Order #{oid}', 'status': 'failed', 'message': 'Order not found.'})
                continue

            if expected_raw:
                expected_dt = parse_datetime(str(expected_raw))
                if expected_dt is None:
                    failed_count += 1
                    results.append({'id': oid, 'label': f'Order #{oid}', 'status': 'failed', 'message': 'Invalid timestamp format.'})
                    continue
                if timezone.is_naive(expected_dt):
                    expected_dt = timezone.make_aware(expected_dt, dt_timezone.utc)
            else:
                expected_dt = order_obj.updated_at

            if order_obj.status == target_status and not order_obj.is_deleted and order_obj.deletion_scheduled_for is None:
                failed_count += 1
                results.append({
                    'id': oid,
                    'label': f'Order #{oid}',
                    'status': 'failed',
                    'message': f'Order is already in status {order_obj.get_status_display()}.',
                })
                continue

            values = {
                'status': target_status,
                'expected_updated_at': expected_dt,
            }
            if delivery_notes:
                values['delivery_notes'] = delivery_notes
            if target_status == 'CANCELLED':
                values['cancellation_reason'] = cancellation_reason

            try:
                update_result = update_order_fulfillment(oid, actor_username, values, actor_id=actor_id)
                updated_order = update_result['order']
                succeeded_count += 1
                results.append({
                    'id': oid,
                    'label': f'Order #{oid}',
                    'status': 'success',
                    'new_status': updated_order.status,
                    'message': f'Updated to {updated_order.get_status_display()}.',
                })
            except FulfillmentError as exc:
                failed_count += 1
                results.append({
                    'id': oid,
                    'label': f'Order #{oid}',
                    'status': 'failed',
                    'message': str(exc),
                })

        try:
            from apps.admin_auth.mongo import get_admin_logs_collection
            get_admin_logs_collection().insert_one({
                'admin': actor_username,
                'admin_id': actor_id,
                'action': 'ORDER_BULK_STATUS',
                'target_status': target_status,
                'order_ids': [entry['id'] for entry in items],
                'succeeded_count': succeeded_count,
                'failed_count': failed_count,
                'timestamp': timezone.now(),
            })
        except Exception:
            pass

        return Response(
            {
                'total': len(items),
                'succeeded_count': succeeded_count,
                'failed_count': failed_count,
                'results': results,
            },
            status=status.HTTP_200_OK,
        )


@method_decorator(never_cache, name='dispatch')
class AdminPortalOrderShippingAddressView(APIView):
    """
    PATCH /api/admin-portal/orders/<pk>/shipping-address/
    Allows authorized administrators to correct an order's shipping address snapshot.
    Records an immutable OrderAddressChangeHistory entry and MongoDB audit log.
    Never modifies any CustomerAddress record in the customer's address book.
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def patch(self, request, pk):
        serializer = AdminOrderShippingAddressUpdateSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        data = serializer.validated_data
        admin_username = request.admin_user['username']

        from django.db import transaction as db_transaction
        with db_transaction.atomic():
            order = Order.objects.select_for_update().filter(pk=pk).first()
            if not order:
                return Response({'error': 'Order not found.'}, status=status.HTTP_404_NOT_FOUND)

            snapshot = OrderShippingAddressSnapshot.objects.filter(order=order).first()
            if snapshot:
                previous_addr = snapshot.to_dict()
            else:
                previous_addr = {
                    'full_name': order.full_name,
                    'phone': order.phone,
                    'alternate_phone': order.alternate_phone,
                    'house_flat': order.house_flat,
                    'street_area': order.address,
                    'landmark': order.landmark,
                    'city': order.city,
                    'district': order.district,
                    'state': order.state,
                    'pincode': order.pincode,
                    'country': order.country,
                    'address_type': order.address_type,
                    'formatted_address': order.address,
                }

            parts = [data.get('house_flat', ''), data['street_area']]
            if data.get('landmark'):
                parts.append(f"Near {data['landmark']}")
            if data.get('district') and data['district'].lower() != data['city'].lower():
                parts.append(data['district'])
            if data.get('state'):
                parts.append(data['state'])
            formatted = ', '.join(p.strip() for p in parts if p and p.strip()) or data['street_area']

            order.full_name = data['full_name']
            order.phone = data['phone']
            order.alternate_phone = data.get('alternate_phone', '')
            order.house_flat = data.get('house_flat', '')
            order.address = formatted
            order.landmark = data.get('landmark', '')
            order.city = data['city']
            order.district = data.get('district', '')
            order.state = data.get('state', '')
            order.pincode = data['pincode']
            order.country = data.get('country', 'India') or 'India'
            order.address_type = data.get('address_type', '')
            order.save(update_fields=[
                'full_name', 'phone', 'alternate_phone', 'house_flat', 'address',
                'landmark', 'city', 'district', 'state', 'pincode', 'country',
                'address_type', 'updated_at',
            ])

            if snapshot:
                snapshot.full_name = order.full_name
                snapshot.phone = order.phone
                snapshot.alternate_phone = order.alternate_phone
                snapshot.house_flat = order.house_flat
                snapshot.street_area = data['street_area']
                snapshot.landmark = order.landmark
                snapshot.city = order.city
                snapshot.district = order.district
                snapshot.state = order.state
                snapshot.pincode = order.pincode
                snapshot.country = order.country
                snapshot.address_type = order.address_type
                snapshot.formatted_address = formatted
                snapshot.save(allow_admin_update=True)
            else:
                snapshot = OrderShippingAddressSnapshot.objects.create(
                    order=order,
                    source_address_id=order.source_address_id,
                    full_name=order.full_name,
                    phone=order.phone,
                    alternate_phone=order.alternate_phone,
                    house_flat=order.house_flat,
                    street_area=data['street_area'],
                    landmark=order.landmark,
                    city=order.city,
                    district=order.district,
                    state=order.state,
                    pincode=order.pincode,
                    country=order.country,
                    address_type=order.address_type,
                    formatted_address=formatted,
                )

            history_entry = OrderAddressChangeHistory.objects.create(
                order=order,
                changed_by=admin_username,
                reason=data.get('reason', '').strip(),
                previous_address=previous_addr,
                new_address=snapshot.to_dict(),
            )

        _log_order_action(
            admin_username=admin_username,
            order=order,
            action='ORDER_SHIPPING_ADDRESS_UPDATED',
            previous_status=order.status,
            changed_fields=['shipping_address'],
            client_ip=request.META.get('REMOTE_ADDR'),
        )

        refreshed = (
            Order.objects.select_related('user', 'shipping_snapshot')
            .prefetch_related('items__poster', 'status_history', 'address_change_history')
            .get(pk=order.pk)
        )
        return Response({
            'message': 'Order shipping address updated and recorded in audit history.',
            'order': AdminOrderDetailSerializer(refreshed, context={'request': request}).data,
            'history_entry': OrderAddressChangeHistorySerializer(history_entry).data,
        }, status=status.HTTP_200_OK)


@method_decorator(never_cache, name='dispatch')
class AdminPortalOrderAddressHistoryView(generics.ListAPIView):
    """
    GET /api/admin-portal/orders/<pk>/address-history/
    Returns immutable shipping address modification audit history for an order.
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]
    serializer_class = OrderAddressChangeHistorySerializer
    pagination_class = None

    def get_queryset(self):
        return OrderAddressChangeHistory.objects.filter(order_id=self.kwargs['pk']).order_by('-changed_at', '-id')



