from decimal import Decimal, ROUND_HALF_UP

from apps.products.models import Poster
from apps.products.pricing_service import (
    PricingCalculationError,
    SUPPORTED_POSTER_SIZE_SET,
    calculate_cart_pricing,
)


CENT = Decimal('0.01')
MAX_CART_ITEMS = 30
MAX_ITEM_QUANTITY = 500
MAX_CART_QUANTITY = 1000
SUPPORTED_SIZES = set(SUPPORTED_POSTER_SIZE_SET)
SUPPORTED_FRAME_TYPES = {'None'}
SUPPORTED_MAT_TYPES = {'none'}
SUPPORTED_COUPONS = {'PEEL10', 'BENGAL10'}
COUPON_DISCOUNT_RATE = Decimal('0.10')
FREE_SHIPPING_THRESHOLD = Decimal('0.00')  # 0 disables automatic free shipping
STANDARD_SHIPPING_CHARGE = Decimal('69.00')


class CheckoutPricingError(Exception):
    def __init__(self, detail, *, code='invalid_checkout', status_code=400):
        super().__init__(detail)
        self.detail = detail
        self.code = code
        self.status_code = status_code


def _money(value):
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def calculate_checkout(items, coupon_code='', posters=None, user=None):
    if not items:
        raise CheckoutPricingError('Your cart is empty.')
    if len(items) > MAX_CART_ITEMS:
        raise CheckoutPricingError(f'A cart can contain at most {MAX_CART_ITEMS} line items.')

    poster_ids = {item['poster_id'] for item in items}
    poster_map = (
        posters
        if posters is not None
        else Poster.objects.prefetch_related('size_pricings__tiers').in_bulk(poster_ids)
    )
    missing_ids = sorted(poster_ids - poster_map.keys())
    if missing_ids:
        raise CheckoutPricingError(
            f"Poster ID {missing_ids[0]} does not exist.",
            code='product_not_found',
            status_code=404,
        )

    aggregate_quantities = {}
    total_quantity = 0
    for item in items:
        quantity = item['quantity']
        if quantity < 1 or quantity > MAX_ITEM_QUANTITY:
            raise CheckoutPricingError(
                f'Quantity must be between 1 and {MAX_ITEM_QUANTITY}.',
                code='invalid_quantity',
            )
        total_quantity += quantity
        aggregate_quantities[item['poster_id']] = (
            aggregate_quantities.get(item['poster_id'], 0) + quantity
        )

        if item['size'] not in SUPPORTED_SIZES:
            raise CheckoutPricingError(
                f"Size '{item['size']}' is not currently supported for checkout.",
                code='unsupported_variant',
            )
        if item['frame_type'] not in SUPPORTED_FRAME_TYPES:
            raise CheckoutPricingError(
                f"Frame type '{item['frame_type']}' is not currently supported for checkout.",
                code='unsupported_variant',
            )
        if item.get('mat_type', 'none') not in SUPPORTED_MAT_TYPES:
            raise CheckoutPricingError(
                'Mat options are not currently supported for checkout.',
                code='unsupported_variant',
            )

    if total_quantity > MAX_CART_QUANTITY:
        raise CheckoutPricingError(
            f'A checkout can contain at most {MAX_CART_QUANTITY} posters.',
            code='invalid_quantity',
        )

    for poster_id, quantity in aggregate_quantities.items():
        poster = poster_map[poster_id]
        if not poster.is_active:
            raise CheckoutPricingError(
                f"'{poster.title}' is no longer available.",
                code='product_unavailable',
                status_code=409,
            )
        if poster.stock < quantity:
            raise CheckoutPricingError(
                f"Only {poster.stock} copies of '{poster.title}' are currently available.",
                code='insufficient_stock',
                status_code=409,
            )

    try:
        cart_pricing = calculate_cart_pricing(
            items,
            posters=poster_map,
            enforce_active=True,
        )
    except PricingCalculationError as exc:
        raise CheckoutPricingError(
            exc.detail,
            code=exc.code,
            status_code=exc.status_code,
        ) from exc

    priced_items = cart_pricing['items']
    subtotal = cart_pricing['subtotal']
    regular_subtotal = cart_pricing['regular_subtotal']
    bulk_savings = cart_pricing['bulk_savings']
    size_groups = cart_pricing['size_groups']
    normalized_coupon = coupon_code.strip().upper()
    discount = Decimal('0.00')
    is_free_shipping_coupon = False
    coupon_obj = None

    if normalized_coupon:
        from apps.promotions.models import Coupon
        from django.utils import timezone

        coupon_db = None
        try:
            coupon_db = Coupon.objects.filter(code__iexact=normalized_coupon).prefetch_related(
                'applicable_products', 'applicable_categories'
            ).first()
        except Exception:
            coupon_db = None

        if coupon_db:
            # 1. Active status check
            if not coupon_db.is_active:
                raise CheckoutPricingError(
                    f"Coupon '{coupon_db.code}' is currently inactive.",
                    code='coupon_inactive',
                )

            # 2. Start date & expiry date check
            now = timezone.now()
            if now < coupon_db.start_date:
                raise CheckoutPricingError(
                    f"Coupon '{coupon_db.code}' promotion has not started yet.",
                    code='coupon_not_started',
                )
            if now > coupon_db.expiry_date:
                raise CheckoutPricingError(
                    f"Coupon '{coupon_db.code}' has expired.",
                    code='coupon_expired',
                )

            # 3. Total usage limit check
            if coupon_db.usage_limit is not None and coupon_db.usage_count >= coupon_db.usage_limit:
                raise CheckoutPricingError(
                    f"Coupon '{coupon_db.code}' has reached its maximum usage limit.",
                    code='coupon_limit_reached',
                )

            # 4. Per-customer usage limit check
            if user and getattr(user, 'is_authenticated', False):
                try:
                    from apps.promotions.models import CouponUsage
                    user_usage_count = CouponUsage.objects.filter(
                        coupon=coupon_db,
                        order__user=user
                    ).count()
                    if user_usage_count >= coupon_db.per_customer_limit:
                        raise CheckoutPricingError(
                            f"You have reached the maximum usage limit ({coupon_db.per_customer_limit}) for coupon '{coupon_db.code}'.",
                            code='coupon_customer_limit_reached',
                        )
                except CheckoutPricingError:
                    raise
                except Exception:
                    pass

            # 5. Product & category restrictions check
            app_prod_ids = set(coupon_db.applicable_products.values_list('id', flat=True))
            app_cat_ids = set(coupon_db.applicable_categories.values_list('id', flat=True))
            has_prod_restrictions = bool(app_prod_ids)
            has_cat_restrictions = bool(app_cat_ids)

            eligible_subtotal = Decimal('0.00')
            for item in priced_items:
                poster = poster_map[item['poster_id']]
                matches_prod = not has_prod_restrictions or (poster.id in app_prod_ids)
                matches_cat = not has_cat_restrictions or (
                    getattr(poster, 'category_fk_id', None) in app_cat_ids
                )
                if matches_prod and matches_cat:
                    eligible_subtotal += item['subtotal']

            if (has_prod_restrictions or has_cat_restrictions) and eligible_subtotal <= Decimal('0.00'):
                raise CheckoutPricingError(
                    f"None of the items in your cart are eligible for coupon '{coupon_db.code}'.",
                    code='coupon_items_not_eligible',
                )

            applicable_base = eligible_subtotal if (has_prod_restrictions or has_cat_restrictions) else subtotal

            # 6. Minimum order amount check
            if subtotal < coupon_db.min_order_amount:
                raise CheckoutPricingError(
                    f"Minimum order amount ₹{coupon_db.min_order_amount} required to use coupon '{coupon_db.code}'.",
                    code='coupon_min_amount',
                )

            # 7. Discount calculation
            if coupon_db.discount_type == 'PERCENTAGE':
                pct = coupon_db.discount_value / Decimal('100.00')
                calc_discount = applicable_base * pct
                if coupon_db.max_discount_amount:
                    calc_discount = min(calc_discount, coupon_db.max_discount_amount)
                discount = _money(calc_discount)
            elif coupon_db.discount_type == 'FIXED':
                calc_discount = min(coupon_db.discount_value, applicable_base)
                if coupon_db.max_discount_amount:
                    calc_discount = min(calc_discount, coupon_db.max_discount_amount)
                discount = _money(calc_discount)
            elif coupon_db.discount_type == 'FREE_SHIPPING':
                discount = Decimal('0.00')
                is_free_shipping_coupon = True

            coupon_obj = coupon_db

        elif normalized_coupon in SUPPORTED_COUPONS:
            # Fallback legacy static coupon
            discount = _money(subtotal * COUPON_DISCOUNT_RATE)
        else:
            raise CheckoutPricingError(
                'This coupon code is not supported.',
                code='unsupported_coupon',
            )

    free_threshold = FREE_SHIPPING_THRESHOLD
    std_shipping = STANDARD_SHIPPING_CHARGE
    try:
        from apps.site_content.models import StoreSettings
        store_cfg = StoreSettings.get_solo()
        free_threshold = store_cfg.free_shipping_threshold
        std_shipping = store_cfg.default_shipping_charge
    except Exception:
        pass

    shipping_charge = (
        Decimal('0.00')
        if (is_free_shipping_coupon or (free_threshold > Decimal('0.00') and subtotal >= free_threshold))
        else std_shipping
    )
    total_amount = _money(max(Decimal('0.00'), subtotal - discount) + shipping_charge)

    return {
        'items': priced_items,
        'size_groups': size_groups,
        'regular_subtotal': regular_subtotal,
        'bulk_savings': bulk_savings,
        'subtotal': subtotal,
        'shipping_charge': shipping_charge,
        'discount': discount,
        'coupon_code': normalized_coupon,
        'coupon_obj': coupon_obj,
        'total_amount': total_amount,
        'currency': 'INR',
        'aggregate_quantities': aggregate_quantities,
    }


def quote_response(quote):
    return {
        'items': [
            {
                **item,
                'regular_unit_price': f"{item.get('regular_unit_price', item['unit_price']):.2f}",
                'unit_price': f"{item['unit_price']:.2f}",
                'regular_subtotal': f"{item.get('regular_subtotal', item['subtotal']):.2f}",
                'subtotal': f"{item['subtotal']:.2f}",
                'bulk_savings': f"{item.get('bulk_savings', Decimal('0.00')):.2f}",
                'discount_percent': f"{item.get('discount_percent', Decimal('0.00')):.2f}",
            }
            for item in quote['items']
        ],
        'size_groups': quote.get('size_groups', {}),
        'regular_subtotal': f"{quote.get('regular_subtotal', quote['subtotal']):.2f}",
        'bulk_savings': f"{quote.get('bulk_savings', Decimal('0.00')):.2f}",
        'subtotal': f"{quote['subtotal']:.2f}",
        'shipping_charge': f"{quote['shipping_charge']:.2f}",
        'discount': f"{quote['discount']:.2f}",
        'coupon_code': quote['coupon_code'],
        'total_amount': f"{quote['total_amount']:.2f}",
        'currency': quote['currency'],
    }
