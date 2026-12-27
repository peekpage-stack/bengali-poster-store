from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from apps.products.models import Collection, Poster
from apps.products.pricing_service import (
    PricingCalculationError,
    SUPPORTED_POSTER_SIZE_SET,
    calculate_cart_pricing,
)
from apps.products.pricing_profiles_service import (
    ProfilePricingError,
    get_default_frame_type_name,
    resolve_single_line_price,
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


def _safe_dec(value):
    if value in (None, ''):
        return None
    try:
        dec = Decimal(str(value).strip())
    except (InvalidOperation, ValueError, TypeError):
        return None
    return dec if dec.is_finite() and dec >= Decimal('0.00') else None


def _resolve_bundle_line(col, *, norm_size, wants_frame, qty, posters_in_bundle):
    """Authoritative server-side pricing for an independent collection bundle."""
    if not col.is_bundle:
        raise CheckoutPricingError(
            f"Collection '{col.name_en}' is not configured as a purchasable bundle.",
            code='bundle_not_available',
            status_code=409,
        )
    if not posters_in_bundle:
        raise CheckoutPricingError(
            f"Collection bundle '{col.name_en}' has no active posters available.",
            code='bundle_empty',
            status_code=409,
        )

    size_map = col.bundle_size_prices if isinstance(col.bundle_size_prices, dict) else {}
    norm_map = {str(k).strip().upper(): v for k, v in size_map.items() if isinstance(v, dict)}
    size_entry = norm_map.get(norm_size)

    if norm_map and size_entry is not None and size_entry.get('is_enabled') is False:
        raise CheckoutPricingError(
            f"Size '{norm_size}' is not enabled for collection bundle '{col.name_en}'.",
            code='bundle_size_unavailable',
            status_code=400,
        )

    allow_framed = bool(col.allow_framed)
    allow_unframed = bool(col.allow_unframed)
    if size_entry is not None:
        if 'allow_framed' in size_entry:
            allow_framed = allow_framed and bool(size_entry.get('allow_framed'))
        if 'allow_unframed' in size_entry:
            allow_unframed = allow_unframed and bool(size_entry.get('allow_unframed'))

    if wants_frame and not allow_framed:
        raise CheckoutPricingError(
            f"Framed option is not available for '{col.name_en}' ({norm_size}).",
            code='bundle_frame_unavailable',
            status_code=400,
        )
    if (not wants_frame) and not allow_unframed:
        raise CheckoutPricingError(
            f"Unframed option is not available for '{col.name_en}' ({norm_size}).",
            code='bundle_unframed_unavailable',
            status_code=400,
        )

    sum_individual = _money(sum((p.base_price or Decimal('0.00')) for p in posters_in_bundle))
    fallback_base = _money(col.bundle_price) if (col.bundle_price is not None and col.bundle_price > Decimal('0.00')) else sum_individual
    if col.bundle_price is None and col.discount_percent and col.discount_percent > Decimal('0.00'):
        disc = (fallback_base * col.discount_percent / Decimal('100.00'))
        fallback_base = _money(max(Decimal('0.00'), fallback_base - disc))

    unit_price = None
    frame_component = Decimal('0.00')
    dimensions = ''
    if size_entry is not None:
        dimensions = str(size_entry.get('dimensions') or '').strip()
        if wants_frame:
            framed_val = _safe_dec(size_entry.get('framed'))
            unframed_val = _safe_dec(size_entry.get('unframed'))
            frame_addon = _safe_dec(size_entry.get('frame_price'))
            if framed_val is not None and framed_val > Decimal('0.00'):
                unit_price = _money(framed_val)
                frame_component = _money(max(Decimal('0.00'), unit_price - (unframed_val or fallback_base)))
            elif frame_addon is not None:
                base_for_frame = unframed_val if (unframed_val is not None and unframed_val > Decimal('0.00')) else fallback_base
                unit_price = _money(base_for_frame + frame_addon)
                frame_component = _money(frame_addon)
        else:
            unframed_val = _safe_dec(size_entry.get('unframed'))
            if unframed_val is not None and unframed_val > Decimal('0.00'):
                unit_price = _money(unframed_val)

    if unit_price is None:
        unit_price = fallback_base

    if unit_price <= Decimal('0.00'):
        raise CheckoutPricingError(
            f"Collection bundle '{col.name_en}' does not have a valid selling price configured.",
            code='bundle_price_missing',
            status_code=409,
        )

    bundle_mats = [m.name for m in col.bundle_materials.filter(is_active=True).order_by('display_order', 'name')]
    snapshot_products = []
    for p in posters_in_bundle:
        img_url = ''
        img_field = p.framed_image if (wants_frame and getattr(p, 'framed_image', None)) else p.image
        if img_field:
            try:
                img_url = img_field.url
            except ValueError:
                img_url = ''
        snapshot_products.append({
            'poster_id': p.id,
            'title': p.title,
            'bengali_title': p.bengali_title or '',
            'image_url': img_url,
            'size': norm_size,
            'is_framed': wants_frame,
        })

    first_poster = posters_in_bundle[0]
    first_img = snapshot_products[0]['image_url'] if snapshot_products else ''
    if col.thumbnail:
        try:
            first_img = col.thumbnail.url
        except ValueError:
            pass
    line_total = _money(unit_price * qty)
    reg_total = _money(sum_individual * qty) if sum_individual > unit_price else line_total
    savings = _money(max(Decimal('0.00'), reg_total - line_total))
    disc_pct = (
        ((sum_individual - unit_price) / sum_individual * Decimal('100')).quantize(CENT, rounding=ROUND_HALF_UP)
        if sum_individual > unit_price and sum_individual > Decimal('0.00')
        else Decimal('0.00')
    )

    return {
        'poster_id': first_poster.id,
        'poster_title': col.name_en,
        'title': col.name_en,
        'size': norm_size,
        'dimensions': dimensions,
        'is_framed': wants_frame,
        'frame_type': get_default_frame_type_name() if wants_frame else 'None',
        'frame_price': frame_component,
        'custom_option_name': '',
        'pricing_source': 'COLLECTION_BUNDLE',
        'pricing_profile_id': None,
        'pricing_profile_name': '',
        'collection_id': col.id,
        'collection_name': col.name_en,
        'materials_snapshot': ', '.join(bundle_mats),
        'selected_image_url': first_img,
        'collection_description_snapshot': col.bundle_description or col.description or '',
        'is_bundle': True,
        'bundle_collection_id': col.id,
        'bundle_item_count': len(posters_in_bundle),
        'bundle_products_snapshot': snapshot_products,
        'quantity': qty,
        'pricing_mode': 'BUNDLE',
        'regular_unit_price': _money(sum_individual) if sum_individual > unit_price else unit_price,
        'unit_price': unit_price,
        'regular_subtotal': reg_total,
        'subtotal': line_total,
        'total_price': line_total,
        'bulk_savings': savings,
        'savings': savings,
        'discount_percent': disc_pct,
        'applied_tier_label': f'Bundle ({len(posters_in_bundle)} posters)',
        'applied_tier_min_qty': None,
        'applied_tier_max_qty': None,
        'currency': 'INR',
    }


def calculate_checkout(items, coupon_code='', posters=None, user=None):
    if not items:
        raise CheckoutPricingError('Your cart is empty.')
    if len(items) > MAX_CART_ITEMS:
        raise CheckoutPricingError(f'A cart can contain at most {MAX_CART_ITEMS} line items.')

    # Identify independent collection bundle items vs regular poster items
    bundle_collection_ids = set()
    regular_poster_ids = set()
    for item in items:
        b_col_id = item.get('bundle_collection_id')
        if not b_col_id and item.get('is_bundle') and item.get('collection_id'):
            b_col_id = item.get('collection_id')
        if b_col_id:
            bundle_collection_ids.add(int(b_col_id))
        elif item.get('poster_id'):
            regular_poster_ids.add(int(item['poster_id']))

    collection_map = {}
    bundle_posters_map = {}
    if bundle_collection_ids:
        cols = (
            Collection.objects.filter(pk__in=bundle_collection_ids, is_active=True)
            .prefetch_related('bundle_materials', 'items__poster')
        )
        for col in cols:
            collection_map[col.id] = col
            active_posters = [
                ci.poster
                for ci in col.items.all().order_by('display_order', 'id')
                if ci.poster and ci.poster.is_active and not getattr(ci.poster, 'is_archived', False)
            ]
            bundle_posters_map[col.id] = active_posters
            for p in active_posters:
                regular_poster_ids.add(p.id)
        missing_cols = sorted(bundle_collection_ids - set(collection_map.keys()))
        if missing_cols:
            raise CheckoutPricingError(
                'One of the selected collection bundles is no longer available.',
                code='bundle_not_found',
                status_code=404,
            )

    poster_map = (
        posters
        if posters is not None
        else (
            Poster.objects.select_related('pricing_profile')
            .prefetch_related('size_pricings__tiers', 'materials', 'custom_pricing_options')
            .in_bulk(regular_poster_ids)
        )
    )
    missing_ids = sorted(regular_poster_ids - set(poster_map.keys()))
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
        b_col_id = item.get('bundle_collection_id') or (item.get('collection_id') if item.get('is_bundle') else None)
        if b_col_id:
            b_posters = bundle_posters_map.get(int(b_col_id), [])
            if not b_posters:
                raise CheckoutPricingError(
                    'Selected collection bundle has no active posters.',
                    code='bundle_empty',
                    status_code=409,
                )
            for p in b_posters:
                aggregate_quantities[p.id] = aggregate_quantities.get(p.id, 0) + quantity
        else:
            pid = item.get('poster_id')
            if not pid:
                raise CheckoutPricingError('Each cart item must reference a poster or collection bundle.')
            aggregate_quantities[pid] = aggregate_quantities.get(pid, 0) + quantity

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
        if not poster.is_active or getattr(poster, 'is_archived', False):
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

    # Split regular items into unframed standard bulk-eligible pool vs extended profile/frame/custom/collection/bundle items
    standard_bulk_items = []
    for idx, item in enumerate(items):
        b_col_id = item.get('bundle_collection_id') or (item.get('collection_id') if item.get('is_bundle') else None)
        if b_col_id:
            continue
        wants_frame = bool(
            item.get('is_framed')
            or (str(item.get('frame_type') or 'None').strip().lower() not in ('', 'none', 'unframed'))
        )
        has_custom = bool(item.get('custom_option_id'))
        has_collection = bool(item.get('collection_id'))
        norm_size = str(item.get('size') or 'A4').strip().upper()
        if (not wants_frame) and (not has_custom) and (not has_collection) and (norm_size in SUPPORTED_SIZES):
            standard_bulk_items.append((idx, {**item, 'size': norm_size}))

    bulk_map = {}
    size_groups = {}
    if standard_bulk_items:
        try:
            cart_pricing = calculate_cart_pricing(
                [entry for _, entry in standard_bulk_items],
                posters=poster_map,
                enforce_active=True,
            )
            size_groups = cart_pricing['size_groups']
            for (orig_idx, _), priced in zip(standard_bulk_items, cart_pricing['items']):
                bulk_map[orig_idx] = priced
        except PricingCalculationError as exc:
            raise CheckoutPricingError(
                exc.detail,
                code=exc.code,
                status_code=exc.status_code,
            ) from exc

    priced_items = []
    subtotal = Decimal('0.00')
    regular_subtotal = Decimal('0.00')
    bulk_savings = Decimal('0.00')

    for idx, item in enumerate(items):
        b_col_id = item.get('bundle_collection_id') or (item.get('collection_id') if item.get('is_bundle') else None)
        norm_size = str(item.get('size') or 'A4').strip().upper()
        qty = item['quantity']
        wants_frame = bool(
            item.get('is_framed')
            or (str(item.get('frame_type') or 'None').strip().lower() not in ('', 'none', 'unframed'))
        )

        if b_col_id:
            col = collection_map[int(b_col_id)]
            locked_bundle_posters = [poster_map[p.id] for p in bundle_posters_map[int(b_col_id)]]
            bundle_line = _resolve_bundle_line(
                col,
                norm_size=norm_size,
                wants_frame=wants_frame,
                qty=qty,
                posters_in_bundle=locked_bundle_posters,
            )
            subtotal += bundle_line['subtotal']
            regular_subtotal += bundle_line['regular_subtotal']
            bulk_savings += bundle_line['bulk_savings']
            priced_items.append(bundle_line)
            continue

        poster = poster_map[item['poster_id']]
        bulk_entry = bulk_map.get(idx)
        unframed_base_override = bulk_entry['unit_price'] if bulk_entry else None

        try:
            resolved = resolve_single_line_price(
                poster,
                size=norm_size,
                is_framed=wants_frame,
                frame_type=item.get('frame_type', 'None'),
                custom_option_id=item.get('custom_option_id'),
                collection_id=item.get('collection_id'),
                collection_option_name=item.get('collection_option_name'),
                unframed_base_override=unframed_base_override,
            )
        except ProfilePricingError as exc:
            raise CheckoutPricingError(exc.detail, code=exc.code, status_code=exc.status_code) from exc

        unit_price = _money(resolved['unit_price'])
        if bulk_entry and resolved['pricing_source'] not in ('COLLECTION', 'CUSTOM_OPTION'):
            reg_unit = _money(bulk_entry['regular_unit_price'])
            line_savings = _money(bulk_entry['bulk_savings'])
            applied_label = bulk_entry.get('applied_tier_label', '')
            applied_min = bulk_entry.get('applied_tier_min_qty')
            applied_max = bulk_entry.get('applied_tier_max_qty')
            pricing_mode = bulk_entry.get('pricing_mode', poster.pricing_mode)
            disc_pct = bulk_entry.get('discount_percent', Decimal('0.00'))
        else:
            reg_unit = unit_price
            line_savings = Decimal('0.00')
            applied_label = (
                f"Collection: {resolved['collection_name']}"
                if resolved['pricing_source'] == 'COLLECTION'
                else (f"Custom: {resolved['custom_option_name']}" if resolved['custom_option_name'] else (
                    'Framed' if resolved['is_framed'] else 'Regular price'
                ))
            )
            applied_min = None
            applied_max = None
            pricing_mode = poster.pricing_mode
            disc_pct = Decimal('0.00')

        line_reg_total = _money(reg_unit * qty)
        line_total = _money(unit_price * qty)
        subtotal += line_total
        regular_subtotal += line_reg_total
        bulk_savings += line_savings

        priced_items.append({
            'poster_id': poster.id,
            'poster_title': poster.title,
            'title': poster.title,
            'size': norm_size,
            'dimensions': resolved['dimensions'],
            'is_framed': resolved['is_framed'],
            'frame_type': resolved['frame_type'],
            'frame_price': _money(resolved['frame_price']),
            'custom_option_name': resolved['custom_option_name'],
            'pricing_source': resolved['pricing_source'],
            'pricing_profile_id': resolved['pricing_profile_id'],
            'pricing_profile_name': resolved['pricing_profile_name'],
            'collection_id': resolved['collection_id'],
            'collection_name': resolved['collection_name'],
            'materials_snapshot': resolved['materials_snapshot'],
            'selected_image_url': resolved.get('selected_image_url', ''),
            'collection_description_snapshot': resolved.get('collection_description_snapshot', ''),
            'is_bundle': False,
            'bundle_collection_id': None,
            'bundle_item_count': 0,
            'bundle_products_snapshot': [],
            'quantity': qty,
            'pricing_mode': pricing_mode,
            'regular_unit_price': reg_unit,
            'unit_price': unit_price,
            'regular_subtotal': line_reg_total,
            'subtotal': line_total,
            'total_price': line_total,
            'bulk_savings': line_savings,
            'savings': line_savings,
            'discount_percent': disc_pct,
            'applied_tier_label': applied_label,
            'applied_tier_min_qty': applied_min,
            'applied_tier_max_qty': applied_max,
            'currency': 'INR',
        })

    subtotal = _money(subtotal)
    regular_subtotal = _money(regular_subtotal)
    bulk_savings = _money(bulk_savings)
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
    tax_amount = Decimal('0.00')
    product_subtotal = _money(sum(
        (it['subtotal'] for it in priced_items if not it.get('is_bundle')),
        Decimal('0.00'),
    ))
    bundle_subtotal = _money(sum(
        (it['subtotal'] for it in priced_items if it.get('is_bundle')),
        Decimal('0.00'),
    ))
    total_amount = _money(max(Decimal('0.00'), subtotal - discount) + shipping_charge + tax_amount)

    return {
        'items': priced_items,
        'size_groups': size_groups,
        'product_subtotal': product_subtotal,
        'bundle_subtotal': bundle_subtotal,
        'regular_subtotal': regular_subtotal,
        'bulk_savings': bulk_savings,
        'subtotal': subtotal,
        'shipping_charge': shipping_charge,
        'tax_amount': tax_amount,
        'discount': discount,
        'coupon_code': normalized_coupon,
        'coupon_name': coupon_obj.description[:80] if (coupon_obj and getattr(coupon_obj, 'description', '')) else normalized_coupon,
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
                'frame_price': f"{item.get('frame_price', Decimal('0.00')):.2f}",
                'regular_subtotal': f"{item.get('regular_subtotal', item['subtotal']):.2f}",
                'subtotal': f"{item['subtotal']:.2f}",
                'bulk_savings': f"{item.get('bulk_savings', Decimal('0.00')):.2f}",
                'discount_percent': f"{item.get('discount_percent', Decimal('0.00')):.2f}",
            }
            for item in quote['items']
        ],
        'size_groups': quote.get('size_groups', {}),
        'product_subtotal': f"{quote.get('product_subtotal', quote['subtotal']):.2f}",
        'bundle_subtotal': f"{quote.get('bundle_subtotal', Decimal('0.00')):.2f}",
        'regular_subtotal': f"{quote.get('regular_subtotal', quote['subtotal']):.2f}",
        'bulk_savings': f"{quote.get('bulk_savings', Decimal('0.00')):.2f}",
        'subtotal': f"{quote['subtotal']:.2f}",
        'shipping_charge': f"{quote['shipping_charge']:.2f}",
        'tax_amount': f"{quote.get('tax_amount', Decimal('0.00')):.2f}",
        'discount': f"{quote['discount']:.2f}",
        'coupon_code': quote['coupon_code'],
        'coupon_name': quote.get('coupon_name', quote['coupon_code']),
        'total_amount': f"{quote['total_amount']:.2f}",
        'currency': quote['currency'],
    }
