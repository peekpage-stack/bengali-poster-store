from decimal import Decimal, ROUND_HALF_UP

from apps.products.models import Poster


CENT = Decimal('0.01')
MAX_CART_ITEMS = 30
MAX_ITEM_QUANTITY = 20
MAX_CART_QUANTITY = 50
SUPPORTED_SIZES = {'A4'}
SUPPORTED_FRAME_TYPES = {'None'}
SUPPORTED_MAT_TYPES = {'none'}
SUPPORTED_COUPONS = {'PEEL10', 'BENGAL10'}
COUPON_DISCOUNT_RATE = Decimal('0.10')
FREE_SHIPPING_THRESHOLD = Decimal('299.00')
STANDARD_SHIPPING_CHARGE = Decimal('49.00')


class CheckoutPricingError(Exception):
    def __init__(self, detail, *, code='invalid_checkout', status_code=400):
        super().__init__(detail)
        self.detail = detail
        self.code = code
        self.status_code = status_code


def _money(value):
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def calculate_checkout(items, coupon_code='', posters=None):
    if not items:
        raise CheckoutPricingError('Your cart is empty.')
    if len(items) > MAX_CART_ITEMS:
        raise CheckoutPricingError(f'A cart can contain at most {MAX_CART_ITEMS} line items.')

    poster_ids = {item['poster_id'] for item in items}
    poster_map = posters if posters is not None else Poster.objects.in_bulk(poster_ids)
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

    normalized_coupon = coupon_code.strip().upper()
    if normalized_coupon and normalized_coupon not in SUPPORTED_COUPONS:
        raise CheckoutPricingError(
            'This coupon code is not supported.',
            code='unsupported_coupon',
        )

    priced_items = []
    subtotal = Decimal('0.00')
    for item in items:
        poster = poster_map[item['poster_id']]
        unit_price = _money(poster.base_price)
        line_subtotal = _money(unit_price * item['quantity'])
        subtotal += line_subtotal
        priced_items.append({
            'poster_id': poster.id,
            'title': poster.title,
            'size': item['size'],
            'frame_type': item['frame_type'],
            'quantity': item['quantity'],
            'unit_price': unit_price,
            'subtotal': line_subtotal,
        })

    subtotal = _money(subtotal)
    discount = _money(subtotal * COUPON_DISCOUNT_RATE) if normalized_coupon else Decimal('0.00')
    shipping_charge = (
        Decimal('0.00')
        if subtotal >= FREE_SHIPPING_THRESHOLD
        else STANDARD_SHIPPING_CHARGE
    )
    total_amount = _money(subtotal - discount + shipping_charge)

    return {
        'items': priced_items,
        'subtotal': subtotal,
        'shipping_charge': shipping_charge,
        'discount': discount,
        'coupon_code': normalized_coupon,
        'total_amount': total_amount,
        'currency': 'INR',
        'aggregate_quantities': aggregate_quantities,
    }


def quote_response(quote):
    return {
        'items': [
            {
                **item,
                'unit_price': f"{item['unit_price']:.2f}",
                'subtotal': f"{item['subtotal']:.2f}",
            }
            for item in quote['items']
        ],
        'subtotal': f"{quote['subtotal']:.2f}",
        'shipping_charge': f"{quote['shipping_charge']:.2f}",
        'discount': f"{quote['discount']:.2f}",
        'coupon_code': quote['coupon_code'],
        'total_amount': f"{quote['total_amount']:.2f}",
        'currency': quote['currency'],
    }
