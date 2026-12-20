"""
Order Processing and Management Views
-------------------------------------
Handles:
1. Concurrency-safe customer checkout with select_for_update() row locks[cite: 1].
2. Customer order tracking and purchase history[cite: 1].
3. Administrative order views and fulfillment patch updates[cite: 1].
"""

import hashlib
import json
import re

from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from rest_framework.views import APIView
from rest_framework import generics, status
from rest_framework.exceptions import ValidationError
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated

from .models import Order, OrderItem, OrderStatusHistory
from apps.inventory.models import StockMovement
from .serializers import (
    AdminOrderDeliveryUpdateSerializer,
    AdminOrderDetailSerializer,
    AdminOrderListSerializer,
    CustomerOrderSerializer,
    CreateOrderSerializer,
    CheckoutPreviewSerializer,
)
from .services.pricing import CheckoutPricingError, calculate_checkout, quote_response
from .services.fulfillment import FulfillmentError, update_order_fulfillment
from .services.audit import write_order_audit
from apps.products.models import Poster
from apps.admin_auth.permissions import IsMongoDBAdminAuthenticated
from apps.accounts.throttles import CheckoutUserThrottle
from utils.rate_limiting import TokenBucketThrottle, BotProtectionService


class CheckoutPreviewView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_classes = [CheckoutUserThrottle]

    def post(self, request):
        if not request.user.is_active or getattr(request.user, 'is_deleted', False):
            return Response(
                {'error': 'This customer account is inactive.', 'code': 'inactive_account'},
                status=status.HTTP_403_FORBIDDEN,
            )
        if getattr(request.user, 'is_banned', False):
            ban = request.user.get_active_ban()
            return Response(
                {
                    'error': f'Your account is suspended from placing orders. Reason: {ban.reason if ban else "Suspended by administrator."}',
                    'code': 'account_banned',
                },
                status=status.HTTP_403_FORBIDDEN,
            )

        # DPDP Act 2023: Under-18 customer parental verification check
        if getattr(request.user, 'is_under_18', False) and not request.user.is_guardian_verified():
            guardian = getattr(request.user, 'guardian', None)
            return Response(
                {
                    'error': 'Parental consent verification is required before placing orders for customers under 18 years of age (DPDP Act 2023 §9).',
                    'code': 'guardian_verification_required',
                    'guardian_status': guardian.verification_status if guardian else 'NOT_REGISTERED',
                },
                status=status.HTTP_403_FORBIDDEN,
            )

        serializer = CheckoutPreviewSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        try:
            quote = calculate_checkout(
                serializer.validated_data['items'],
                serializer.validated_data['coupon_code'],
                user=request.user,
            )
        except CheckoutPricingError as error:
            return Response(
                {'error': error.detail, 'code': error.code},
                status=error.status_code,
            )

        return Response(quote_response(quote), status=status.HTTP_200_OK)


@method_decorator(never_cache, name='dispatch')
class CheckoutRecoveryView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if not request.user.is_active or getattr(request.user, 'is_deleted', False):
            return Response(
                {'error': 'This customer account is inactive.', 'code': 'inactive_account'},
                status=status.HTTP_403_FORBIDDEN,
            )
        if getattr(request.user, 'is_banned', False):
            ban = request.user.get_active_ban()
            return Response(
                {
                    'error': f'Your account is suspended from placing orders. Reason: {ban.reason if ban else "Suspended by administrator."}',
                    'code': 'account_banned',
                },
                status=status.HTTP_403_FORBIDDEN,
            )
        idempotency_key = request.headers.get('Idempotency-Key', '').strip()
        if not re.fullmatch(r'[A-Za-z0-9._:-]{8,128}', idempotency_key):
            return Response(
                {'error': 'A valid Idempotency-Key header is required.', 'code': 'invalid_idempotency_key'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        order = Order.objects.filter(
            user=request.user,
            idempotency_key=idempotency_key,
        ).first()
        if not order:
            return Response(
                {'error': 'No completed order exists for this checkout attempt.', 'code': 'checkout_not_found'},
                status=status.HTTP_404_NOT_FOUND,
            )

        response_data = CustomerOrderSerializer(order, context={'request': request}).data
        response_data['idempotent_replay'] = True
        return Response(response_data, status=status.HTTP_200_OK)


@method_decorator(never_cache, name='dispatch')
class CustomerOrderCreateView(APIView):
    """
    POST /api/orders/checkout/[cite: 1]
    Atomic checkout endpoint. Locks database rows for each ordered product,
    verifies stock availability, decrements inventory, and creates the order record[cite: 1].
    """
    permission_classes = [IsAuthenticated]
    throttle_classes = [CheckoutUserThrottle, TokenBucketThrottle]
    token_bucket_scope = 'order_create'

    def post(self, request):
        # Bot & Honeypot protection check
        is_clean, bot_error = BotProtectionService.inspect_request(request, request.data)
        if not is_clean:
            return Response({'error': bot_error, 'code': 'bot_detected'}, status=status.HTTP_400_BAD_REQUEST)

        if settings.APP_ENV == 'production':
            return Response(
                {
                    'error': 'Order placement is disabled until an approved payment flow is configured.',
                    'code': 'production_checkout_disabled',
                },
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        if not request.user.is_active or getattr(request.user, 'is_deleted', False):
            return Response(
                {'error': 'This customer account is inactive.', 'code': 'inactive_account'},
                status=status.HTTP_403_FORBIDDEN,
            )
        if getattr(request.user, 'is_banned', False):
            ban = request.user.get_active_ban()
            return Response(
                {
                    'error': f'Your account is suspended from placing orders. Reason: {ban.reason if ban else "Suspended by administrator."}',
                    'code': 'account_banned',
                },
                status=status.HTTP_403_FORBIDDEN,
            )

        # DPDP Act 2023: Under-18 customer parental verification check
        if getattr(request.user, 'is_under_18', False) and not request.user.is_guardian_verified():
            guardian = getattr(request.user, 'guardian', None)
            return Response(
                {
                    'error': 'Parental consent verification is required before placing orders for customers under 18 years of age (DPDP Act 2023 §9).',
                    'code': 'guardian_verification_required',
                    'guardian_status': guardian.verification_status if guardian else 'NOT_REGISTERED',
                },
                status=status.HTTP_403_FORBIDDEN,
            )

        serializer = CreateOrderSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        data = serializer.validated_data
        idempotency_key = request.headers.get('Idempotency-Key', '').strip()
        if not re.fullmatch(r'[A-Za-z0-9._:-]{8,128}', idempotency_key):
            return Response(
                {
                    'error': 'A valid Idempotency-Key header is required.',
                    'code': 'invalid_idempotency_key',
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        fingerprint_data = {
            'submitted_payload': request.data,
            'full_name': data['full_name'],
            'phone': data['phone'],
            'address': data['address'],
            'city': data['city'],
            'pincode': data['pincode'],
            'coupon_code': data['coupon_code'].strip().upper(),
            'expected_total': f"{data['expected_total']:.2f}",
            'items': [
                {
                    'poster_id': item['poster_id'],
                    'size': item['size'],
                    'frame_type': item['frame_type'],
                    'mat_type': item['mat_type'],
                    'quantity': item['quantity'],
                }
                for item in data['items']
            ],
        }
        fingerprint = hashlib.sha256(
            json.dumps(
                fingerprint_data,
                ensure_ascii=False,
                sort_keys=True,
                separators=(',', ':'),
            ).encode('utf-8')
        ).hexdigest()

        def replay_or_conflict(existing):
            if existing.checkout_fingerprint != fingerprint:
                return Response(
                    {
                        'error': 'This idempotency key was already used with different checkout details.',
                        'code': 'idempotency_key_reused',
                    },
                    status=status.HTTP_409_CONFLICT,
                )
            response_data = CustomerOrderSerializer(existing, context={'request': request}).data
            response_data['idempotent_replay'] = True
            return Response(response_data, status=status.HTTP_200_OK)

        existing = Order.objects.filter(
            user=request.user,
            idempotency_key=idempotency_key,
        ).first()
        if existing:
            return replay_or_conflict(existing)

        try:
            with transaction.atomic():
                coupon_record = None
                if data['coupon_code'].strip():
                    from apps.promotions.models import Coupon
                    coupon_record = (
                        Coupon.objects.select_for_update()
                        .filter(code__iexact=data['coupon_code'].strip())
                        .prefetch_related('applicable_products', 'applicable_categories')
                        .first()
                    )

                poster_ids = sorted({item['poster_id'] for item in data['items']})
                locked_posters = list(
                    Poster.objects.select_for_update()
                    .filter(pk__in=poster_ids)
                    .order_by('pk')
                )
                poster_map = {poster.pk: poster for poster in locked_posters}

                existing = Order.objects.filter(
                    user=request.user,
                    idempotency_key=idempotency_key,
                ).first()
                if existing:
                    return replay_or_conflict(existing)

                quote = calculate_checkout(
                    data['items'],
                    data['coupon_code'],
                    posters=poster_map,
                    user=request.user,
                    coupon_record=coupon_record,
                )
                if data['expected_total'] != quote['total_amount']:
                    raise CheckoutPricingError(
                        'The checkout total changed. Review the updated quote before placing the order.',
                        code='price_changed',
                        status_code=409,
                    )

                order = Order.objects.create(
                    user=request.user,
                    full_name=data['full_name'],
                    phone=data['phone'],
                    address=data['address'],
                    city=data['city'],
                    pincode=data['pincode'],
                    total_amount=quote['total_amount'],
                    shipping_charge=quote['shipping_charge'],
                    discount_amount=quote['discount'],
                    coupon_code=quote['coupon_code'],
                    idempotency_key=idempotency_key,
                    checkout_fingerprint=fingerprint,
                    status='PENDING',
                    inventory_deducted=True,
                )

                if quote.get('coupon_obj'):
                    from apps.promotions.models import CouponUsage
                    CouponUsage.objects.create(
                        coupon=quote['coupon_obj'],
                        order=order,
                    )
                    c_obj = quote['coupon_obj']
                    c_obj.usage_count = (c_obj.usage_count or 0) + 1
                    c_obj.save(update_fields=['usage_count', 'updated_at'])

                OrderStatusHistory.objects.create(
                    order=order,
                    previous_status='',
                    new_status='PENDING',
                    actor_type='CUSTOMER',
                    changed_by=str(request.user.pk),
                )

                for item in quote['items']:
                    poster = poster_map[item['poster_id']]
                    OrderItem.objects.create(
                        order=order,
                        poster=poster,
                        poster_title=poster.title,
                        size=item['size'],
                        frame_type=item['frame_type'],
                        price=item['unit_price'],
                        quantity=item['quantity'],
                    )

                for poster_id, quantity in quote['aggregate_quantities'].items():
                    poster = poster_map[poster_id]
                    poster.stock -= quantity
                    poster.save(update_fields=['stock', 'updated_at'])
                    StockMovement.objects.create(
                        poster=poster,
                        movement_type='SALE',
                        quantity_change=-quantity,
                        running_balance=poster.stock,
                        reason=f"Order #{order.pk} checkout",
                        admin='SYSTEM',
                        order=order,
                    )
                    try:
                        from apps.notifications.services import notify_stock_level
                        notify_stock_level(poster, actor='SYSTEM')
                    except Exception:
                        pass

                try:
                    from apps.notifications.models import NotificationType
                    from apps.notifications.services import create_admin_notification
                    create_admin_notification(
                        NotificationType.NEW_ORDER,
                        f"New Order #{order.pk} placed",
                        f"{order.full_name} placed an order for ₹{order.total_amount} ({len(quote['items'])} line items).",
                        actor=str(request.user.pk),
                        related_order=order,
                        related_customer=request.user,
                        metadata={'total_amount': str(order.total_amount), 'payment_method': order.payment_method},
                    )
                except Exception:
                    pass

                # Phase 6: Notify verified lawful parent/guardian of minor's order
                try:
                    from apps.accounts.guardian_service import GuardianNotificationService
                    GuardianNotificationService.send_order_placed_notification(order)
                except Exception:
                    pass

                response_data = CustomerOrderSerializer(order, context={'request': request}).data
        except CheckoutPricingError as error:
            body = {'error': error.detail, 'code': error.code}
            if error.code == 'price_changed':
                try:
                    updated_quote = calculate_checkout(
                        data['items'],
                        data['coupon_code'],
                        user=request.user,
                    )
                    body['preview'] = quote_response(updated_quote)
                except CheckoutPricingError as quote_error:
                    body['error'] = quote_error.detail
                    body['code'] = quote_error.code
                    error.status_code = quote_error.status_code
            return Response(body, status=error.status_code)
        except IntegrityError:
            existing = Order.objects.filter(
                user=request.user,
                idempotency_key=idempotency_key,
            ).first()
            if existing:
                return replay_or_conflict(existing)
            return Response(
                {
                    'error': 'Checkout could not be completed. Please retry with the same attempt key.',
                    'code': 'checkout_conflict',
                },
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        return Response(response_data, status=status.HTTP_201_CREATED)


@method_decorator(never_cache, name='dispatch')
class CustomerOrderListView(generics.ListAPIView):
    """
    GET /api/orders/my-orders/[cite: 1]
    Returns all previous and active orders belonging to the authenticated customer[cite: 1].
    """
    permission_classes = [IsAuthenticated]
    serializer_class = CustomerOrderSerializer

    def get_queryset(self):
        from .services.deletion import finalize_expired_order_deletions

        finalize_expired_order_deletions()
        return (
            Order.objects.filter(user=self.request.user, is_deleted=False)
            .prefetch_related('items__poster', 'status_history')
            .order_by('-created_at', '-pk')
        )


@method_decorator(never_cache, name='dispatch')
class CustomerOrderDetailView(generics.RetrieveAPIView):
    """
    GET /api/orders/my-orders/<pk>/
    Returns detailed order information strictly scoped to the requesting authenticated customer.
    If another customer's pk is accessed, returns 404 (IDOR prevention).
    """
    permission_classes = [IsAuthenticated]
    serializer_class = CustomerOrderSerializer

    def get_queryset(self):
        from .services.deletion import finalize_expired_order_deletions

        finalize_expired_order_deletions()
        return (
            Order.objects.filter(user=self.request.user, is_deleted=False)
            .prefetch_related('items__poster', 'status_history')
        )


@method_decorator(never_cache, name='dispatch')
class CustomerOrderInvoiceView(APIView):
    """
    GET /api/orders/my-orders/<pk>/invoice/
    Allows customer to download/view their own order invoice.
    Strictly verifies ownership: returns 404 if the order does not belong to request.user.
    """
    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        from .services.documents import get_invoice_data, render_invoice_html
        from django.http import HttpResponse

        order = Order.objects.filter(pk=pk, user=request.user, is_deleted=False).first()
        if not order:
            return Response({'error': 'Order not found.'}, status=status.HTTP_404_NOT_FOUND)

        invoice_data = get_invoice_data(order)
        format_param = request.query_params.get('format', 'json').strip().lower()

        if format_param == 'html':
            html_content = render_invoice_html(invoice_data)
            return HttpResponse(html_content, content_type='text/html')

        return Response(invoice_data, status=status.HTTP_200_OK)


@method_decorator(never_cache, name='dispatch')
class CustomerOrderCancelView(APIView):
    """
    POST /api/orders/my-orders/<pk>/cancel/
    Allows customer to cancel their own order within permitted states (PENDING/PROCESSING).
    Strictly verifies ownership: returns 404 if the order does not belong to request.user.
    """
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        from django.utils import timezone
        from utils.security_validation import sanitize_text

        raw_reason = request.data.get('reason', 'Cancelled by customer') if isinstance(request.data, dict) else 'Cancelled by customer'
        if raw_reason is None:
            raw_reason = 'Cancelled by customer'
        if not isinstance(raw_reason, str):
            return Response({'reason': ['Cancellation reason must be text.']}, status=status.HTTP_400_BAD_REQUEST)
        reason = sanitize_text(raw_reason, max_length=1000) or 'Cancelled by customer'

        with transaction.atomic():
            order = (
                Order.objects.select_for_update()
                .filter(pk=pk, user=request.user, is_deleted=False)
                .first()
            )
            if not order:
                return Response({'error': 'Order not found.'}, status=status.HTTP_404_NOT_FOUND)

            if order.status not in ('PENDING', 'PROCESSING'):
                return Response({
                    'error': f'Order cannot be cancelled in its current status ({order.get_status_display()}).'
                }, status=status.HTTP_400_BAD_REQUEST)

            previous_status = order.status
            order.status = 'CANCELLED'
            order.cancelled_at = timezone.now()
            order.cancellation_reason = reason
            update_fields = ['status', 'cancelled_at', 'cancellation_reason', 'updated_at']

            if order.inventory_deducted and not order.inventory_restored:
                items = list(order.items.select_related('poster').order_by('poster_id'))
                poster_ids = sorted({item.poster_id for item in items if item.poster_id})
                posters_by_id = {
                    p.pk: p
                    for p in Poster.objects.select_for_update().filter(pk__in=poster_ids).order_by('pk')
                }
                for item in items:
                    poster = posters_by_id.get(item.poster_id)
                    if not poster:
                        continue
                    poster.stock += item.quantity
                    poster.save(update_fields=['stock', 'updated_at'])
                    StockMovement.objects.create(
                        poster=poster,
                        movement_type='RETURN',
                        quantity_change=item.quantity,
                        running_balance=poster.stock,
                        reason=f'Customer cancelled order #{order.pk}',
                        admin='CUSTOMER',
                        order=order,
                    )
                order.inventory_restored = True
                update_fields.append('inventory_restored')

            order.save(update_fields=update_fields)

            OrderStatusHistory.objects.create(
                order=order,
                previous_status=previous_status,
                new_status='CANCELLED',
                actor_type='CUSTOMER',
                changed_by=request.user.email or request.user.phone or 'Customer',
                customer_visible_note='Order cancelled by customer.'
            )

        return Response({
            'message': 'Your order has been cancelled successfully.',
            'order': CustomerOrderSerializer(order, context={'request': request}).data
        }, status=status.HTTP_200_OK)


class AdminOrderPagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = 'page_size'
    max_page_size = 100


@method_decorator(never_cache, name='dispatch')
class AdminOrderListView(generics.ListAPIView):
    """
    GET /api/orders/admin/orders/[cite: 1]
    Lists all store orders for administration, filtering, and fulfillment triage[cite: 1].
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]
    serializer_class = AdminOrderListSerializer
    pagination_class = AdminOrderPagination

    def get_queryset(self):
        queryset = (
            Order.objects.select_related('user')
            .prefetch_related('items__poster')
            .order_by('-created_at', '-pk')
        )
        status_filter = self.request.query_params.get('status')
        if status_filter:
            allowed_statuses = {choice[0] for choice in Order.STATUS_CHOICES}
            if status_filter not in allowed_statuses:
                raise ValidationError({'status': 'Unsupported order status filter.'})
            queryset = queryset.filter(status=status_filter)

        payment_status_filter = self.request.query_params.get('payment_status', '').strip().upper()
        if payment_status_filter:
            allowed_payment_statuses = {choice[0] for choice in Order.PAYMENT_STATUS_CHOICES}
            if payment_status_filter in allowed_payment_statuses:
                queryset = queryset.filter(payment_status=payment_status_filter)

        search = self.request.query_params.get('search', '').strip()
        if search.startswith('#'):
            search = search[1:]
        if len(search) > 100:
            raise ValidationError({'search': 'Search terms must be 100 characters or fewer.'})
        if search:
            search_filter = (
                Q(full_name__icontains=search)
                | Q(user__full_name__icontains=search)
                | Q(user__email__icontains=search)
                | Q(phone__icontains=search)
                | Q(tracking_number__icontains=search)
            )
            if search.isdecimal():
                search_filter |= Q(pk=int(search))
            queryset = queryset.filter(search_filter).distinct()
        return queryset


@method_decorator(never_cache, name='dispatch')
class AdminOrderDetailView(generics.RetrieveAPIView):
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]
    serializer_class = AdminOrderDetailSerializer

    def get_queryset(self):
        return (
            Order.objects.select_related('user')
            .prefetch_related('items__poster', 'status_history')
        )


@method_decorator(never_cache, name='dispatch')
class AdminOrderUpdateDeliveryView(APIView):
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
            response_data = {'error': error.detail, 'code': error.code}
            if error.field_errors:
                response_data['field_errors'] = error.field_errors
            if error.current_order is not None:
                response_data['current_order'] = AdminOrderDetailSerializer(
                    error.current_order,
                    context={'request': request},
                ).data
            return Response(response_data, status=error.status_code)

        order = result['order']
        audit_recorded = None
        if result['changed_fields']:
            action = (
                'ORDER_CANCELLED'
                if result['cancelled']
                else 'ORDER_STATUS_UPDATED'
                if result['status_changed']
                else 'ORDER_DELIVERY_DETAILS_UPDATED'
            )
            audit_recorded = write_order_audit(
                admin_username=request.admin_user['username'],
                order_id=order.pk,
                action=action,
                previous_status=result['previous_status'],
                new_status=order.status,
                changed_fields=result['changed_fields'],
                client_ip=request.META.get('REMOTE_ADDR'),
            )

        response_data = {
            'order': AdminOrderDetailSerializer(order, context={'request': request}).data,
            'audit': {
                'recorded': audit_recorded,
                'not_required': not result['changed_fields'],
            },
        }
        if result.get('undo_action_id'):
            response_data['message'] = f'Order #{order.pk} cancellation completed.'
            response_data['undo'] = {
                'action_id': result['undo_action_id'],
                'expires_in_seconds': 5,
            }
        if not audit_recorded:
            response_data['audit']['warning'] = (
                'The order update was committed, but its audit record could not be saved. '
                'The administrator audit log requires reconciliation.'
            )
        return Response(response_data, status=status.HTTP_200_OK)