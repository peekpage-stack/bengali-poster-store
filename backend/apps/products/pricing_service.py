"""
Centralised Dynamic & Global Mixed-Design Poster Pricing Service
----------------------------------------------------------------
Single source of truth for:
1. Shared Global Pricing Table (A5, A4, A3) stored in `GlobalPosterPricingTier`.
2. Per-product Pricing Mode (`STANDARD` global mixed-design vs `SPECIAL` fixed admin-controlled).
3. Strict validation of global & per-product size pricing and custom quantity tiers.
4. Centralised Decimal-precision INR cart calculation that:
   - Separates STANDARD and SPECIAL items.
   - Groups eligible STANDARD posters by size independently across DIFFERENT designs.
   - Applies the matching global tier to every eligible STANDARD poster of that size.
   - Keeps SPECIAL posters strictly at their individual DB prices (never counted in global totals).
5. Bulk admin pricing actions (mode switching, selective size price updates, apply global).
"""

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any, Dict, List, Optional, Tuple

from django.db import transaction

from .models import GlobalPosterPricingTier, Poster, PosterPricingTier, PosterSizePricing
from .pricing_version import bump_pricing_version, get_pricing_version

CENT = Decimal('0.01')
SUPPORTED_POSTER_SIZES = ('A5', 'A4', 'A3')
SUPPORTED_POSTER_SIZE_SET = frozenset(SUPPORTED_POSTER_SIZES)
PRICING_MODE_STANDARD = Poster.PRICING_MODE_STANDARD
PRICING_MODE_SPECIAL = Poster.PRICING_MODE_SPECIAL
VALID_PRICING_MODES = frozenset({PRICING_MODE_STANDARD, PRICING_MODE_SPECIAL})

SIZE_METADATA = {
    'A5': {
        'id': 'A5',
        'name': 'A5',
        'dimensions': '14.8 × 21 cm (5.8 × 8.3 in)',
        'is_popular': False,
    },
    'A4': {
        'id': 'A4',
        'name': 'A4',
        'dimensions': '21 × 29.7 cm (8.3 × 11.7 in)',
        'is_popular': True,
    },
    'A3': {
        'id': 'A3',
        'name': 'A3',
        'dimensions': '29.7 × 42 cm (11.7 × 16.5 in)',
        'is_popular': False,
    },
}

# Initial default configuration used strictly for seeding / fallback when DB table is empty
DEFAULT_POSTER_PRICING = [
    {
        'size': 'A5',
        'base_price': '59.00',
        'is_enabled': True,
        'bulk_discount_enabled': True,
        'tiers': [
            {'min_quantity': 1, 'max_quantity': 3, 'tier_price': '59.00', 'is_active': True},
            {'min_quantity': 4, 'max_quantity': 6, 'tier_price': '49.00', 'is_active': True},
            {'min_quantity': 7, 'max_quantity': None, 'tier_price': '39.00', 'is_active': True},
        ],
    },
    {
        'size': 'A4',
        'base_price': '69.00',
        'is_enabled': True,
        'bulk_discount_enabled': True,
        'tiers': [
            {'min_quantity': 1, 'max_quantity': 3, 'tier_price': '69.00', 'is_active': True},
            {'min_quantity': 4, 'max_quantity': 6, 'tier_price': '59.00', 'is_active': True},
            {'min_quantity': 7, 'max_quantity': None, 'tier_price': '49.00', 'is_active': True},
        ],
    },
    {
        'size': 'A3',
        'base_price': '149.00',
        'is_enabled': True,
        'bulk_discount_enabled': True,
        'tiers': [
            {'min_quantity': 1, 'max_quantity': 3, 'tier_price': '149.00', 'is_active': True},
            {'min_quantity': 4, 'max_quantity': 6, 'tier_price': '129.00', 'is_active': True},
            {'min_quantity': 7, 'max_quantity': None, 'tier_price': '109.00', 'is_active': True},
        ],
    },
]


class PricingCalculationError(Exception):
    def __init__(self, detail: str, *, code: str = 'invalid_pricing', status_code: int = 400):
        super().__init__(detail)
        self.detail = detail
        self.code = code
        self.status_code = status_code


class PricingValidationError(Exception):
    def __init__(
        self,
        detail: str,
        *,
        code: str = 'invalid_pricing_config',
        errors: Optional[Dict[str, Any]] = None,
        warnings: Optional[List[str]] = None,
    ):
        super().__init__(detail)
        self.detail = detail
        self.code = code
        self.errors = errors or {}
        self.warnings = warnings or []


def money(value: Any) -> Decimal:
    """Convert numeric input to quantized Decimal INR amount."""
    if isinstance(value, Decimal):
        dec = value
    elif isinstance(value, bool):
        raise ValueError('Boolean is not a valid price.')
    else:
        dec = Decimal(str(value).strip())
    if not dec.is_finite():
        raise ValueError('Price must be a finite number.')
    return dec.quantize(CENT, rounding=ROUND_HALF_UP)


def format_tier_label(min_quantity: Optional[int], max_quantity: Optional[int]) -> str:
    if min_quantity is None:
        return 'Regular price'
    if max_quantity is None:
        return f'{min_quantity}+ posters'
    if min_quantity == max_quantity:
        unit = 'poster' if min_quantity == 1 else 'posters'
        return f'{min_quantity} {unit}'
    return f'{min_quantity}–{max_quantity} posters'


def get_default_pricing_payload() -> List[Dict[str, Any]]:
    """Return current global pricing table from DB (or seed defaults if DB table is empty)."""
    return get_global_pricing_table(include_inactive=False)


def _parse_strict_int(value: Any, field_name: str, *, allow_none: bool = False) -> Optional[int]:
    if value is None or value == '':
        if allow_none:
            return None
        raise ValueError(f'{field_name} is required.')
    if isinstance(value, bool):
        raise ValueError(f'{field_name} must be a whole number.')
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        stripped = value.strip()
        if not stripped:
            if allow_none:
                return None
            raise ValueError(f'{field_name} is required.')
        if stripped.lstrip('-').isdigit():
            return int(stripped)
    raise ValueError(f'{field_name} must be a whole number.')


def _parse_strict_bool(value: Any, default: bool = True) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        lowered = value.strip().lower()
        if lowered in {'true', '1', 'yes', 'on'}:
            return True
        if lowered in {'false', '0', 'no', 'off'}:
            return False
    raise ValueError('Must be a boolean value.')


def _validate_tiers_for_size(
    raw_size: str,
    raw_tiers: Any,
    *,
    base_price: Optional[Decimal] = None,
    check_unusual: bool = True,
    price_key_fallback: bool = True,
) -> Tuple[List[Dict[str, Any]], List[str]]:
    if raw_tiers is None:
        raw_tiers = []
    if not isinstance(raw_tiers, list):
        raise PricingValidationError(f'{raw_size}: Quantity tiers must be a list.')

    parsed_tiers: List[Dict[str, Any]] = []
    warnings: List[str] = []

    for t_idx, tier in enumerate(raw_tiers):
        if not isinstance(tier, dict):
            raise PricingValidationError(f'{raw_size} tier #{t_idx + 1}: Must be an object.')

        try:
            min_qty = _parse_strict_int(tier.get('min_quantity'), 'Minimum quantity', allow_none=False)
            max_qty = _parse_strict_int(tier.get('max_quantity'), 'Maximum quantity', allow_none=True)
        except ValueError as exc:
            raise PricingValidationError(f'{raw_size} tier #{t_idx + 1}: {exc}')

        if min_qty < 1:
            raise PricingValidationError(
                f'{raw_size} tier #{t_idx + 1}: Minimum quantity must be at least 1.'
            )
        if max_qty is not None and max_qty < min_qty:
            raise PricingValidationError(
                f'{raw_size} tier #{t_idx + 1}: Maximum quantity ({max_qty}) cannot be less than minimum quantity ({min_qty}).'
            )

        raw_price = tier.get('tier_price')
        if raw_price is None and price_key_fallback:
            raw_price = tier.get('price_per_poster')
        try:
            tier_price = money(raw_price)
        except (InvalidOperation, ValueError, TypeError):
            raise PricingValidationError(f'{raw_size} tier #{t_idx + 1}: Enter a valid tier price.')

        if tier_price < Decimal('0.00'):
            raise PricingValidationError(f'{raw_size} tier #{t_idx + 1}: Price cannot be negative.')

        try:
            is_active = _parse_strict_bool(tier.get('is_active', True), default=True)
        except ValueError as exc:
            raise PricingValidationError(f'{raw_size} tier #{t_idx + 1}: {exc}')

        parsed_tiers.append({
            'min_quantity': min_qty,
            'max_quantity': max_qty,
            'tier_price': tier_price,
            'is_active': is_active,
        })

    parsed_tiers.sort(key=lambda t: (t['min_quantity'], 1 if t['max_quantity'] is None else 0))

    active_tiers = [t for t in parsed_tiers if t['is_active']]
    prev_tier = None
    for current in active_tiers:
        if prev_tier is not None:
            if prev_tier['max_quantity'] is None:
                raise PricingValidationError(
                    f"{raw_size}: Tier starting at {current['min_quantity']} overlaps with open-ended tier "
                    f"{format_tier_label(prev_tier['min_quantity'], None)}."
                )
            if current['min_quantity'] <= prev_tier['max_quantity']:
                raise PricingValidationError(
                    f"{raw_size}: Quantity ranges overlap between "
                    f"{format_tier_label(prev_tier['min_quantity'], prev_tier['max_quantity'])} and "
                    f"{format_tier_label(current['min_quantity'], current['max_quantity'])}."
                )
            if check_unusual and current['tier_price'] > prev_tier['tier_price']:
                warnings.append(
                    f"{raw_size}: {format_tier_label(current['min_quantity'], current['max_quantity'])} "
                    f"(₹{current['tier_price']:.2f}) is more expensive than "
                    f"{format_tier_label(prev_tier['min_quantity'], prev_tier['max_quantity'])} "
                    f"(₹{prev_tier['tier_price']:.2f})."
                )
        elif check_unusual and base_price is not None and current['tier_price'] > base_price:
            warnings.append(
                f"{raw_size}: {format_tier_label(current['min_quantity'], current['max_quantity'])} "
                f"(₹{current['tier_price']:.2f}) is higher than regular price (₹{base_price:.2f})."
            )
        prev_tier = current

    return parsed_tiers, warnings


# ============================================================================
# Shared Global Pricing Table Management
# ============================================================================

def _load_global_tiers_by_size(*, include_inactive: bool = False) -> Dict[str, List[Dict[str, Any]]]:
    """
    Loads global pricing tiers grouped by size.
    Authoritative priority:
    1) Default active GlobalPricingProfile (GlobalPricingSize + GlobalPricingProfileTier)
    2) Legacy GlobalPosterPricingTier table (fallback when no default profile exists)
    3) DEFAULT_POSTER_PRICING (unseeded test DB fallback)
    """
    from .pricing_profiles_service import get_default_profile, get_profile_tiers_by_size

    default_profile = get_default_profile()
    if default_profile is not None:
        profile_tiers = get_profile_tiers_by_size(default_profile, include_inactive=include_inactive)
        if profile_tiers:
            return profile_tiers

    qs = GlobalPosterPricingTier.objects.all()
    if not include_inactive:
        qs = qs.filter(is_active=True)
    rows = list(qs.order_by('size', 'min_quantity', 'id'))

    grouped: Dict[str, List[Dict[str, Any]]] = {size: [] for size in SUPPORTED_POSTER_SIZES}
    if not rows and not GlobalPosterPricingTier.objects.exists():
        # Unseeded fallback (e.g., fresh test DB without data migration)
        for entry in DEFAULT_POSTER_PRICING:
            size = entry['size']
            grouped[size] = [
                {
                    'id': None,
                    'min_quantity': t['min_quantity'],
                    'max_quantity': t['max_quantity'],
                    'label': format_tier_label(t['min_quantity'], t['max_quantity']),
                    'tier_price': f"{money(t['tier_price']):.2f}",
                    'price_per_poster': f"{money(t['tier_price']):.2f}",
                    'is_active': bool(t['is_active']),
                }
                for t in entry['tiers']
                if include_inactive or t['is_active']
            ]
        return grouped

    for row in rows:
        price_str = f'{money(row.price_per_poster):.2f}'
        grouped.setdefault(row.size, []).append({
            'id': row.id,
            'min_quantity': row.min_quantity,
            'max_quantity': row.max_quantity,
            'label': format_tier_label(row.min_quantity, row.max_quantity),
            'tier_price': price_str,
            'price_per_poster': price_str,
            'is_active': row.is_active,
            'created_at': row.created_at.isoformat() if row.created_at else None,
            'updated_at': row.updated_at.isoformat() if row.updated_at else None,
        })
    return grouped


def _global_regular_price(tiers: List[Dict[str, Any]], size: str) -> Decimal:
    """Determines the regular single-poster price from global tiers (tier covering qty=1, else first active)."""
    active = [t for t in tiers if t.get('is_active', True)]
    for t in active:
        if t['min_quantity'] <= 1 and (t['max_quantity'] is None or 1 <= t['max_quantity']):
            return money(t['price_per_poster'])
    if active:
        return money(active[0]['price_per_poster'])
    # Absolute last-resort fallback if admin disabled all tiers for a size
    default_entry = next((e for e in DEFAULT_POSTER_PRICING if e['size'] == size), None)
    return money(default_entry['base_price']) if default_entry else Decimal('0.00')


def get_global_pricing_table(*, include_inactive: bool = False) -> List[Dict[str, Any]]:
    """Returns ordered global pricing table for A5, A4, A3."""
    grouped = _load_global_tiers_by_size(include_inactive=include_inactive)
    result = []
    for size in SUPPORTED_POSTER_SIZES:
        tiers = grouped.get(size, [])
        regular = _global_regular_price(tiers, size)
        meta = SIZE_METADATA[size]
        result.append({
            'size': size,
            'name': meta['name'],
            'dimensions': meta['dimensions'],
            'is_popular': meta['is_popular'],
            'base_price': f'{regular:.2f}',
            'is_enabled': True,
            'bulk_discount_enabled': True,
            'effective_bulk_discount': True,
            'tiers': tiers,
        })
    return result


@transaction.atomic
def update_global_pricing_table(
    sizes_payload: Any,
    *,
    confirm_unusual_pricing: bool = False,
) -> Tuple[List[Dict[str, Any]], List[str]]:
    """
    Validates and atomically updates the shared GlobalPosterPricingTier table.
    Does NOT modify any SPECIAL admin-controlled products.
    """
    if not isinstance(sizes_payload, list) or not sizes_payload:
        raise PricingValidationError('Provide global pricing tiers for at least one size (A5, A4, or A3).')

    validated_by_size: Dict[str, List[Dict[str, Any]]] = {}
    all_warnings: List[str] = []

    for idx, entry in enumerate(sizes_payload):
        if not isinstance(entry, dict):
            raise PricingValidationError(f'Global pricing entry #{idx + 1} must be an object.')
        size = str(entry.get('size', '')).strip().upper()
        if size not in SUPPORTED_POSTER_SIZE_SET:
            raise PricingValidationError(f"Invalid poster size '{size}'. Allowed sizes: A5, A4, A3.")
        if size in validated_by_size:
            raise PricingValidationError(f"Duplicate global pricing entry for size '{size}'.")

        tiers, warnings = _validate_tiers_for_size(
            size,
            entry.get('tiers', []),
            base_price=None,
            check_unusual=True,
            price_key_fallback=True,
        )
        active_tiers = [t for t in tiers if t['is_active']]
        if not active_tiers:
            raise PricingValidationError(f'{size}: At least one active global pricing tier is required.')
        if all(t['tier_price'] <= Decimal('0.00') for t in active_tiers):
            raise PricingValidationError(f'{size}: At least one tier price must be greater than zero.')

        validated_by_size[size] = tiers
        all_warnings.extend(warnings)

    if all_warnings and not confirm_unusual_pricing:
        raise PricingValidationError(
            'A higher quantity tier costs more than a lower tier. Confirm unusual pricing to save these global rates.',
            code='unusual_pricing_warning',
            warnings=all_warnings,
        )

    for size, tiers in validated_by_size.items():
        GlobalPosterPricingTier.objects.filter(size=size).delete()
        GlobalPosterPricingTier.objects.bulk_create([
            GlobalPosterPricingTier(
                size=size,
                min_quantity=t['min_quantity'],
                max_quantity=t['max_quantity'],
                price_per_poster=t['tier_price'],
                is_active=t['is_active'],
            )
            for t in tiers
        ])

    # Keep Poster.base_price on STANDARD posters synchronized with the latest global table
    # (SPECIAL admin-controlled posters are NEVER touched.)
    fresh_grouped = _load_global_tiers_by_size(include_inactive=False)
    global_regular_by_size = {
        sz: _global_regular_price(fresh_grouped.get(sz, []), sz)
        for sz in SUPPORTED_POSTER_SIZES
    }
    standard_posters = (
        Poster.objects.filter(pricing_mode=PRICING_MODE_STANDARD)
        .prefetch_related('size_pricings')
    )
    to_update = []
    for sp_poster in standard_posters:
        enabled_sizes = [cfg.size for cfg in sp_poster.size_pricings.all() if cfg.is_enabled]
        if enabled_sizes:
            rep_size = 'A4' if 'A4' in enabled_sizes else enabled_sizes[0]
        else:
            rep_size = 'A4'
        new_base = global_regular_by_size.get(rep_size)
        if new_base is not None and sp_poster.base_price != new_base:
            sp_poster.base_price = new_base
            to_update.append(sp_poster)
    if to_update:
        Poster.objects.bulk_update(to_update, ['base_price'])

    # Also keep default GlobalPricingProfile synchronized when legacy global endpoint updates tiers
    try:
        from .models import GlobalPricingProfileTier, GlobalPricingSize
        from .pricing_profiles_service import get_default_profile
        default_profile = get_default_profile()
        if default_profile is not None:
            for size, tiers in validated_by_size.items():
                gsize = GlobalPricingSize.objects.filter(profile=default_profile, size_code=size).first()
                if gsize is not None:
                    active_only = [t for t in tiers if t['is_active']]
                    reg_p = _global_regular_price(
                        [
                            {
                                'min_quantity': t['min_quantity'],
                                'max_quantity': t['max_quantity'],
                                'price_per_poster': f"{t['tier_price']:.2f}",
                                'is_active': t['is_active'],
                            }
                            for t in active_only
                        ],
                        size,
                    )
                    gsize.base_price = reg_p
                    gsize.save(update_fields=['base_price', 'updated_at'])
                    gsize.tiers.all().delete()
                    GlobalPricingProfileTier.objects.bulk_create([
                        GlobalPricingProfileTier(
                            pricing_size=gsize,
                            min_quantity=t['min_quantity'],
                            max_quantity=t['max_quantity'],
                            price_per_poster=t['tier_price'],
                            is_active=t['is_active'],
                        )
                        for t in tiers
                    ])
    except Exception:
        pass

    # Bump centralized pricing version & invalidate cache
    bump_pricing_version()

    return get_global_pricing_table(include_inactive=True), all_warnings


def _match_tier_for_quantity(
    active_tiers: List[Dict[str, Any]],
    quantity: int,
    regular_price: Decimal,
) -> Tuple[Decimal, Optional[Dict[str, Any]], Optional[Dict[str, Any]]]:
    """Matches quantity against sorted active tiers and computes next better tier hint."""
    applied_tier = None
    unit_price = regular_price

    for tier in active_tiers:
        min_q = int(tier['min_quantity'])
        max_q = tier.get('max_quantity')
        if quantity >= min_q and (max_q is None or quantity <= int(max_q)):
            applied_tier = tier
            unit_price = money(tier.get('price_per_poster', tier.get('tier_price')))
            break

    next_tier_data = None
    for tier in active_tiers:
        min_q = int(tier['min_quantity'])
        tier_unit = money(tier.get('price_per_poster', tier.get('tier_price')))
        if min_q > quantity and tier_unit < unit_price:
            next_tier_data = {
                'min_quantity': min_q,
                'max_quantity': tier.get('max_quantity'),
                'label': format_tier_label(min_q, tier.get('max_quantity')),
                'tier_price': f'{tier_unit:.2f}',
                'quantity_needed': min_q - quantity,
                'savings_per_poster': f'{money(unit_price - tier_unit):.2f}',
            }
            break

    return unit_price, applied_tier, next_tier_data


# ============================================================================
# Per-Product Pricing Validation & Sync
# ============================================================================

def validate_size_pricings_payload(
    raw_size_pricings: Any,
    *,
    confirm_unusual_pricing: bool = False,
) -> Tuple[List[Dict[str, Any]], List[str]]:
    if not isinstance(raw_size_pricings, list) or not raw_size_pricings:
        raise PricingValidationError('Provide pricing configuration for at least one poster size.')

    normalized: List[Dict[str, Any]] = []
    seen_sizes = set()
    warnings: List[str] = []

    for idx, entry in enumerate(raw_size_pricings):
        if not isinstance(entry, dict):
            raise PricingValidationError(f'Pricing entry #{idx + 1} must be an object.')

        raw_size = str(entry.get('size', '')).strip().upper()
        if not raw_size or len(raw_size) > 20:
            raise PricingValidationError(
                f"Invalid poster size '{raw_size or '(blank)'}'. Must be 1–20 characters."
            )
        if raw_size in seen_sizes:
            raise PricingValidationError(f"Duplicate pricing configuration for size '{raw_size}'.")
        seen_sizes.add(raw_size)

        try:
            is_enabled = _parse_strict_bool(entry.get('is_enabled', True), default=True)
            bulk_enabled = _parse_strict_bool(entry.get('bulk_discount_enabled', True), default=True)
        except ValueError as exc:
            raise PricingValidationError(f'{raw_size}: {exc}')

        # Optional per-size frame price & framed/unframed override fields
        frame_price_val = None
        if entry.get('frame_price') not in (None, ''):
            try:
                frame_price_val = money(entry.get('frame_price'))
            except (InvalidOperation, ValueError, TypeError):
                raise PricingValidationError(f'{raw_size}: Enter a valid frame price.')
            if frame_price_val < Decimal('0.00'):
                raise PricingValidationError(f'{raw_size}: Frame price cannot be negative.')

        size_allow_framed = None
        if entry.get('allow_framed') not in (None, ''):
            try:
                size_allow_framed = _parse_strict_bool(entry.get('allow_framed'), default=True)
            except ValueError as exc:
                raise PricingValidationError(f'{raw_size}: allow_framed {exc}')

        size_allow_unframed = None
        if entry.get('allow_unframed') not in (None, ''):
            try:
                size_allow_unframed = _parse_strict_bool(entry.get('allow_unframed'), default=True)
            except ValueError as exc:
                raise PricingValidationError(f'{raw_size}: allow_unframed {exc}')

        try:
            base_price = money(entry.get('base_price'))
        except (InvalidOperation, ValueError, TypeError):
            raise PricingValidationError(f'{raw_size}: Enter a valid regular price.')

        if base_price < Decimal('0.00'):
            raise PricingValidationError(f'{raw_size}: Regular price cannot be negative.')
        if is_enabled and base_price <= Decimal('0.00'):
            raise PricingValidationError(f'{raw_size}: Regular price must be greater than zero for an enabled size.')

        parsed_tiers, tier_warnings = _validate_tiers_for_size(
            raw_size,
            entry.get('tiers', []),
            base_price=base_price,
            check_unusual=is_enabled and bulk_enabled,
        )
        warnings.extend(tier_warnings)

        normalized.append({
            'size': raw_size,
            'name': str(entry.get('name') or '').strip()[:60],
            'dimensions': str(entry.get('dimensions') or '').strip()[:100],
            'base_price': base_price,
            'frame_price': frame_price_val,
            'allow_framed': size_allow_framed,
            'allow_unframed': size_allow_unframed,
            'is_enabled': is_enabled,
            'bulk_discount_enabled': bulk_enabled,
            'tiers': parsed_tiers,
        })

    if not any(entry['is_enabled'] for entry in normalized):
        raise PricingValidationError('At least one poster size (A5, A4, or A3) must be enabled.')

    if warnings and not confirm_unusual_pricing:
        raise PricingValidationError(
            'A higher quantity tier costs more than a lower tier. Confirm unusual pricing to save these rates.',
            code='unusual_pricing_warning',
            warnings=warnings,
        )

    normalized.sort(key=lambda entry: PosterSizePricing.SIZE_ORDER.get(entry['size'], 99))
    return normalized, warnings


def choose_default_base_price(normalized_size_pricings: List[Dict[str, Any]]) -> Decimal:
    enabled = [entry for entry in normalized_size_pricings if entry['is_enabled']]
    for entry in enabled:
        if entry['size'] == 'A4':
            return entry['base_price']
    return enabled[0]['base_price']


@transaction.atomic
def sync_poster_pricing(
    poster: Poster,
    size_pricings_data: List[Dict[str, Any]],
    *,
    pricing_mode: Optional[str] = None,
    bulk_discount_enabled: Optional[bool] = None,
    allow_individual_purchase: Optional[bool] = None,
    allow_bulk_purchase: Optional[bool] = None,
    confirm_unusual_pricing: bool = False,
) -> Tuple[List[PosterSizePricing], List[str]]:
    """
    Validates and atomically persists pricing_mode, PosterSizePricing, and PosterPricingTier rows.
    """
    if pricing_mode is not None:
        normalized_mode = str(pricing_mode).strip().upper()
        if normalized_mode not in VALID_PRICING_MODES:
            raise PricingValidationError(
                f"Invalid pricing mode '{pricing_mode}'. Allowed values: STANDARD, SPECIAL."
            )
    else:
        normalized_mode = getattr(poster, 'pricing_mode', PRICING_MODE_STANDARD)

    normalized, warnings = validate_size_pricings_payload(
        size_pricings_data,
        confirm_unusual_pricing=confirm_unusual_pricing,
    )

    eff_individual = (
        allow_individual_purchase if allow_individual_purchase is not None else poster.allow_individual_purchase
    )
    eff_bulk = allow_bulk_purchase if allow_bulk_purchase is not None else poster.allow_bulk_purchase
    if not eff_individual and not eff_bulk:
        raise PricingValidationError(
            'Enable at least one purchase mode: individual purchase or bulk purchase.'
        )

    poster_update_fields = []
    if getattr(poster, 'pricing_mode', None) != normalized_mode:
        poster.pricing_mode = normalized_mode
        poster_update_fields.append('pricing_mode')
    if bulk_discount_enabled is not None:
        poster.bulk_discount_enabled = bulk_discount_enabled
        poster_update_fields.append('bulk_discount_enabled')
    if allow_individual_purchase is not None:
        poster.allow_individual_purchase = allow_individual_purchase
        poster_update_fields.append('allow_individual_purchase')
    if allow_bulk_purchase is not None:
        poster.allow_bulk_purchase = allow_bulk_purchase
        poster_update_fields.append('allow_bulk_purchase')

    if normalized_mode == PRICING_MODE_STANDARD:
        global_table = {e['size']: money(e['base_price']) for e in get_global_pricing_table()}
        enabled_sizes = [e['size'] for e in normalized if e['is_enabled']]
        rep_size = 'A4' if 'A4' in enabled_sizes else enabled_sizes[0]
        new_base_price = global_table.get(rep_size, choose_default_base_price(normalized))
    else:
        new_base_price = choose_default_base_price(normalized)

    if poster.base_price != new_base_price:
        poster.base_price = new_base_price
        poster_update_fields.append('base_price')

    if poster_update_fields:
        poster_update_fields.append('updated_at')
        poster.save(update_fields=poster_update_fields)

    existing_by_size = {
        sp.size: sp
        for sp in PosterSizePricing.objects.filter(poster=poster).prefetch_related('tiers')
    }
    submitted_sizes = {entry['size'] for entry in normalized}

    for size, sp in existing_by_size.items():
        if size not in submitted_sizes:
            sp.delete()

    saved_configs: List[PosterSizePricing] = []
    for entry in normalized:
        sp, _ = PosterSizePricing.objects.update_or_create(
            poster=poster,
            size=entry['size'],
            defaults={
                'name': entry.get('name', ''),
                'dimensions': entry.get('dimensions', ''),
                'base_price': entry['base_price'],
                'frame_price': entry.get('frame_price'),
                'allow_framed': entry.get('allow_framed'),
                'allow_unframed': entry.get('allow_unframed'),
                'is_enabled': entry['is_enabled'],
                'bulk_discount_enabled': entry['bulk_discount_enabled'],
            },
        )
        sp.tiers.all().delete()
        tier_objs = [
            PosterPricingTier(
                size_pricing=sp,
                min_quantity=tier['min_quantity'],
                max_quantity=tier['max_quantity'],
                tier_price=tier['tier_price'],
                is_active=tier['is_active'],
            )
            for tier in entry['tiers']
        ]
        if tier_objs:
            PosterPricingTier.objects.bulk_create(tier_objs)
        saved_configs.append(sp)

    bump_pricing_version()
    return saved_configs, warnings


def ensure_default_pricing(poster: Poster) -> None:
    if PosterSizePricing.objects.filter(poster=poster).exists():
        return
    sync_poster_pricing(poster, get_global_pricing_table(), pricing_mode=PRICING_MODE_STANDARD)


def ensure_size_pricing_rows(poster: Poster) -> None:
    """Ensures a poster has PosterSizePricing rows for A5/A4/A3 using current global defaults."""
    existing = set(PosterSizePricing.objects.filter(poster=poster).values_list('size', flat=True))
    global_by_size = {e['size']: money(e['base_price']) for e in get_global_pricing_table()}
    for size in SUPPORTED_POSTER_SIZES:
        if size not in existing:
            PosterSizePricing.objects.create(
                poster=poster,
                size=size,
                base_price=global_by_size.get(size, Decimal('69.00')),
                is_enabled=True,
                bulk_discount_enabled=True,
            )


def copy_poster_pricing(source_poster: Poster, target_poster: Poster) -> None:
    target_poster.pricing_mode = getattr(source_poster, 'pricing_mode', PRICING_MODE_STANDARD)
    target_poster.bulk_discount_enabled = source_poster.bulk_discount_enabled
    target_poster.allow_individual_purchase = source_poster.allow_individual_purchase
    target_poster.allow_bulk_purchase = source_poster.allow_bulk_purchase
    target_poster.save(update_fields=[
        'pricing_mode',
        'bulk_discount_enabled',
        'allow_individual_purchase',
        'allow_bulk_purchase',
        'updated_at',
    ])

    for sp in source_poster.size_pricings.prefetch_related('tiers').all():
        new_sp = PosterSizePricing.objects.create(
            poster=target_poster,
            size=sp.size,
            base_price=sp.base_price,
            is_enabled=sp.is_enabled,
            bulk_discount_enabled=sp.bulk_discount_enabled,
        )
        tiers = [
            PosterPricingTier(
                size_pricing=new_sp,
                min_quantity=t.min_quantity,
                max_quantity=t.max_quantity,
                tier_price=t.tier_price,
                is_active=t.is_active,
            )
            for t in sp.tiers.all()
        ]
        if tiers:
            PosterPricingTier.objects.bulk_create(tiers)


def serialize_size_pricings(
    poster: Poster,
    *,
    include_disabled: bool = False,
    global_grouped: Optional[Dict[str, List[Dict[str, Any]]]] = None,
    profile_cache: Optional[Dict[str, Any]] = None,
) -> List[Dict[str, Any]]:
    """
    Returns ordered JSON-ready pricing configs for a poster.
    - For STANDARD products: exposes global table tiers & global regular prices (single source of truth).
    - For SPECIAL products: exposes fixed individual DB prices with NO global tiers.
    - When `profile_cache` is supplied (list/homepage endpoints), avoids per-poster DB lookups.
    """
    if hasattr(poster, '_prefetched_objects_cache') and 'size_pricings' in poster._prefetched_objects_cache:
        configs = list(poster.size_pricings.all())
    else:
        configs = list(poster.size_pricings.prefetch_related('tiers').all())

    configs.sort(key=lambda sp: PosterSizePricing.SIZE_ORDER.get(sp.size, 99))
    pricing_mode = getattr(poster, 'pricing_mode', PRICING_MODE_STANDARD)
    # Resolve poster's assigned pricing profile (or default active profile)
    from .pricing_profiles_service import (
        compute_framed_price,
        get_effective_frame_mode,
        get_effective_profile_for_poster,
        get_profile_tiers_by_size,
    )

    eff_profile = None
    profile_tiers = None
    profile_sizes_map = {}

    if profile_cache is not None:
        by_id = profile_cache.get('by_id') or {}
        pid = getattr(poster, 'pricing_profile_id', None)
        entry = by_id.get(pid) if pid else None
        if entry is None:
            entry = profile_cache.get('default')
        if entry is not None:
            eff_profile = entry['profile']
            if pricing_mode == PRICING_MODE_STANDARD:
                profile_sizes_map = entry['sizes_map']
                profile_tiers = entry['tiers_map']
    else:
        eff_profile = get_effective_profile_for_poster(poster)
        if pricing_mode == PRICING_MODE_STANDARD and eff_profile is not None:
            profile_sizes_map = {
                gs.size_code: gs
                for gs in eff_profile.sizes.prefetch_related('tiers').all()
            }
            profile_tiers = get_profile_tiers_by_size(eff_profile, include_inactive=False)

    eff_frame_mode = get_effective_frame_mode(poster, eff_profile)
    if pricing_mode == PRICING_MODE_STANDARD and not profile_tiers:
        if global_grouped is None:
            global_grouped = _load_global_tiers_by_size(include_inactive=False)
        profile_tiers = global_grouped

    result = []
    for sp in configs:
        if not include_disabled and not sp.is_enabled:
            continue
        meta = SIZE_METADATA.get(sp.size, {'id': sp.size, 'name': sp.size, 'dimensions': '', 'is_popular': False})
        gsize = profile_sizes_map.get(sp.size)
        resolved_frame_price = (
            money(sp.frame_price)
            if sp.frame_price is not None
            else (money(gsize.frame_price) if gsize is not None else Decimal('0.00'))
        )

        if pricing_mode == PRICING_MODE_STANDARD:
            global_tiers = (profile_tiers or {}).get(sp.size, [])
            if not global_tiers and global_grouped:
                global_tiers = global_grouped.get(sp.size, [])
            effective_base = (
                _global_regular_price(global_tiers, sp.size)
                if global_tiers
                else (money(gsize.base_price) if gsize is not None else money(sp.base_price))
            )
            framed_preview, _ = compute_framed_price(effective_base, resolved_frame_price, eff_frame_mode)
            effective_bulk = bool(
                poster.bulk_discount_enabled
                and sp.bulk_discount_enabled
                and (gsize.bulk_discount_enabled if gsize is not None else True)
                and poster.allow_bulk_purchase
            )
            serialized_tiers = global_tiers if (include_disabled or effective_bulk) else []
            result.append({
                'id': sp.id,
                'size': sp.size,
                'name': sp.name or (gsize.name if gsize and gsize.name else meta['name']),
                'dimensions': sp.dimensions or (gsize.dimensions if gsize and gsize.dimensions else meta['dimensions']),
                'is_popular': bool(gsize.is_popular if gsize is not None else meta['is_popular']),
                'pricing_mode': PRICING_MODE_STANDARD,
                'pricing_profile_id': eff_profile.id if eff_profile else None,
                'pricing_profile_name': eff_profile.name if eff_profile else '',
                'base_price': f'{effective_base:.2f}',
                'stored_base_price': f'{money(sp.base_price):.2f}',
                'frame_price': f'{resolved_frame_price:.2f}',
                'framed_price': f'{framed_preview:.2f}',
                'frame_pricing_mode': eff_frame_mode,
                'allow_framed': sp.allow_framed if sp.allow_framed is not None else (gsize.allow_framed if gsize is not None else poster.allow_framed),
                'allow_unframed': sp.allow_unframed if sp.allow_unframed is not None else (gsize.allow_unframed if gsize is not None else poster.allow_unframed),
                'is_enabled': sp.is_enabled,
                'bulk_discount_enabled': sp.bulk_discount_enabled,
                'effective_bulk_discount': effective_bulk,
                'tiers': serialized_tiers,
                'created_at': sp.created_at.isoformat() if sp.created_at else None,
                'updated_at': sp.updated_at.isoformat() if sp.updated_at else None,
            })
        else:
            # SPECIAL admin-controlled pricing: fixed individual price, excluded from global tiers
            fixed_base = money(sp.base_price)
            framed_preview, _ = compute_framed_price(fixed_base, resolved_frame_price, eff_frame_mode)
            result.append({
                'id': sp.id,
                'size': sp.size,
                'name': sp.name or meta['name'],
                'dimensions': sp.dimensions or meta['dimensions'],
                'is_popular': meta['is_popular'],
                'pricing_mode': PRICING_MODE_SPECIAL,
                'pricing_profile_id': eff_profile.id if eff_profile else None,
                'pricing_profile_name': eff_profile.name if eff_profile else '',
                'base_price': f'{fixed_base:.2f}',
                'frame_price': f'{resolved_frame_price:.2f}',
                'framed_price': f'{framed_preview:.2f}',
                'frame_pricing_mode': eff_frame_mode,
                'allow_framed': sp.allow_framed if sp.allow_framed is not None else poster.allow_framed,
                'allow_unframed': sp.allow_unframed if sp.allow_unframed is not None else poster.allow_unframed,
                'is_enabled': sp.is_enabled,
                'bulk_discount_enabled': False,
                'effective_bulk_discount': False,
                'tiers': [],
                'created_at': sp.created_at.isoformat() if sp.created_at else None,
                'updated_at': sp.updated_at.isoformat() if sp.updated_at else None,
            })
    return result


def get_poster_min_bulk_quantity(
    poster: Poster,
    size_pricing: Optional[PosterSizePricing],
    global_grouped: Optional[Dict[str, List[Dict[str, Any]]]] = None,
) -> int:
    if getattr(poster, 'pricing_mode', PRICING_MODE_STANDARD) == PRICING_MODE_STANDARD and size_pricing:
        grouped = global_grouped if global_grouped is not None else _load_global_tiers_by_size()
        bulk_tiers = [t for t in grouped.get(size_pricing.size, []) if int(t['min_quantity']) > 1]
        if bulk_tiers:
            return min(int(t['min_quantity']) for t in bulk_tiers)
    if size_pricing:
        tiers = [t for t in size_pricing.tiers.all() if t.is_active and t.min_quantity > 1]
        if tiers:
            return min(t.min_quantity for t in tiers)
    return 2


# ============================================================================
# Centralised Mixed-Design Cart & Single-Poster Pricing Calculation
# ============================================================================

def calculate_cart_pricing(
    items: List[Dict[str, Any]],
    *,
    posters: Optional[Dict[int, Poster]] = None,
    enforce_active: bool = True,
) -> Dict[str, Any]:
    """
    Centralised pricing engine for carts, product detail quotes, and checkout.

    Algorithm:
    1. Load all referenced posters, their effective GlobalPricingProfile, and fallback GlobalPosterPricingTier once.
    2. Validate product IDs, enabled sizes (including custom sizes), quantities, and purchase modes.
    3. Separate STANDARD (profile-pooled) vs SPECIAL (admin-controlled fixed price) items.
    4. Group eligible STANDARD items by (effective_profile_id, size) independently across DIFFERENT
       poster designs so products on DIFFERENT pricing profiles NEVER pollute each other's pools.
    5. Apply the matching profile/global tier to every eligible STANDARD poster in that pool.
    6. Apply fixed per-product DB size price to SPECIAL items (never contributing to global totals).
    7. If `is_framed` is requested on a line, compute the framed unit price using the effective
       `frame_pricing_mode` (ADDITIONAL = poster_tier_price + frame_price; TOTAL = frame_price).
    8. Return complete Decimal breakdown with size_groups, pricing_version, and next-tier unlock hints.
    """
    from .pricing_profiles_service import (
        compute_framed_price,
        get_effective_frame_mode,
        get_effective_profile_for_poster,
        get_profile_tiers_by_size,
    )

    current_version = get_pricing_version()
    if not items:
        return {
            'items': [],
            'size_groups': {},
            'regular_subtotal': Decimal('0.00'),
            'bulk_savings': Decimal('0.00'),
            'subtotal': Decimal('0.00'),
            'pricing_version': current_version,
            'currency': 'INR',
        }

    # Pre-validate IDs, sizes, quantities
    parsed_entries: List[Dict[str, Any]] = []
    poster_ids = set()
    for raw in items:
        try:
            pid = int(raw.get('poster_id'))
        except (TypeError, ValueError):
            raise PricingCalculationError('Invalid product ID.', code='invalid_product_id', status_code=400)
        size = str(raw.get('size', '')).strip().upper()
        if not size or len(size) > 20:
            raise PricingCalculationError(
                f"Size '{raw.get('size')}' is not valid.",
                code='unsupported_variant',
                status_code=400,
            )
        qty_raw = raw.get('quantity')
        if isinstance(qty_raw, bool):
            raise PricingCalculationError('Quantity must be a positive whole number.', code='invalid_quantity')
        try:
            qty = int(qty_raw)
        except (TypeError, ValueError):
            raise PricingCalculationError('Quantity must be a positive whole number.', code='invalid_quantity')
        if qty < 1:
            raise PricingCalculationError('Quantity must be at least 1.', code='invalid_quantity')
        poster_ids.add(pid)
        raw_frame_type = str(raw.get('frame_type') or 'None').strip()
        wants_frame = bool(
            raw.get('is_framed')
            or raw_frame_type.lower() not in ('', 'none', 'unframed')
        )
        parsed_entries.append({
            **raw,
            'poster_id': pid,
            'size': size,
            'quantity': qty,
            'is_framed': wants_frame,
            'frame_type': raw_frame_type,
        })

    if posters is not None:
        poster_map = posters
    else:
        poster_map = (
            Poster.objects.select_related('pricing_profile')
            .prefetch_related('size_pricings__tiers', 'pricing_profile__sizes__tiers')
            .in_bulk(poster_ids)
        )

    missing_ids = sorted(poster_ids - poster_map.keys())
    if missing_ids:
        raise PricingCalculationError(
            f'Poster ID {missing_ids[0]} does not exist.',
            code='product_not_found',
            status_code=404,
        )

    fallback_global_grouped = _load_global_tiers_by_size(include_inactive=False)
    profile_tiers_cache: Dict[Optional[int], Dict[str, List[Dict[str, Any]]]] = {}
    profile_sizes_cache: Dict[Optional[int], Dict[str, Any]] = {}

    def _get_tiers_for_profile(prof):
        prof_key = prof.id if prof is not None else None
        if prof_key not in profile_tiers_cache:
            if prof is not None:
                profile_sizes_cache[prof_key] = {
                    gs.size_code: gs for gs in prof.sizes.prefetch_related('tiers').all()
                }
                profile_tiers_cache[prof_key] = get_profile_tiers_by_size(prof, include_inactive=False)
            else:
                profile_sizes_cache[prof_key] = {}
                profile_tiers_cache[prof_key] = fallback_global_grouped
        return profile_tiers_cache[prof_key], profile_sizes_cache[prof_key]

    # First pass: validate availability/size/purchase mode and sum eligible STANDARD quantities per (profile_id, size)
    resolved_lines: List[Dict[str, Any]] = []
    pool_qty_by_key: Dict[Tuple[Optional[int], str], int] = {}
    pool_meta_by_key: Dict[Tuple[Optional[int], str], Dict[str, Any]] = {}

    for entry in parsed_entries:
        poster = poster_map[entry['poster_id']]
        size = entry['size']
        qty = entry['quantity']

        if enforce_active and (not poster.is_active or getattr(poster, 'is_archived', False)):
            raise PricingCalculationError(
                f"'{poster.title}' is no longer available.",
                code='product_unavailable',
                status_code=409,
            )

        if hasattr(poster, '_prefetched_objects_cache') and 'size_pricings' in poster._prefetched_objects_cache:
            all_configs = list(poster.size_pricings.all())
        else:
            all_configs = list(poster.size_pricings.prefetch_related('tiers').all())

        eff_profile = get_effective_profile_for_poster(poster)
        prof_id = eff_profile.id if eff_profile is not None else None
        prof_tiers_map, prof_sizes_map = _get_tiers_for_profile(eff_profile)
        gsize = prof_sizes_map.get(size)

        # Allow legacy posters without PosterSizePricing rows if size exists on profile or is A4
        if not all_configs:
            if gsize is not None and gsize.is_enabled:
                pricing_mode = getattr(poster, 'pricing_mode', PRICING_MODE_STANDARD)
                is_global_eligible = (
                    pricing_mode == PRICING_MODE_STANDARD
                    and getattr(poster, 'bulk_discount_enabled', True)
                    and gsize.bulk_discount_enabled
                    and getattr(poster, 'allow_bulk_purchase', True)
                )
                pool_key = (prof_id, size)
                if pricing_mode == PRICING_MODE_STANDARD and is_global_eligible:
                    pool_qty_by_key[pool_key] = pool_qty_by_key.get(pool_key, 0) + qty
                    pool_meta_by_key[pool_key] = {'profile': eff_profile, 'tiers': prof_tiers_map.get(size, [])}
                resolved_lines.append({
                    'entry': entry,
                    'poster': poster,
                    'size_pricing': None,
                    'profile': eff_profile,
                    'gsize': gsize,
                    'kind': pricing_mode,
                    'eligible_for_global': is_global_eligible,
                    'pool_key': pool_key,
                })
                continue
            if size != 'A4':
                raise PricingCalculationError(
                    f"Size '{size}' is not currently supported for checkout.",
                    code='unsupported_variant',
                    status_code=400,
                )
            resolved_lines.append({
                'entry': entry,
                'poster': poster,
                'size_pricing': None,
                'profile': eff_profile,
                'gsize': None,
                'kind': 'LEGACY',
                'eligible_for_global': False,
                'pool_key': (prof_id, size),
            })
            continue

        size_pricing = next((sp for sp in all_configs if sp.size == size), None)
        if not size_pricing and gsize is None:
            raise PricingCalculationError(
                f"Size '{size}' is not available for '{poster.title}'.",
                code='unsupported_variant',
                status_code=400,
            )
        if size_pricing and not size_pricing.is_enabled:
            raise PricingCalculationError(
                f"Size '{size}' is not available for '{poster.title}'.",
                code='unsupported_variant',
                status_code=400,
            )
        if not size_pricing and gsize is not None and not gsize.is_enabled:
            raise PricingCalculationError(
                f"Size '{size}' is not available for '{poster.title}'.",
                code='unsupported_variant',
                status_code=400,
            )

        allow_individual = getattr(poster, 'allow_individual_purchase', True)
        allow_bulk = getattr(poster, 'allow_bulk_purchase', True)
        if not allow_individual and not allow_bulk:
            raise PricingCalculationError(
                f"'{poster.title}' is not currently available for purchase.",
                code='product_unavailable',
                status_code=409,
            )
        if not allow_individual and allow_bulk:
            min_bulk = get_poster_min_bulk_quantity(poster, size_pricing, prof_tiers_map or fallback_global_grouped)
            if qty < min_bulk:
                raise PricingCalculationError(
                    f"'{poster.title}' is available for bulk purchase only (minimum quantity: {min_bulk}).",
                    code='bulk_minimum_required',
                    status_code=400,
                )

        pricing_mode = getattr(poster, 'pricing_mode', PRICING_MODE_STANDARD)
        is_global_eligible = (
            pricing_mode == PRICING_MODE_STANDARD
            and getattr(poster, 'bulk_discount_enabled', True)
            and (size_pricing.bulk_discount_enabled if size_pricing is not None else True)
            and (gsize.bulk_discount_enabled if gsize is not None else True)
            and allow_bulk
        )

        pool_key = (prof_id, size)
        if pricing_mode == PRICING_MODE_STANDARD and is_global_eligible:
            pool_qty_by_key[pool_key] = pool_qty_by_key.get(pool_key, 0) + qty
            active_tiers = prof_tiers_map.get(size) or fallback_global_grouped.get(size, [])
            pool_meta_by_key[pool_key] = {'profile': eff_profile, 'tiers': active_tiers}

        resolved_lines.append({
            'entry': entry,
            'poster': poster,
            'size_pricing': size_pricing,
            'profile': eff_profile,
            'gsize': gsize,
            'kind': pricing_mode,
            'eligible_for_global': is_global_eligible,
            'pool_key': pool_key,
        })

    # Second pass: compute authoritative Decimal line prices
    size_groups_summary: Dict[str, Dict[str, Any]] = {}
    for (prof_id, size), combined_qty in pool_qty_by_key.items():
        if combined_qty <= 0:
            continue
        meta = pool_meta_by_key[(prof_id, size)]
        prof = meta['profile']
        active_tiers = meta['tiers']
        reg_price = _global_regular_price(active_tiers, size)
        tier_unit, applied_t, next_t = _match_tier_for_quantity(active_tiers, combined_qty, reg_price)
        summary_entry = {
            'size': size,
            'pricing_profile_id': prof.id if prof else None,
            'pricing_profile_name': prof.name if prof else '',
            'combined_quantity': combined_qty,
            'regular_unit_price': f'{reg_price:.2f}',
            'applied_unit_price': f'{tier_unit:.2f}',
            'applied_tier_label': (
                format_tier_label(applied_t['min_quantity'], applied_t.get('max_quantity'))
                if applied_t is not None
                else 'Regular price'
            ),
            'applied_tier_min_qty': applied_t['min_quantity'] if applied_t is not None else None,
            'applied_tier_max_qty': applied_t.get('max_quantity') if applied_t is not None else None,
            'next_tier': next_t,
        }
        # Keep backward-compatible key by `size` when not already taken by a different profile
        if size not in size_groups_summary or (prof and prof.is_default):
            size_groups_summary[size] = summary_entry
        else:
            size_groups_summary[f"{prof_id}:{size}"] = summary_entry

    priced_items: List[Dict[str, Any]] = []
    regular_subtotal = Decimal('0.00')
    subtotal = Decimal('0.00')
    bulk_savings = Decimal('0.00')

    for info in resolved_lines:
        entry = info['entry']
        poster = info['poster']
        sp = info['size_pricing']
        eff_profile = info['profile']
        gsize = info['gsize']
        size = entry['size']
        qty = entry['quantity']
        kind = info['kind']
        pool_key = info['pool_key']
        wants_frame = bool(entry.get('is_framed', False))
        frame_mode = get_effective_frame_mode(poster, eff_profile)

        # Resolve per-size frame price
        if sp is not None and sp.frame_price is not None:
            resolved_frame_price = money(sp.frame_price)
        elif gsize is not None:
            resolved_frame_price = money(gsize.frame_price)
        else:
            resolved_frame_price = Decimal('0.00')

        if kind == 'LEGACY':
            reg_poster_unit = money(poster.base_price)
            poster_unit = reg_poster_unit
            applied_label = 'Regular price'
            applied_min = None
            applied_max = None
            next_tier_data = None
            group_qty = qty
            out_mode = PRICING_MODE_SPECIAL
            pricing_source = 'DEFAULT_FALLBACK'
        elif kind == PRICING_MODE_SPECIAL:
            # SPECIAL admin-controlled product: strictly fixed DB price, NO global discounts
            reg_poster_unit = money(sp.base_price if sp is not None else poster.base_price)
            poster_unit = reg_poster_unit
            applied_label = 'Special fixed price'
            applied_min = None
            applied_max = None
            next_tier_data = None
            group_qty = qty
            out_mode = PRICING_MODE_SPECIAL
            pricing_source = 'PRODUCT_OVERRIDE'
        else:
            # STANDARD profile-pooled product
            prof_tiers_map, _ = _get_tiers_for_profile(eff_profile)
            active_tiers = prof_tiers_map.get(size) or fallback_global_grouped.get(size, [])
            if active_tiers:
                reg_poster_unit = _global_regular_price(active_tiers, size)
            elif gsize is not None:
                reg_poster_unit = money(gsize.base_price)
            elif sp is not None:
                reg_poster_unit = money(sp.base_price)
            else:
                reg_poster_unit = money(poster.base_price)

            if info['eligible_for_global'] and active_tiers:
                group_qty = pool_qty_by_key.get(pool_key, qty)
                poster_unit, applied_t, next_tier_data = _match_tier_for_quantity(
                    active_tiers,
                    group_qty,
                    reg_poster_unit,
                )
                applied_label = (
                    format_tier_label(applied_t['min_quantity'], applied_t.get('max_quantity'))
                    if applied_t is not None
                    else 'Regular price'
                )
                applied_min = applied_t['min_quantity'] if applied_t is not None else None
                applied_max = applied_t.get('max_quantity') if applied_t is not None else None
            else:
                group_qty = qty
                poster_unit = reg_poster_unit
                applied_label = 'Regular price'
                applied_min = None
                applied_max = None
                next_tier_data = None
            out_mode = PRICING_MODE_STANDARD
            pricing_source = 'GLOBAL_PROFILE' if eff_profile is not None else 'DEFAULT_FALLBACK'

        if wants_frame:
            reg_unit, frame_comp = compute_framed_price(reg_poster_unit, resolved_frame_price, frame_mode)
            unit_price, _ = compute_framed_price(poster_unit, resolved_frame_price, frame_mode)
            # In TOTAL frame pricing mode, frame_price is the complete fixed framed price
            if frame_mode == 'TOTAL':
                applied_label = 'Framed package price'
                next_tier_data = None
                applied_min = None
                applied_max = None
        else:
            reg_unit = reg_poster_unit
            unit_price = poster_unit
            frame_comp = Decimal('0.00')

        line_regular_total = money(reg_unit * qty)
        line_total = money(unit_price * qty)
        line_savings = money(max(Decimal('0.00'), line_regular_total - line_total))
        discount_pct = (
            money((line_savings / line_regular_total) * Decimal('100'))
            if line_regular_total > Decimal('0.00') and line_savings > Decimal('0.00')
            else Decimal('0.00')
        )

        regular_subtotal += line_regular_total
        subtotal += line_total
        bulk_savings += line_savings

        priced_items.append({
            'poster_id': poster.id,
            'poster_title': poster.title,
            'title': poster.title,
            'size': size,
            'is_framed': wants_frame,
            'frame_type': entry.get('frame_type', 'None'),
            'frame_price': frame_comp,
            'frame_pricing_mode': frame_mode,
            'quantity': qty,
            'pricing_mode': out_mode,
            'pricing_source': pricing_source,
            'pricing_profile_id': eff_profile.id if eff_profile else None,
            'pricing_profile_name': eff_profile.name if eff_profile else '',
            'global_group_quantity': group_qty if out_mode == PRICING_MODE_STANDARD else None,
            'regular_poster_unit_price': reg_poster_unit,
            'poster_unit_price': poster_unit,
            'regular_unit_price': reg_unit,
            'unit_price': unit_price,
            'regular_total': line_regular_total,
            'poster_subtotal': money(poster_unit * qty) if (not wants_frame or frame_mode == 'ADDITIONAL') else line_total,
            'frame_subtotal': money(frame_comp * qty) if (wants_frame and frame_mode == 'ADDITIONAL') else Decimal('0.00'),
            'total_price': line_total,
            'subtotal': line_total,
            'savings': line_savings,
            'bulk_savings': line_savings,
            'discount_percent': discount_pct,
            'bulk_discount_applied': bool(unit_price < reg_unit),
            'applied_tier_label': applied_label,
            'applied_tier_min_qty': applied_min,
            'applied_tier_max_qty': applied_max,
            'next_tier': next_tier_data,
            'pricing_version': current_version,
            'currency': 'INR',
        })

    return {
        'items': priced_items,
        'size_groups': size_groups_summary,
        'regular_subtotal': money(regular_subtotal),
        'bulk_savings': money(bulk_savings),
        'subtotal': money(subtotal),
        'pricing_version': current_version,
        'currency': 'INR',
    }


def calculate_poster_price(
    poster_or_id: Any,
    size: str,
    quantity: int,
    *,
    existing_cart_qty_for_size: int = 0,
    is_framed: bool = False,
    frame_type: str = 'None',
    custom_option_id: Optional[int] = None,
    collection_id: Optional[int] = None,
    collection_option_name: Optional[str] = None,
    enforce_active: bool = True,
) -> Dict[str, Any]:
    """
    Single-poster convenience wrapper delegating straight to the centralised pricing engine.
    Supports:
    - Assigned GlobalPricingProfile + quantity tiers
    - Framed and Unframed pricing (both ADDITIONAL and TOTAL frame pricing modes)
    - Product-specific custom pricing options
    - Valid collection context pricing overrides
    - `existing_cart_qty_for_size` for accurate mixed-design cart previews
    """
    from .pricing_profiles_service import (
        ProfilePricingError,
        compute_framed_price,
        get_effective_frame_mode,
        get_effective_profile_for_poster,
        get_profile_tiers_by_size,
        resolve_single_line_price,
    )

    if isinstance(poster_or_id, Poster):
        poster = poster_or_id
        posters_map = {poster.id: poster}
        pid = poster.id
    else:
        try:
            pid = int(poster_or_id)
        except (TypeError, ValueError):
            raise PricingCalculationError('Invalid product ID.', code='invalid_product_id', status_code=400)
        poster = (
            Poster.objects.select_related('pricing_profile')
            .prefetch_related('size_pricings__tiers', 'pricing_profile__sizes__tiers', 'custom_pricing_options', 'materials')
            .filter(pk=pid)
            .first()
        )
        if not poster:
            raise PricingCalculationError(
                f'Poster ID {pid} does not exist.',
                code='product_not_found',
                status_code=404,
            )
        posters_map = {poster.id: poster}

    try:
        extra_qty = max(0, int(existing_cart_qty_for_size or 0))
    except (TypeError, ValueError):
        extra_qty = 0

    try:
        requested_qty = int(quantity)
    except (TypeError, ValueError):
        raise PricingCalculationError('Quantity must be a positive whole number.', code='invalid_quantity')
    if requested_qty < 1:
        raise PricingCalculationError('Quantity must be at least 1.', code='invalid_quantity')

    wants_frame = bool(is_framed or (frame_type and str(frame_type).strip().lower() not in ('', 'none', 'unframed')))
    norm_size = str(size or 'A4').strip().upper()
    current_version = get_pricing_version()

    # Handle custom option or collection override directly via resolve_single_line_price
    if custom_option_id or collection_id:
        try:
            resolved = resolve_single_line_price(
                poster,
                size=norm_size,
                is_framed=wants_frame,
                frame_type=frame_type,
                custom_option_id=custom_option_id,
                collection_id=collection_id,
                collection_option_name=collection_option_name,
            )
        except ProfilePricingError as exc:
            raise PricingCalculationError(exc.detail, code=exc.code, status_code=exc.status_code) from exc

        if custom_option_id or resolved['pricing_source'] == 'COLLECTION':
            unit_p = money(resolved['unit_price'])
            frame_comp = money(resolved['frame_price'])
            line_total = money(unit_p * requested_qty)
            return {
                'poster_id': poster.id,
                'poster_title': poster.title,
                'title': poster.title,
                'size': norm_size,
                'is_framed': bool(resolved['is_framed']),
                'frame_type': resolved['frame_type'],
                'frame_price': frame_comp,
                'frame_pricing_mode': resolved.get('frame_pricing_mode', 'ADDITIONAL'),
                'quantity': requested_qty,
                'pricing_mode': getattr(poster, 'pricing_mode', PRICING_MODE_STANDARD),
                'pricing_source': resolved['pricing_source'],
                'pricing_profile_id': resolved.get('pricing_profile_id'),
                'pricing_profile_name': resolved.get('pricing_profile_name', ''),
                'global_group_quantity': None,
                'regular_poster_unit_price': unit_p,
                'poster_unit_price': unit_p,
                'regular_unit_price': unit_p,
                'unit_price': unit_p,
                'regular_total': line_total,
                'poster_subtotal': line_total,
                'frame_subtotal': money(frame_comp * requested_qty),
                'total_price': line_total,
                'subtotal': line_total,
                'savings': Decimal('0.00'),
                'bulk_savings': Decimal('0.00'),
                'discount_percent': Decimal('0.00'),
                'bulk_discount_applied': False,
                'applied_tier_label': (
                    f"Collection: {resolved['collection_name']}"
                    if resolved['pricing_source'] == 'COLLECTION'
                    else (resolved['custom_option_name'] or 'Custom option')
                ),
                'applied_tier_min_qty': None,
                'applied_tier_max_qty': None,
                'next_tier': None,
                'pricing_version': current_version,
                'currency': 'INR',
            }

    result = calculate_cart_pricing(
        [{'poster_id': pid, 'size': norm_size, 'quantity': requested_qty, 'is_framed': wants_frame, 'frame_type': frame_type}],
        posters=posters_map,
        enforce_active=enforce_active,
    )
    line = result['items'][0]

    # Adjust preview tier when caller passes existing eligible cart quantity for same profile+size
    if extra_qty > 0 and line['pricing_mode'] == PRICING_MODE_STANDARD:
        eff_profile = get_effective_profile_for_poster(poster)
        frame_mode = get_effective_frame_mode(poster, eff_profile)
        all_configs = list(poster.size_pricings.all())
        sp = next((c for c in all_configs if c.size == norm_size), None)
        gsize = eff_profile.sizes.filter(size_code=norm_size).first() if eff_profile is not None else None
        if (
            (sp is None or sp.bulk_discount_enabled)
            and (gsize is None or gsize.bulk_discount_enabled)
            and getattr(poster, 'bulk_discount_enabled', True)
            and getattr(poster, 'allow_bulk_purchase', True)
        ):
            prof_tiers = get_profile_tiers_by_size(eff_profile).get(norm_size) if eff_profile is not None else None
            active_tiers = prof_tiers or _load_global_tiers_by_size().get(norm_size, [])
            if active_tiers:
                reg_poster_unit = _global_regular_price(active_tiers, norm_size)
                combined = requested_qty + extra_qty
                poster_unit, applied_t, next_t = _match_tier_for_quantity(active_tiers, combined, reg_poster_unit)
                if wants_frame:
                    frame_val = money(sp.frame_price) if (sp and sp.frame_price is not None) else (money(gsize.frame_price) if gsize else Decimal('0.00'))
                    reg_unit, frame_comp = compute_framed_price(reg_poster_unit, frame_val, frame_mode)
                    unit_price, _ = compute_framed_price(poster_unit, frame_val, frame_mode)
                    if frame_mode == 'TOTAL':
                        next_t = None
                else:
                    reg_unit = reg_poster_unit
                    unit_price = poster_unit
                    frame_comp = Decimal('0.00')
                line_regular_total = money(reg_unit * requested_qty)
                line_total = money(unit_price * requested_qty)
                line_savings = money(max(Decimal('0.00'), line_regular_total - line_total))
                line.update({
                    'global_group_quantity': combined,
                    'regular_poster_unit_price': reg_poster_unit,
                    'poster_unit_price': poster_unit,
                    'regular_unit_price': reg_unit,
                    'unit_price': unit_price,
                    'frame_price': frame_comp,
                    'regular_total': line_regular_total,
                    'poster_subtotal': money(poster_unit * requested_qty) if (not wants_frame or frame_mode == 'ADDITIONAL') else line_total,
                    'frame_subtotal': money(frame_comp * requested_qty) if (wants_frame and frame_mode == 'ADDITIONAL') else Decimal('0.00'),
                    'total_price': line_total,
                    'subtotal': line_total,
                    'savings': line_savings,
                    'bulk_savings': line_savings,
                    'discount_percent': (
                        money((line_savings / line_regular_total) * Decimal('100'))
                        if line_regular_total > Decimal('0.00') and line_savings > Decimal('0.00')
                        else Decimal('0.00')
                    ),
                    'bulk_discount_applied': bool(unit_price < reg_unit),
                    'applied_tier_label': (
                        'Framed package price' if (wants_frame and frame_mode == 'TOTAL') else (
                            format_tier_label(applied_t['min_quantity'], applied_t.get('max_quantity'))
                            if applied_t is not None
                            else 'Regular price'
                        )
                    ),
                    'applied_tier_min_qty': applied_t['min_quantity'] if applied_t is not None else None,
                    'applied_tier_max_qty': applied_t.get('max_quantity') if applied_t is not None else None,
                    'next_tier': next_t,
                })

    return line


def serialize_price_breakdown(breakdown: Dict[str, Any]) -> Dict[str, Any]:
    return {
        'poster_id': breakdown['poster_id'],
        'poster_title': breakdown['poster_title'],
        'size': breakdown['size'],
        'is_framed': bool(breakdown.get('is_framed', False)),
        'frame_type': breakdown.get('frame_type', 'None'),
        'frame_price': f"{breakdown.get('frame_price', Decimal('0.00')):.2f}",
        'frame_pricing_mode': breakdown.get('frame_pricing_mode', 'ADDITIONAL'),
        'quantity': breakdown['quantity'],
        'pricing_mode': breakdown.get('pricing_mode', PRICING_MODE_STANDARD),
        'pricing_source': breakdown.get('pricing_source', ''),
        'pricing_profile_id': breakdown.get('pricing_profile_id'),
        'pricing_profile_name': breakdown.get('pricing_profile_name', ''),
        'global_group_quantity': breakdown.get('global_group_quantity'),
        'regular_poster_unit_price': f"{breakdown.get('regular_poster_unit_price', breakdown['regular_unit_price']):.2f}",
        'poster_unit_price': f"{breakdown.get('poster_unit_price', breakdown['unit_price']):.2f}",
        'regular_unit_price': f"{breakdown['regular_unit_price']:.2f}",
        'unit_price': f"{breakdown['unit_price']:.2f}",
        'regular_total': f"{breakdown['regular_total']:.2f}",
        'poster_subtotal': f"{breakdown.get('poster_subtotal', breakdown['total_price']):.2f}",
        'frame_subtotal': f"{breakdown.get('frame_subtotal', Decimal('0.00')):.2f}",
        'total_price': f"{breakdown['total_price']:.2f}",
        'savings': f"{breakdown['savings']:.2f}",
        'discount_percent': f"{breakdown['discount_percent']:.2f}",
        'bulk_discount_applied': breakdown['bulk_discount_applied'],
        'applied_tier_label': breakdown['applied_tier_label'],
        'applied_tier_min_qty': breakdown['applied_tier_min_qty'],
        'applied_tier_max_qty': breakdown['applied_tier_max_qty'],
        'next_tier': breakdown['next_tier'],
        'pricing_version': breakdown.get('pricing_version', get_pricing_version()),
        'currency': breakdown['currency'],
    }


def serialize_cart_pricing_breakdown(cart_result: Dict[str, Any]) -> Dict[str, Any]:
    return {
        'items': [serialize_price_breakdown(item) for item in cart_result['items']],
        'size_groups': cart_result['size_groups'],
        'regular_subtotal': f"{cart_result['regular_subtotal']:.2f}",
        'bulk_savings': f"{cart_result['bulk_savings']:.2f}",
        'subtotal': f"{cart_result['subtotal']:.2f}",
        'pricing_version': cart_result.get('pricing_version', get_pricing_version()),
        'currency': cart_result['currency'],
    }


# ============================================================================
# Bulk Admin Pricing Operations (Per-Record Transaction Safety)
# ============================================================================

def bulk_update_poster_pricing(
    *,
    action: str,
    ids: List[int],
    pricing_mode: Optional[str] = None,
    size_prices: Optional[Dict[str, Any]] = None,
    switch_to_special: bool = True,
) -> Dict[str, Any]:
    """
    Executes bulk pricing actions safely with per-product transactions and
    explicit partial-success reporting. Never modifies unselected products.
    """
    allowed_actions = {'set_mode', 'apply_global', 'update_special_prices'}
    if action not in allowed_actions:
        raise PricingValidationError(f"Unsupported bulk pricing action '{action}'.")

    if not isinstance(ids, list) or not ids:
        raise PricingValidationError('Provide a non-empty list of product IDs.')

    dedup_ids: List[int] = []
    seen = set()
    for raw_id in ids:
        try:
            pid = int(raw_id)
        except (TypeError, ValueError):
            raise PricingValidationError('Invalid product ID in bulk request.')
        if pid not in seen:
            seen.add(pid)
            dedup_ids.append(pid)

    target_mode = None
    if action == 'apply_global':
        target_mode = PRICING_MODE_STANDARD
    elif action == 'set_mode':
        target_mode = str(pricing_mode or '').strip().upper()
        if target_mode not in VALID_PRICING_MODES:
            raise PricingValidationError("`pricing_mode` must be 'STANDARD' or 'SPECIAL'.")

    validated_size_prices: Dict[str, Decimal] = {}
    if action == 'update_special_prices':
        if not isinstance(size_prices, dict) or not size_prices:
            raise PricingValidationError('Select at least one size price (A5, A4, or A3) to update.')
        for raw_size, raw_price in size_prices.items():
            size = str(raw_size).strip().upper()
            if size not in SUPPORTED_POSTER_SIZE_SET:
                raise PricingValidationError(f"Invalid poster size '{raw_size}'. Allowed: A5, A4, A3.")
            try:
                price_val = money(raw_price)
            except (InvalidOperation, ValueError, TypeError):
                raise PricingValidationError(f'{size}: Enter a valid price.')
            if price_val <= Decimal('0.00'):
                raise PricingValidationError(f'{size}: Price must be greater than zero.')
            validated_size_prices[size] = price_val

    global_by_size = {e['size']: money(e['base_price']) for e in get_global_pricing_table()}

    results = []
    succeeded = 0
    failed = 0

    for pid in dedup_ids:
        try:
            with transaction.atomic():
                poster = Poster.objects.select_for_update().get(pk=pid)
                label = poster.title or f'Poster #{pid}'

                if action in ('apply_global', 'set_mode'):
                    ensure_size_pricing_rows(poster)
                    poster.pricing_mode = target_mode
                    if target_mode == PRICING_MODE_STANDARD:
                        poster.bulk_discount_enabled = True
                        enabled_a4 = PosterSizePricing.objects.filter(poster=poster, size='A4', is_enabled=True).exists()
                        if enabled_a4:
                            poster.base_price = global_by_size.get('A4', poster.base_price)
                        else:
                            first_en = PosterSizePricing.objects.filter(poster=poster, is_enabled=True).first()
                            if first_en:
                                poster.base_price = global_by_size.get(first_en.size, poster.base_price)
                        poster.save(update_fields=['pricing_mode', 'bulk_discount_enabled', 'base_price', 'updated_at'])
                        msg = 'Switched to Standard Global Pricing.'
                    else:
                        poster.save(update_fields=['pricing_mode', 'updated_at'])
                        msg = 'Switched to Special Admin-Controlled Pricing.'

                    succeeded += 1
                    results.append({'id': pid, 'label': label, 'status': 'success', 'message': msg})

                elif action == 'update_special_prices':
                    if not switch_to_special and poster.pricing_mode != PRICING_MODE_SPECIAL:
                        failed += 1
                        results.append({
                            'id': pid,
                            'label': label,
                            'status': 'failed',
                            'message': 'Skipped: product uses Standard Global Pricing.',
                        })
                        continue

                    ensure_size_pricing_rows(poster)
                    updated_labels = []
                    for size, price_val in validated_size_prices.items():
                        sp, _ = PosterSizePricing.objects.update_or_create(
                            poster=poster,
                            size=size,
                            defaults={'base_price': price_val, 'is_enabled': True},
                        )
                        updated_labels.append(f'{size} ₹{sp.base_price:.2f}')

                    update_fields = ['updated_at']
                    if switch_to_special and poster.pricing_mode != PRICING_MODE_SPECIAL:
                        poster.pricing_mode = PRICING_MODE_SPECIAL
                        update_fields.append('pricing_mode')
                    if 'A4' in validated_size_prices:
                        poster.base_price = validated_size_prices['A4']
                        update_fields.append('base_price')
                    elif poster.base_price <= Decimal('0.00'):
                        first_price = next(iter(validated_size_prices.values()))
                        poster.base_price = first_price
                        update_fields.append('base_price')
                    poster.save(update_fields=update_fields)

                    succeeded += 1
                    results.append({
                        'id': pid,
                        'label': label,
                        'status': 'success',
                        'message': f"Updated {', '.join(updated_labels)}.",
                    })
        except Poster.DoesNotExist:
            failed += 1
            results.append({
                'id': pid,
                'label': f'Poster #{pid}',
                'status': 'failed',
                'message': 'Product not found.',
            })
        except Exception as exc:
            failed += 1
            results.append({
                'id': pid,
                'label': f'Poster #{pid}',
                'status': 'failed',
                'message': str(exc),
            })

    if succeeded > 0:
        bump_pricing_version()

    return {
        'total': len(dedup_ids),
        'succeeded_count': succeeded,
        'failed_count': failed,
        'results': results,
    }
