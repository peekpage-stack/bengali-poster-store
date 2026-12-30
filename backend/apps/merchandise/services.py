"""
Merchandise Pricing & Inventory Validation Service
--------------------------------------------------
Completely independent of poster global pricing profiles and quantity tiers.
Single authoritative source of truth for merchandise prices, discounts, and stock checks.
"""

from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, Optional

from .models import MerchandiseProduct, MerchandiseProductVariant

CENT = Decimal('0.01')


class MerchandisePricingError(Exception):
    def __init__(self, detail: str, *, code: str = 'invalid_merchandise', status_code: int = 400):
        super().__init__(detail)
        self.detail = detail
        self.code = code
        self.status_code = status_code


def money(value: Any) -> Decimal:
    return Decimal(str(value)).quantize(CENT, rounding=ROUND_HALF_UP)


def resolve_merchandise_price(
    product: MerchandiseProduct,
    *,
    variant: Optional[MerchandiseProductVariant] = None,
    quantity: int = 1,
    enforce_active: bool = True,
    enforce_stock: bool = True,
) -> Dict[str, Any]:
    """
    Validates availability, variation validity, and stock, then returns
    authoritative server-side Decimal pricing for a merchandise line item.
    """
    try:
        qty = int(quantity)
    except (TypeError, ValueError):
        raise MerchandisePricingError('Quantity must be a positive whole number.', code='invalid_quantity')
    if isinstance(quantity, bool) or qty < 1:
        raise MerchandisePricingError('Quantity must be at least 1.', code='invalid_quantity')

    if enforce_active and (not product.is_active or product.is_archived):
        raise MerchandisePricingError(
            f"'{product.title}' is currently unavailable.",
            code='product_unavailable',
            status_code=409,
        )

    if product.has_variants:
        if variant is None:
            raise MerchandisePricingError(
                f"Please select a variation for '{product.title}'.",
                code='variant_required',
                status_code=400,
            )
        if variant.product_id != product.id:
            raise MerchandisePricingError(
                'Selected variation does not belong to this merchandise product.',
                code='invalid_variant',
                status_code=400,
            )
        if enforce_active and not variant.is_active:
            raise MerchandisePricingError(
                f"Selected option for '{product.title}' is currently unavailable.",
                code='variant_unavailable',
                status_code=409,
            )
        available_stock = variant.stock_quantity
        unit_price = money(variant.price if (variant.price is not None and variant.price > Decimal('0.00')) else product.selling_price)
        orig_raw = variant.original_price if (variant.original_price is not None and variant.original_price > Decimal('0.00')) else product.original_price
        sku = variant.sku or product.sku
        variant_options = variant.options if isinstance(variant.options, dict) else {}
        variant_label = variant.format_options_label()
    else:
        if variant is not None:
            raise MerchandisePricingError(
                f"'{product.title}' does not use variations.",
                code='invalid_variant',
                status_code=400,
            )
        available_stock = product.stock_quantity
        unit_price = money(product.selling_price)
        orig_raw = product.original_price
        sku = product.sku
        variant_options = {}
        variant_label = ''

    if enforce_stock and available_stock < qty:
        if available_stock <= 0:
            raise MerchandisePricingError(
                f"'{product.title}'{f' ({variant_label})' if variant_label else ''} is currently out of stock.",
                code='out_of_stock',
                status_code=409,
            )
        raise MerchandisePricingError(
            f"Only {available_stock} unit(s) of '{product.title}'{f' ({variant_label})' if variant_label else ''} are available.",
            code='insufficient_stock',
            status_code=409,
        )

    original_price = money(orig_raw) if (orig_raw is not None and money(orig_raw) > unit_price) else unit_price
    has_discount = original_price > unit_price
    regular_total = money(original_price * qty)
    total_price = money(unit_price * qty)
    savings = money(max(Decimal('0.00'), regular_total - total_price))
    discount_percent = (
        ((original_price - unit_price) / original_price * Decimal('100')).quantize(CENT, rounding=ROUND_HALF_UP)
        if has_discount and original_price > Decimal('0.00')
        else Decimal('0.00')
    )

    primary_image_url = ''
    if variant is not None and variant.image:
        try:
            primary_image_url = variant.image.url
        except ValueError:
            primary_image_url = ''
    if not primary_image_url:
        img_obj = product.images.order_by('-is_primary', 'display_order', 'id').first()
        if img_obj and img_obj.image:
            try:
                primary_image_url = img_obj.image.url
            except ValueError:
                primary_image_url = ''

    return {
        'product_type': 'MERCHANDISE',
        'merchandise_product_id': product.id,
        'merchandise_variant_id': variant.id if variant is not None else None,
        'title': product.title,
        'slug': product.slug,
        'sku': sku,
        'variant_options': variant_options,
        'variant_label': variant_label,
        'quantity': qty,
        'available_stock': available_stock,
        'in_stock': available_stock > 0,
        'regular_unit_price': original_price,
        'unit_price': unit_price,
        'regular_total': regular_total,
        'total_price': total_price,
        'subtotal': total_price,
        'savings': savings,
        'discount_percent': discount_percent,
        'has_discount': has_discount,
        'selected_image_url': primary_image_url,
        'currency': 'INR',
    }


def calculate_merchandise_quote(
    product_or_id: Any,
    *,
    variant_id: Any = None,
    quantity: int = 1,
) -> Dict[str, Any]:
    """JSON-ready quote helper for POST /api/merchandise/calculate-price/ and POST /api/pricing/calculate/."""
    if isinstance(product_or_id, MerchandiseProduct):
        product = product_or_id
    else:
        try:
            pid = int(product_or_id)
        except (TypeError, ValueError):
            raise MerchandisePricingError('Invalid merchandise product ID.', code='invalid_product_id')
        product = (
            MerchandiseProduct.objects.prefetch_related('images', 'variants')
            .filter(pk=pid)
            .first()
        )
        if not product:
            raise MerchandisePricingError('Merchandise product not found.', code='product_not_found', status_code=404)

    variant = None
    if variant_id not in (None, ''):
        try:
            vid = int(variant_id)
        except (TypeError, ValueError):
            raise MerchandisePricingError('Invalid variation ID.', code='invalid_variant')
        variant = MerchandiseProductVariant.objects.filter(pk=vid, product=product).first()
        if not variant:
            raise MerchandisePricingError('Selected variation does not exist.', code='invalid_variant', status_code=404)

    res = resolve_merchandise_price(product, variant=variant, quantity=quantity, enforce_active=True, enforce_stock=True)
    return {
        **res,
        'regular_unit_price': f"{res['regular_unit_price']:.2f}",
        'unit_price': f"{res['unit_price']:.2f}",
        'regular_total': f"{res['regular_total']:.2f}",
        'total_price': f"{res['total_price']:.2f}",
        'subtotal': f"{res['subtotal']:.2f}",
        'savings': f"{res['savings']:.2f}",
        'discount_percent': f"{res['discount_percent']:.2f}",
    }
