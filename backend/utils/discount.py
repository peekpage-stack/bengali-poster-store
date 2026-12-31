"""
Shared Decimal-Precision MRP Discount Calculation Utility
-------------------------------------------------------
Single backend source of truth for computing discount amount, exact percentage,
ROUND_HALF_UP display percentage, and invalid-pricing detection across posters,
merchandise, variants, unified product listings, cart, and checkout.
"""

import logging
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

logger = logging.getLogger(__name__)

CENT = Decimal('0.01')
ZERO = Decimal('0.00')
HUNDRED = Decimal('100')
FOUR_DP = Decimal('0.0001')


def _to_dec(value):
    if value in (None, ''):
        return None
    if isinstance(value, bool):
        return None
    if isinstance(value, Decimal):
        return value if value.is_finite() else None
    try:
        dec = Decimal(str(value).strip())
        return dec if dec.is_finite() else None
    except (InvalidOperation, ValueError, TypeError):
        return None


def calculate_mrp_discount(mrp, selling_price, *, allow_free=True, log_label=''):
    """
    Computes exact MRP vs selling-price discount using Decimal arithmetic and
    ROUND_HALF_UP whole-number percentage rounding.

    Rules:
    - If MRP is None, <= 0, or invalid: no discount.
    - If selling_price is None or < 0: no discount.
    - If selling_price == 0 and not allow_free: no discount.
    - If selling_price == MRP: no discount badge or savings.
    - If selling_price > MRP: invalid pricing flagged (never negative discount).
    """
    mrp_dec = _to_dec(mrp)
    sell_dec = _to_dec(selling_price)

    base = {
        'mrp': mrp_dec.quantize(CENT, rounding=ROUND_HALF_UP) if mrp_dec is not None else None,
        'selling_price': sell_dec.quantize(CENT, rounding=ROUND_HALF_UP) if sell_dec is not None else None,
        'discount_amount': ZERO,
        'discount_percentage_exact': ZERO,
        'discount_percentage': 0,
        'has_discount': False,
        'is_invalid_pricing': False,
    }

    if mrp_dec is None or mrp_dec <= ZERO or sell_dec is None or sell_dec < ZERO:
        return base

    if sell_dec == ZERO and not allow_free:
        return base

    mrp_q = mrp_dec.quantize(CENT, rounding=ROUND_HALF_UP)
    sell_q = sell_dec.quantize(CENT, rounding=ROUND_HALF_UP)
    base['mrp'] = mrp_q
    base['selling_price'] = sell_q

    if sell_q > mrp_q:
        base['is_invalid_pricing'] = True
        if log_label:
            logger.warning(
                "Invalid pricing detected for %s: selling_price (₹%s) exceeds MRP (₹%s).",
                log_label, sell_q, mrp_q,
            )
        return base

    if sell_q == mrp_q:
        return base

    discount_amount = (mrp_q - sell_q).quantize(CENT, rounding=ROUND_HALF_UP)
    pct_exact = ((mrp_q - sell_q) / mrp_q * HUNDRED).quantize(FOUR_DP, rounding=ROUND_HALF_UP)
    pct_display = int(((mrp_q - sell_q) / mrp_q * HUNDRED).quantize(Decimal('1'), rounding=ROUND_HALF_UP))

    base.update({
        'discount_amount': discount_amount,
        'discount_percentage_exact': pct_exact,
        'discount_percentage': pct_display,
        'has_discount': discount_amount > ZERO and pct_display > 0,
    })
    return base
