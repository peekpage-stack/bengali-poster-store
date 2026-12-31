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

from .models import (
    EXACT_PURCHASE_CONSENT_TEXT,
    Order,
    OrderItem,
    OrderStatusHistory,
    OrderTermsAcceptance,
    OrderShippingAddressSnapshot,
    get_current_terms_policy_snapshot,
)
from apps.accounts.models import CustomerAddress, MAX_SAVED_ADDRESSES_PER_CUSTOMER
from apps.accounts.address_views import find_matching_address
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

        serializer = CreateOrderSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        data = serializer.validated_data
        from apps.payments.models import PaymentSettings, PaymentTransaction
        pay_cfg = PaymentSettings.get_settings()
        if not pay_cfg.cod_enabled and not pay_cfg.prepaid_enabled:
            return Response(
                {
                    'error': 'Orders cannot be placed right now because all payment methods are temporarily disabled.',
                    'code': 'payments_disabled',
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        selected_payment_method = (data.get('payment_method') or '').strip().upper()
        if not selected_payment_method:
            selected_payment_method = 'RAZORPAY' if pay_cfg.prepaid_enabled else 'COD'
        if selected_payment_method == 'COD' and not pay_cfg.cod_enabled:
            return Response(
                {
                    'error': 'Cash on Delivery (COD) is currently unavailable. Please choose Prepaid payment.',
                    'code': 'cod_disabled',
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        if selected_payment_method == 'RAZORPAY' and not pay_cfg.prepaid_enabled:
            return Response(
                {
                    'error': 'Online prepaid payments are currently unavailable. Please choose Cash on Delivery.',
                    'code': 'prepaid_disabled',
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        idempotency_key = request.headers.get('Idempotency-Key', '').strip()
        if not re.fullmatch(r'[A-Za-z0-9._:-]{8,128}', idempotency_key):
            return Response(
                {
                    'error': 'A valid Idempotency-Key header is required.',
                    'code': 'invalid_idempotency_key',
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Resolve shipping address from saved_address_id (owner-scoped) or submitted fields
        source_address_id = None
        addr_full_name = data['full_name']
        addr_phone = data['phone']
        addr_alt_phone = data.get('alternate_phone', '')
        addr_house_flat = data.get('house_flat', '')
        addr_street_area = data['address']
        addr_landmark = data.get('landmark', '')
        addr_city = data['city']
        addr_district = data.get('district', '')
        addr_state = data.get('state', '')
        addr_pincode = data['pincode']
        addr_country = data.get('country', 'India') or 'India'
        addr_type = data.get('address_type', '')

        if data.get('saved_address_id'):
            saved_addr = CustomerAddress.objects.filter(
                pk=data['saved_address_id'],
                user=request.user,
            ).first()
            if not saved_addr:
                return Response(
                    {'error': 'Selected saved address was not found.', 'code': 'address_not_found'},
                    status=status.HTTP_404_NOT_FOUND,
                )
            source_address_id = saved_addr.id
            addr_full_name = saved_addr.full_name
            addr_phone = saved_addr.phone
            addr_alt_phone = saved_addr.alternate_phone
            addr_house_flat = saved_addr.house_flat
            addr_street_area = saved_addr.street_area
            addr_landmark = saved_addr.landmark
            addr_city = saved_addr.city
            addr_district = saved_addr.district
            addr_state = saved_addr.state
            addr_pincode = saved_addr.pincode
            addr_country = saved_addr.country or 'India'
            addr_type = saved_addr.address_type

        formatted_parts = [addr_house_flat, addr_street_area]
        if addr_landmark:
            formatted_parts.append(f'Near {addr_landmark}')
        if addr_district and addr_district.lower() != addr_city.lower():
            formatted_parts.append(addr_district)
        if addr_state:
            formatted_parts.append(addr_state)
        formatted_addr_str = ', '.join(p.strip() for p in formatted_parts if p and p.strip()) or addr_street_area

        fingerprint_data = {
            'submitted_payload': request.data,
            'full_name': addr_full_name,
            'phone': addr_phone,
            'address': formatted_addr_str,
            'city': addr_city,
            'pincode': addr_pincode,
            'coupon_code': data['coupon_code'].strip().upper(),
            'payment_method': selected_payment_method,
            'expected_total': f"{data['expected_total']:.2f}",
            'terms_accepted': True,
            'items': [
                {
                    'product_type': item.get('product_type', 'POSTER'),
                    'poster_id': item.get('poster_id'),
                    'merchandise_product_id': item.get('merchandise_product_id'),
                    'merchandise_variant_id': item.get('merchandise_variant_id'),
                    'bundle_collection_id': item.get('bundle_collection_id'),
                    'is_bundle': bool(item.get('is_bundle', False)),
                    'size': item['size'],
                    'is_framed': bool(item.get('is_framed', False)),
                    'frame_type': item['frame_type'],
                    'mat_type': item['mat_type'],
                    'custom_option_id': item.get('custom_option_id'),
                    'collection_id': item.get('collection_id'),
                    'collection_option_name': item.get('collection_option_name', ''),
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
                from apps.products.models import Collection as BundleCollection
                from apps.merchandise.models import MerchandiseProduct, MerchandiseProductVariant, MerchandiseStockMovement
                poster_ids_set = {
                    int(item['poster_id'])
                    for item in data['items']
                    if item.get('poster_id') and str(item.get('product_type', 'POSTER')).upper() != 'MERCHANDISE'
                }
                merch_ids_set = {
                    int(item['merchandise_product_id'])
                    for item in data['items']
                    if item.get('merchandise_product_id')
                }
                merch_var_ids_set = {
                    int(item['merchandise_variant_id'])
                    for item in data['items']
                    if item.get('merchandise_variant_id')
                }
                bundle_col_ids = {
                    int(item.get('bundle_collection_id') or item.get('collection_id'))
                    for item in data['items']
                    if item.get('bundle_collection_id') or (item.get('is_bundle') and item.get('collection_id'))
                }
                if bundle_col_ids:
                    for col in BundleCollection.objects.filter(pk__in=bundle_col_ids).prefetch_related('items'):
                        for ci in col.items.all():
                            poster_ids_set.add(ci.poster_id)
                poster_ids = sorted(poster_ids_set)
                locked_posters = list(
                    Poster.objects.select_for_update(of=('self',))
                    .select_related('pricing_profile')
                    .prefetch_related('size_pricings__tiers', 'materials', 'custom_pricing_options', 'pricing_profile__sizes__tiers')
                    .filter(pk__in=poster_ids)
                    .order_by('pk')
                ) if poster_ids else []
                poster_map = {poster.pk: poster for poster in locked_posters}

                locked_merch = list(
                    MerchandiseProduct.objects.select_for_update()
                    .prefetch_related('images', 'variants')
                    .filter(pk__in=sorted(merch_ids_set))
                    .order_by('pk')
                ) if merch_ids_set else []
                merch_map = {m.pk: m for m in locked_merch}

                locked_vars = list(
                    MerchandiseProductVariant.objects.select_for_update(of=('self',))
                    .select_related('product')
                    .filter(pk__in=sorted(merch_var_ids_set))
                    .order_by('pk')
                ) if merch_var_ids_set else []
                variant_map = {v.pk: v for v in locked_vars}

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
                    merch_products=merch_map,
                    merch_variants=variant_map,
                )
                if data['expected_total'] != quote['total_amount']:
                    raise CheckoutPricingError(
                        'The checkout total changed. Review the updated quote before placing the order.',
                        code='price_changed',
                        status_code=409,
                    )

                order = Order.objects.create(
                    user=request.user,
                    full_name=addr_full_name,
                    phone=addr_phone,
                    alternate_phone=addr_alt_phone,
                    house_flat=addr_house_flat,
                    address=formatted_addr_str,
                    landmark=addr_landmark,
                    city=addr_city,
                    district=addr_district,
                    state=addr_state,
                    pincode=addr_pincode,
                    country=addr_country,
                    address_type=addr_type,
                    source_address_id=source_address_id,
                    total_amount=quote['total_amount'],
                    shipping_charge=quote['shipping_charge'],
                    shipping_rule=quote.get('shipping_rule', 'FLAT_RATE'),
                    discount_amount=quote['discount'],
                    total_mrp=quote.get('total_mrp', quote['subtotal']),
                    product_discount_amount=quote.get('product_discount', 0),
                    total_savings=quote.get('total_savings', quote['discount']),
                    coupon_code=quote['coupon_code'],
                    payment_method=selected_payment_method,
                    payment_status='PENDING',
                    idempotency_key=idempotency_key,
                    checkout_fingerprint=fingerprint,
                    status='PENDING',
                    inventory_deducted=True,
                )

                # For COD orders, create a pending COD PaymentTransaction immediately (never create Razorpay order)
                if selected_payment_method == 'COD':
                    PaymentTransaction.objects.get_or_create(
                        order=order,
                        payment_method='COD',
                        defaults={
                            'transaction_id': f"COD-{order.order_number or order.pk}",
                            'payment_gateway': 'COD',
                            'amount': order.total_amount,
                            'currency': 'INR',
                            'status': 'PENDING',
                            'verification_status': 'UNVERIFIED',
                        },
                    )

                # Store independent immutable shipping address snapshot (never a live FK)
                OrderShippingAddressSnapshot.objects.create(
                    order=order,
                    source_address_id=source_address_id,
                    full_name=addr_full_name,
                    phone=addr_phone,
                    alternate_phone=addr_alt_phone,
                    house_flat=addr_house_flat,
                    street_area=addr_street_area,
                    landmark=addr_landmark,
                    city=addr_city,
                    district=addr_district,
                    state=addr_state,
                    pincode=addr_pincode,
                    country=addr_country,
                    address_type=addr_type,
                    formatted_address=formatted_addr_str,
                )

                # Optionally save a NEW address to customer address book (never duplicates, max 3 enforced)
                if data.get('save_address') and not source_address_id:
                    candidate = {
                        'full_name': addr_full_name,
                        'phone': addr_phone,
                        'house_flat': addr_house_flat,
                        'street_area': addr_street_area,
                        'city': addr_city,
                        'state': addr_state,
                        'pincode': addr_pincode,
                    }
                    if not find_matching_address(request.user, candidate):
                        addr_count = CustomerAddress.objects.filter(user=request.user).count()
                        if addr_count < MAX_SAVED_ADDRESSES_PER_CUSTOMER:
                            CustomerAddress.objects.create(
                                user=request.user,
                                full_name=addr_full_name,
                                phone=addr_phone,
                                alternate_phone=addr_alt_phone,
                                house_flat=addr_house_flat,
                                street_area=addr_street_area,
                                landmark=addr_landmark,
                                city=addr_city,
                                district=addr_district,
                                state=addr_state or addr_city,
                                pincode=addr_pincode,
                                country=addr_country,
                                address_type=addr_type or 'HOME',
                                is_default=(addr_count == 0),
                            )

                if quote.get('coupon_obj'):
                    from django.db.models import F
                    from apps.promotions.models import Coupon, CouponUsage

                    locked_coupon = Coupon.objects.select_for_update().get(pk=quote['coupon_obj'].pk)
                    if not locked_coupon.is_active:
                        raise CheckoutPricingError(
                            f"Coupon '{locked_coupon.code}' is no longer active.",
                            code='coupon_inactive',
                            status_code=409,
                        )
                    if locked_coupon.usage_limit is not None and locked_coupon.usage_count >= locked_coupon.usage_limit:
                        raise CheckoutPricingError(
                            f"Coupon '{locked_coupon.code}' has reached its maximum usage limit.",
                            code='coupon_limit_reached',
                            status_code=409,
                        )
                    user_used = CouponUsage.objects.filter(
                        coupon=locked_coupon,
                        order__user=request.user,
                    ).exclude(order__status='CANCELLED').count()
                    if user_used >= locked_coupon.per_customer_limit:
                        raise CheckoutPricingError(
                            f"You have reached the maximum usage limit ({locked_coupon.per_customer_limit}) for coupon '{locked_coupon.code}'.",
                            code='coupon_customer_limit_reached',
                            status_code=409,
                        )
                    CouponUsage.objects.create(coupon=locked_coupon, order=order)
                    Coupon.objects.filter(pk=locked_coupon.pk).update(usage_count=F('usage_count') + 1)

                OrderStatusHistory.objects.create(
                    order=order,
                    previous_status='',
                    new_status='PENDING',
                    actor_type='CUSTOMER',
                    changed_by=str(request.user.pk),
                )

                # Store immutable, versioned Terms & Conditions + Purchase Consent record
                # using strictly server-generated timestamp, exact wording snapshot & policy revision.
                policy_snapshot = get_current_terms_policy_snapshot()
                OrderTermsAcceptance.objects.create(
                    order=order,
                    customer=request.user,
                    accepted=True,
                    purchase_consent_accepted=True,
                    consent_text=EXACT_PURCHASE_CONSENT_TEXT,
                    policy_version=policy_snapshot['policy_version'],
                    policy_effective_date=policy_snapshot['policy_effective_date'],
                    policy_revision_hash=policy_snapshot['policy_revision_hash'],
                    ip_address=request.META.get('REMOTE_ADDR') or None,
                )

                for item in quote['items']:
                    if item.get('product_type') == 'MERCHANDISE':
                        mp = merch_map[item['merchandise_product_id']]
                        mv = variant_map.get(item['merchandise_variant_id']) if item.get('merchandise_variant_id') else None
                        OrderItem.objects.create(
                            order=order,
                            product_type=OrderItem.PRODUCT_TYPE_MERCHANDISE,
                            poster=None,
                            merchandise_product=mp,
                            merchandise_variant=mv,
                            merchandise_variant_snapshot=item.get('merchandise_variant_snapshot') or {},
                            merchandise_sku=item.get('merchandise_sku', mp.sku),
                            poster_title=item.get('poster_title') or mp.title,
                            size=(item.get('size') or 'Standard')[:20],
                            dimensions='',
                            is_framed=False,
                            frame_type='None',
                            frame_price=0,
                            custom_option_name=item.get('custom_option_name', '')[:100],
                            pricing_source='MERCHANDISE',
                            selected_image_url=item.get('selected_image_url', ''),
                            pricing_mode='MERCHANDISE',
                            mrp_unit_price=item.get('mrp_unit_price', item['unit_price']),
                            mrp_subtotal=item.get('mrp_subtotal', item['subtotal']),
                            regular_unit_price=item.get('regular_unit_price', item['unit_price']),
                            price=item['unit_price'],
                            applied_tier_label=item.get('applied_tier_label', 'Fixed Price')[:100],
                            discount_amount=item.get('bulk_savings', 0),
                            total_price=item['subtotal'],
                            quantity=item['quantity'],
                        )
                        continue

                    poster = poster_map[item['poster_id']]
                    OrderItem.objects.create(
                        order=order,
                        product_type=(
                            OrderItem.PRODUCT_TYPE_COLLECTION if item.get('is_bundle') else OrderItem.PRODUCT_TYPE_POSTER
                        ),
                        poster=poster,
                        poster_title=item.get('poster_title') or poster.title,
                        size=item['size'],
                        dimensions=item.get('dimensions', ''),
                        is_framed=bool(item.get('is_framed', False)),
                        frame_type=item['frame_type'],
                        frame_price=item.get('frame_price', 0),
                        custom_option_name=item.get('custom_option_name', ''),
                        pricing_source=item.get('pricing_source', ''),
                        pricing_profile_id=item.get('pricing_profile_id'),
                        pricing_profile_name=item.get('pricing_profile_name', ''),
                        collection_id=item.get('collection_id'),
                        collection_name=item.get('collection_name', ''),
                        materials_snapshot=item.get('materials_snapshot', ''),
                        selected_image_url=item.get('selected_image_url', ''),
                        collection_description_snapshot=item.get('collection_description_snapshot', ''),
                        is_bundle=bool(item.get('is_bundle', False)),
                        bundle_collection_id=item.get('bundle_collection_id'),
                        bundle_item_count=int(item.get('bundle_item_count', 0) or 0),
                        bundle_products_snapshot=item.get('bundle_products_snapshot') or [],
                        pricing_mode=item.get('pricing_mode', 'STANDARD'),
                        mrp_unit_price=item.get('mrp_unit_price', item['unit_price']),
                        mrp_subtotal=item.get('mrp_subtotal', item['subtotal']),
                        regular_unit_price=item.get('regular_unit_price', item['unit_price']),
                        price=item['unit_price'],
                        applied_tier_label=item.get('applied_tier_label', ''),
                        applied_tier_min_qty=item.get('applied_tier_min_qty'),
                        applied_tier_max_qty=item.get('applied_tier_max_qty'),
                        discount_amount=item.get('bulk_savings', 0),
                        total_price=item['subtotal'],
                        quantity=item['quantity'],
                    )

                for (mpid, mvid), quantity in quote.get('merch_aggregate_quantities', {}).items():
                    mp = merch_map[mpid]
                    if mvid:
                        mv = variant_map[mvid]
                        mv.stock_quantity -= quantity
                        mv.save(update_fields=['stock_quantity', 'updated_at'])
                        MerchandiseStockMovement.objects.create(
                            product=mp,
                            variant=mv,
                            movement_type='SALE',
                            quantity_change=-quantity,
                            running_balance=mv.stock_quantity,
                            reason=f"Order #{order.pk} checkout",
                            admin='SYSTEM',
                            order=order,
                        )
                    else:
                        mp.stock_quantity -= quantity
                        mp.save(update_fields=['stock_quantity', 'updated_at'])
                        MerchandiseStockMovement.objects.create(
                            product=mp,
                            movement_type='SALE',
                            quantity_change=-quantity,
                            running_balance=mp.stock_quantity,
                            reason=f"Order #{order.pk} checkout",
                            admin='SYSTEM',
                            order=order,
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
                        f"New Order {order.order_number or f'#{order.pk}'} placed",
                        f"{order.full_name} placed an order for ₹{order.total_amount} ({len(quote['items'])} line items).",
                        actor=str(request.user.pk),
                        related_order=order,
                        related_customer=request.user,
                        metadata={'total_amount': str(order.total_amount), 'payment_method': order.payment_method},
                    )
                except Exception:
                    pass

                # Optional transactional notification to guardian of under-18 customer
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
    GET /api/orders/my-orders/<pk_or_order_number>/
    Returns detailed order information strictly scoped to the requesting authenticated customer.
    If another customer's order is accessed, returns 404 (IDOR prevention).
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

    def get_object(self):
        from django.http import Http404
        raw = str(self.kwargs.get('pk') or '').strip()
        qs = self.get_queryset()
        obj = qs.filter(pk=int(raw)).first() if raw.isdigit() else qs.filter(order_number__iexact=raw).first()
        if not obj:
            raise Http404('Order not found.')
        return obj

    def patch(self, request, *args, **kwargs):
        return Response(
            {
                'error': 'Customers cannot modify the delivery address or details of a placed order.',
                'code': 'order_immutable_for_customer',
            },
            status=status.HTTP_403_FORBIDDEN,
        )

    def put(self, request, *args, **kwargs):
        return self.patch(request, *args, **kwargs)


@method_decorator(never_cache, name='dispatch')
class CustomerOrderInvoiceView(APIView):
    """
    GET /api/orders/my-orders/<pk_or_order_number>/invoice/?format=pdf|html|json
    Allows customer to download/view their own order invoice.
    Strictly verifies ownership: returns 404 if the order does not belong to request.user.
    """
    permission_classes = [IsAuthenticated]

    def perform_content_negotiation(self, request, force=False):
        fmt = request.query_params.get('format', '').strip().lower()
        if fmt in ('pdf', 'html'):
            from rest_framework.renderers import BaseRenderer
            class PassthroughRenderer(BaseRenderer):
                media_type = 'application/pdf' if fmt == 'pdf' else 'text/html'
                format = fmt
                def render(self, data, accepted_media_type=None, renderer_context=None):
                    return data
            return PassthroughRenderer(), fmt
        return super().perform_content_negotiation(request, force=force)

    def get(self, request, pk):
        from .services.documents import get_invoice_data, render_invoice_html
        from .services.pdf_invoice import generate_invoice_pdf_bytes
        from django.http import HttpResponse

        raw = str(pk or '').strip()
        qs = Order.objects.filter(user=request.user, is_deleted=False)
        order = qs.filter(pk=int(raw)).first() if raw.isdigit() else qs.filter(order_number__iexact=raw).first()
        if not order:
            return Response({'error': 'Order not found.'}, status=status.HTTP_404_NOT_FOUND)

        invoice_data = get_invoice_data(order)
        format_param = request.query_params.get('format', 'json').strip().lower()

        if format_param == 'pdf':
            pdf_bytes = generate_invoice_pdf_bytes(invoice_data)
            safe_ref = (order.order_number or f'ORDER-{order.pk}').replace('/', '-').replace(' ', '_')
            resp = HttpResponse(pdf_bytes, content_type='application/pdf')
            resp['Content-Disposition'] = f'attachment; filename="PeekPage_Invoice_{safe_ref}.pdf"'
            resp['X-Content-Type-Options'] = 'nosniff'
            return resp

        if format_param == 'html':
            html_content = render_invoice_html(invoice_data)
            return HttpResponse(html_content, content_type='text/html; charset=utf-8')

        return Response(invoice_data, status=status.HTTP_200_OK)


@method_decorator(never_cache, name='dispatch')
class CustomerOrderCancelView(APIView):
    """
    POST /api/orders/my-orders/<pk_or_order_number>/cancel/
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

        raw = str(pk or '').strip()
        with transaction.atomic():
            base_qs = Order.objects.select_for_update().filter(user=request.user, is_deleted=False)
            order = (
                base_qs.filter(pk=int(raw)).first()
                if raw.isdigit()
                else base_qs.filter(order_number__iexact=raw).first()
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
                restore_qty_map = {}
                for item in items:
                    if item.is_bundle and isinstance(item.bundle_products_snapshot, list) and item.bundle_products_snapshot:
                        for entry in item.bundle_products_snapshot:
                            bp_id = entry.get('poster_id')
                            if bp_id:
                                restore_qty_map[int(bp_id)] = restore_qty_map.get(int(bp_id), 0) + item.quantity
                    elif item.poster_id:
                        restore_qty_map[item.poster_id] = restore_qty_map.get(item.poster_id, 0) + item.quantity
                poster_ids = sorted(restore_qty_map.keys())
                posters_by_id = {
                    p.pk: p
                    for p in Poster.objects.select_for_update().filter(pk__in=poster_ids).order_by('pk')
                }
                for pid, qty_to_restore in restore_qty_map.items():
                    poster = posters_by_id.get(pid)
                    if not poster:
                        continue
                    poster.stock += qty_to_restore
                    poster.save(update_fields=['stock', 'updated_at'])
                    StockMovement.objects.create(
                        poster=poster,
                        movement_type='RETURN',
                        quantity_change=qty_to_restore,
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