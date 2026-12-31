"""
Centralised Multi-Profile Global Pricing, Frame Pricing,
Custom Option & Collection Pricing Resolution Service
-----------------------------------------------------
Single source of truth for:
1. Global Pricing Profile CRUD helpers (create, update, duplicate, delete guard).
2. Frame price computation supporting both:
   - ADDITIONAL: final_framed_price = poster_unit_price + frame_price
   - TOTAL:      final_framed_price = frame_price
3. Deterministic pricing resolution hierarchy (never double-charging):
   1) Valid Collection Pricing (only when accessed/purchased within that active collection)
   2) Product-Specific Custom Pricing Option
   3) Product-Specific Override of Global Pricing (SPECIAL mode or per-size overrides)
   4) Assigned Global Pricing Profile (or default active GlobalPricingProfile)
   5) Existing GlobalPosterPricingTier / Poster.base_price fallback
"""

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any, Dict, List, Optional, Tuple

from django.db import transaction
from django.utils.text import slugify

from .models import (
    Collection,
    CollectionItem,
    FrameType,
    GlobalPosterPricingTier,
    GlobalPricingProfile,
    GlobalPricingProfileTier,
    GlobalPricingSize,
    Poster,
    PosterSizePricing,
    ProductCustomPricingOption,
    ProductMaterial,
)

from .pricing_version import bump_pricing_version, get_pricing_version

CENT = Decimal('0.01')


def _format_profile_tier_label(min_q: Optional[int], max_q: Optional[int]) -> str:
    if min_q is None:
        return 'Regular price'
    if max_q is None:
        return f'{min_q}+ posters'
    if min_q == max_q:
        return f'{min_q} {"poster" if min_q == 1 else "posters"}'
    return f'{min_q}–{max_q} posters'


def get_profile_tiers_by_size(profile: Optional[GlobalPricingProfile], *, include_inactive: bool = False) -> Dict[str, List[Dict[str, Any]]]:
    """
    Returns ordered quantity tiers grouped by size_code for the given GlobalPricingProfile.
    This makes GlobalPricingProfile / GlobalPricingSize / GlobalPricingProfileTier the
    primary authoritative source instead of the legacy GlobalPosterPricingTier table.
    """
    grouped: Dict[str, List[Dict[str, Any]]] = {}
    if profile is None:
        return grouped

    sizes_qs = profile.sizes.prefetch_related('tiers').all().order_by('display_order', 'id')
    for gsize in sizes_qs:
        if not include_inactive and not gsize.is_enabled:
            continue
        tiers_list = list(gsize.tiers.all().order_by('min_quantity', 'id'))
        active_rows = []
        for t in tiers_list:
            if not include_inactive and not t.is_active:
                continue
            p_str = f'{to_decimal_money(t.price_per_poster):.2f}'
            active_rows.append({
                'id': t.id,
                'min_quantity': t.min_quantity,
                'max_quantity': t.max_quantity,
                'label': _format_profile_tier_label(t.min_quantity, t.max_quantity),
                'tier_price': p_str,
                'price_per_poster': p_str,
                'is_active': t.is_active,
            })
        if not active_rows and gsize.base_price is not None:
            p_str = f'{to_decimal_money(gsize.base_price):.2f}'
            active_rows.append({
                'id': None,
                'min_quantity': 1,
                'max_quantity': None,
                'label': '1+ posters',
                'tier_price': p_str,
                'price_per_poster': p_str,
                'is_active': True,
            })
        grouped[gsize.size_code] = active_rows
    return grouped

DEFAULT_REFERENCE_FRAME_PRICES = {
    'A5': {'name': 'A5', 'dimensions': '14.8 × 21 cm', 'base_price': Decimal('59.00'), 'frame_price': Decimal('299.00'), 'is_popular': False, 'order': 0},
    'A4': {'name': 'A4', 'dimensions': '21 × 29.7 cm', 'base_price': Decimal('69.00'), 'frame_price': Decimal('499.00'), 'is_popular': True, 'order': 1},
    'A3': {'name': 'A3', 'dimensions': '29.7 × 42 cm', 'base_price': Decimal('149.00'), 'frame_price': Decimal('999.00'), 'is_popular': False, 'order': 2},
}


class ProfilePricingError(Exception):
    def __init__(self, detail: str, *, code: str = 'invalid_pricing_profile', status_code: int = 400):
        super().__init__(detail)
        self.detail = detail
        self.code = code
        self.status_code = status_code


def to_decimal_money(value: Any, *, field_label: str = 'Price', allow_zero: bool = True) -> Decimal:
    if isinstance(value, bool) or value is None or str(value).strip() == '':
        raise ProfilePricingError(f'{field_label} is required.')
    try:
        dec = value if isinstance(value, Decimal) else Decimal(str(value).strip())
    except (InvalidOperation, ValueError, TypeError):
        raise ProfilePricingError(f'{field_label} must be a valid number.')
    if not dec.is_finite():
        raise ProfilePricingError(f'{field_label} must be a finite number.')
    dec = dec.quantize(CENT, rounding=ROUND_HALF_UP)
    if allow_zero:
        if dec < Decimal('0.00'):
            raise ProfilePricingError(f'{field_label} cannot be negative.')
    else:
        if dec <= Decimal('0.00'):
            raise ProfilePricingError(f'{field_label} must be greater than zero.')
    return dec


def compute_framed_price(
    poster_unit_price: Decimal,
    frame_price: Decimal,
    frame_pricing_mode: str,
) -> Tuple[Decimal, Decimal]:
    """
    Returns (final_unit_price, frame_component_amount) using Decimal arithmetic.
    - ADDITIONAL: final = poster_unit_price + frame_price
    - TOTAL:      final = frame_price (frame_price represents full framed product price)
    """
    base = to_decimal_money(poster_unit_price, field_label='Poster price')
    frame = to_decimal_money(frame_price, field_label='Frame price')
    mode = (frame_pricing_mode or GlobalPricingProfile.FRAME_PRICING_MODE_ADDITIONAL).upper()
    if mode == GlobalPricingProfile.FRAME_PRICING_MODE_TOTAL:
        return frame, frame
    return (base + frame).quantize(CENT, rounding=ROUND_HALF_UP), frame


def get_default_profile() -> Optional[GlobalPricingProfile]:
    """Returns default active profile, falling back to first active profile."""
    profile = (
        GlobalPricingProfile.objects.filter(is_default=True, is_active=True)
        .prefetch_related('sizes__tiers')
        .first()
    )
    if profile:
        return profile
    return (
        GlobalPricingProfile.objects.filter(is_active=True)
        .prefetch_related('sizes__tiers')
        .order_by('-is_default', 'id')
        .first()
    )


def get_effective_profile_for_poster(poster: Poster) -> Optional[GlobalPricingProfile]:
    if getattr(poster, 'pricing_profile_id', None) and poster.pricing_profile:
        if poster.pricing_profile.is_active:
            return poster.pricing_profile
    return get_default_profile()


def get_effective_frame_mode(poster: Optional[Poster], profile: Optional[GlobalPricingProfile]) -> str:
    override = (getattr(poster, 'frame_pricing_mode', '') or '').strip().upper()
    if override in (GlobalPricingProfile.FRAME_PRICING_MODE_ADDITIONAL, GlobalPricingProfile.FRAME_PRICING_MODE_TOTAL):
        return override
    if profile and profile.frame_pricing_mode in (
        GlobalPricingProfile.FRAME_PRICING_MODE_ADDITIONAL,
        GlobalPricingProfile.FRAME_PRICING_MODE_TOTAL,
    ):
        return profile.frame_pricing_mode
    return GlobalPricingProfile.FRAME_PRICING_MODE_ADDITIONAL


def get_default_frame_type_name() -> str:
    ft = FrameType.objects.filter(is_active=True).order_by('-is_default', 'display_order', 'id').first()
    return ft.name if ft else 'Standard Frame'


def ensure_default_profile_seeded() -> GlobalPricingProfile:
    """Idempotently creates FrameType and default GlobalPricingProfile with reference frame prices."""
    FrameType.objects.get_or_create(
        code='STANDARD_FRAME',
        defaults={
            'name': 'Standard Frame',
            'description': 'Global frame configuration for framed posters.',
            'is_default': True,
            'is_active': True,
            'display_order': 0,
        },
    )

    profile = GlobalPricingProfile.objects.filter(is_default=True).first()
    if not profile:
        profile = GlobalPricingProfile.objects.create(
            name='Standard Pricing',
            slug='standard-pricing',
            description='Default global pricing profile with A5/A4/A3 poster and frame pricing.',
            is_default=True,
            is_active=True,
            allow_framed=True,
            allow_unframed=True,
            frame_pricing_mode=GlobalPricingProfile.FRAME_PRICING_MODE_ADDITIONAL,
        )

    if not profile.sizes.exists():
        legacy_tiers = list(GlobalPosterPricingTier.objects.filter(is_active=True).order_by('size', 'min_quantity'))
        tiers_by_size: Dict[str, List[GlobalPosterPricingTier]] = {}
        for lt in legacy_tiers:
            tiers_by_size.setdefault(lt.size, []).append(lt)

        for code, ref in DEFAULT_REFERENCE_FRAME_PRICES.items():
            matched_tiers = tiers_by_size.get(code, [])
            base_price = ref['base_price']
            if matched_tiers:
                t1 = next((t for t in matched_tiers if t.min_quantity <= 1 and (t.max_quantity is None or t.max_quantity >= 1)), matched_tiers[0])
                base_price = t1.price_per_poster
            gsize = GlobalPricingSize.objects.create(
                profile=profile,
                size_code=code,
                name=ref['name'],
                dimensions=ref['dimensions'],
                is_popular=ref['is_popular'],
                base_price=base_price,
                frame_price=ref['frame_price'],
                allow_framed=True,
                allow_unframed=True,
                is_enabled=True,
                bulk_discount_enabled=True,
                display_order=ref['order'],
            )
            for t in matched_tiers:
                GlobalPricingProfileTier.objects.create(
                    pricing_size=gsize,
                    min_quantity=t.min_quantity,
                    max_quantity=t.max_quantity,
                    price_per_poster=t.price_per_poster,
                    is_active=t.is_active,
                )

    return profile


def _unique_profile_slug(name: str, exclude_id: Optional[int] = None) -> str:
    base = slugify(name) or 'pricing-profile'
    slug = base
    counter = 2
    qs = GlobalPricingProfile.objects.all()
    if exclude_id:
        qs = qs.exclude(pk=exclude_id)
    while qs.filter(slug=slug).exists():
        slug = f'{base}-{counter}'
        counter += 1
    return slug


def _sync_legacy_global_tiers_from_default(profile: GlobalPricingProfile) -> None:
    """Keeps legacy GlobalPosterPricingTier table synchronized with the default profile for backwards compatibility."""
    if not profile.is_default:
        return
    for gsize in profile.sizes.prefetch_related('tiers').all():
        if gsize.size_code not in ('A5', 'A4', 'A3'):
            continue
        tiers = list(gsize.tiers.all().order_by('min_quantity', 'id'))
        GlobalPosterPricingTier.objects.filter(size=gsize.size_code).delete()
        if tiers:
            GlobalPosterPricingTier.objects.bulk_create([
                GlobalPosterPricingTier(
                    size=gsize.size_code,
                    min_quantity=t.min_quantity,
                    max_quantity=t.max_quantity,
                    price_per_poster=t.price_per_poster,
                    is_active=t.is_active,
                )
                for t in tiers
            ])
        elif gsize.is_enabled and gsize.base_price is not None:
            GlobalPosterPricingTier.objects.create(
                size=gsize.size_code,
                min_quantity=1,
                max_quantity=None,
                price_per_poster=gsize.base_price,
                is_active=True,
            )


def serialize_profile(profile: GlobalPricingProfile, *, include_products: bool = False) -> Dict[str, Any]:
    sizes_data = []
    for gsize in profile.sizes.prefetch_related('tiers').all().order_by('display_order', 'id'):
        tiers_data = [
            {
                'id': t.id,
                'min_quantity': t.min_quantity,
                'max_quantity': t.max_quantity,
                'price_per_poster': f'{t.price_per_poster:.2f}',
                'tier_price': f'{t.price_per_poster:.2f}',
                'is_active': t.is_active,
            }
            for t in gsize.tiers.all().order_by('min_quantity', 'id')
        ]
        framed_preview, _ = compute_framed_price(gsize.base_price, gsize.frame_price, profile.frame_pricing_mode)
        sizes_data.append({
            'id': gsize.id,
            'size_code': gsize.size_code,
            'size': gsize.size_code,
            'name': gsize.name or gsize.size_code,
            'dimensions': gsize.dimensions,
            'is_popular': gsize.is_popular,
            'base_price': f'{gsize.base_price:.2f}',
            'frame_price': f'{gsize.frame_price:.2f}',
            'framed_total_preview': f'{framed_preview:.2f}',
            'allow_framed': gsize.allow_framed,
            'allow_unframed': gsize.allow_unframed,
            'is_enabled': gsize.is_enabled,
            'bulk_discount_enabled': gsize.bulk_discount_enabled,
            'display_order': gsize.display_order,
            'tiers': tiers_data,
        })

    assigned_qs = profile.posters.filter(is_archived=False)
    assigned_count = assigned_qs.count()
    data = {
        'id': profile.id,
        'name': profile.name,
        'slug': profile.slug,
        'description': profile.description,
        'is_default': profile.is_default,
        'is_active': profile.is_active,
        'allow_framed': profile.allow_framed,
        'allow_unframed': profile.allow_unframed,
        'frame_pricing_mode': profile.frame_pricing_mode,
        'sizes': sizes_data,
        'assigned_product_count': assigned_count,
        'created_at': profile.created_at.isoformat() if profile.created_at else None,
        'updated_at': profile.updated_at.isoformat() if profile.updated_at else None,
    }
    if include_products:
        data['assigned_products'] = list(
            assigned_qs.values('id', 'title', 'bengali_title', 'sku', 'is_active', 'pricing_mode')[:200]
        )
    return data


def _save_profile_sizes(profile: GlobalPricingProfile, raw_sizes: List[Dict[str, Any]]) -> None:
    if not isinstance(raw_sizes, list) or not raw_sizes:
        raise ProfilePricingError('At least one poster size configuration is required.')

    seen_codes = set()
    kept_codes = set()

    for idx, entry in enumerate(raw_sizes):
        if not isinstance(entry, dict):
            raise ProfilePricingError(f'Size entry #{idx + 1} must be an object.')
        size_code = str(entry.get('size_code') or entry.get('size') or '').strip().upper()
        if not size_code:
            raise ProfilePricingError(f'Size entry #{idx + 1}: size code is required.')
        if len(size_code) > 20:
            raise ProfilePricingError(f'Size code "{size_code}" is too long (max 20 chars).')
        if size_code in seen_codes:
            raise ProfilePricingError(f'Duplicate size "{size_code}" in pricing profile.')
        seen_codes.add(size_code)
        kept_codes.add(size_code)

        base_price = to_decimal_money(entry.get('base_price', '0.00'), field_label=f'{size_code} base price')
        frame_price = to_decimal_money(entry.get('frame_price', '0.00'), field_label=f'{size_code} frame price')
        is_enabled = bool(entry.get('is_enabled', True))
        if is_enabled and base_price <= Decimal('0.00') and profile.allow_unframed and bool(entry.get('allow_unframed', True)):
            raise ProfilePricingError(f'{size_code}: Base price must be greater than zero.')

        gsize, _ = GlobalPricingSize.objects.update_or_create(
            profile=profile,
            size_code=size_code,
            defaults={
                'name': str(entry.get('name') or size_code).strip()[:60],
                'dimensions': str(entry.get('dimensions') or '').strip()[:100],
                'is_popular': bool(entry.get('is_popular', False)),
                'base_price': base_price,
                'frame_price': frame_price,
                'allow_framed': bool(entry.get('allow_framed', True)),
                'allow_unframed': bool(entry.get('allow_unframed', True)),
                'is_enabled': is_enabled,
                'bulk_discount_enabled': bool(entry.get('bulk_discount_enabled', True)),
                'display_order': int(entry.get('display_order', idx)),
            },
        )

        raw_tiers = entry.get('tiers')
        if isinstance(raw_tiers, list):
            gsize.tiers.all().delete()
            new_tiers = []
            for t in raw_tiers:
                if not isinstance(t, dict):
                    continue
                min_q = int(t.get('min_quantity') or 1)
                max_q_raw = t.get('max_quantity')
                max_q = int(max_q_raw) if max_q_raw not in (None, '') else None
                if min_q < 1 or (max_q is not None and max_q < min_q):
                    raise ProfilePricingError(f'{size_code}: Invalid quantity tier range ({min_q}–{max_q}).')
                price_val = to_decimal_money(
                    t.get('price_per_poster') if t.get('price_per_poster') is not None else t.get('tier_price', base_price),
                    field_label=f'{size_code} tier price',
                )
                new_tiers.append(
                    GlobalPricingProfileTier(
                        pricing_size=gsize,
                        min_quantity=min_q,
                        max_quantity=max_q,
                        price_per_poster=price_val,
                        is_active=bool(t.get('is_active', True)),
                    )
                )
            if new_tiers:
                GlobalPricingProfileTier.objects.bulk_create(new_tiers)

    profile.sizes.exclude(size_code__in=kept_codes).delete()


@transaction.atomic
def create_pricing_profile(data: Dict[str, Any]) -> GlobalPricingProfile:
    name = str(data.get('name') or '').strip()
    if not name:
        raise ProfilePricingError('Profile name is required.')
    if GlobalPricingProfile.objects.filter(name__iexact=name).exists():
        raise ProfilePricingError(f'A pricing profile named "{name}" already exists.')

    allow_framed = bool(data.get('allow_framed', True))
    allow_unframed = bool(data.get('allow_unframed', True))
    if not allow_framed and not allow_unframed:
        raise ProfilePricingError('Enable at least one option: Framed or Unframed.')

    frame_mode = str(data.get('frame_pricing_mode') or GlobalPricingProfile.FRAME_PRICING_MODE_ADDITIONAL).upper()
    if frame_mode not in (GlobalPricingProfile.FRAME_PRICING_MODE_ADDITIONAL, GlobalPricingProfile.FRAME_PRICING_MODE_TOTAL):
        raise ProfilePricingError("frame_pricing_mode must be 'ADDITIONAL' or 'TOTAL'.")

    is_default = bool(data.get('is_default', False))
    if is_default:
        GlobalPricingProfile.objects.filter(is_default=True).update(is_default=False)

    profile = GlobalPricingProfile.objects.create(
        name=name,
        slug=_unique_profile_slug(name),
        description=str(data.get('description') or '').strip(),
        is_default=is_default,
        is_active=bool(data.get('is_active', True)),
        allow_framed=allow_framed,
        allow_unframed=allow_unframed,
        frame_pricing_mode=frame_mode,
    )

    raw_sizes = data.get('sizes')
    if not raw_sizes:
        raw_sizes = [
            {
                'size_code': code,
                'name': ref['name'],
                'dimensions': ref['dimensions'],
                'is_popular': ref['is_popular'],
                'base_price': str(ref['base_price']),
                'frame_price': str(ref['frame_price']),
                'allow_framed': True,
                'allow_unframed': True,
                'is_enabled': True,
                'bulk_discount_enabled': True,
                'display_order': ref['order'],
                'tiers': [{'min_quantity': 1, 'max_quantity': None, 'price_per_poster': str(ref['base_price']), 'is_active': True}],
            }
            for code, ref in DEFAULT_REFERENCE_FRAME_PRICES.items()
        ]
    _save_profile_sizes(profile, raw_sizes)
    _sync_legacy_global_tiers_from_default(profile)
    bump_pricing_version()
    return profile


@transaction.atomic
def update_pricing_profile(profile: GlobalPricingProfile, data: Dict[str, Any]) -> GlobalPricingProfile:
    if 'name' in data:
        new_name = str(data.get('name') or '').strip()
        if not new_name:
            raise ProfilePricingError('Profile name cannot be empty.')
        if GlobalPricingProfile.objects.exclude(pk=profile.pk).filter(name__iexact=new_name).exists():
            raise ProfilePricingError(f'A pricing profile named "{new_name}" already exists.')
        profile.name = new_name
        profile.slug = _unique_profile_slug(new_name, exclude_id=profile.pk)

    if 'description' in data:
        profile.description = str(data.get('description') or '').strip()
    if 'allow_framed' in data:
        profile.allow_framed = bool(data['allow_framed'])
    if 'allow_unframed' in data:
        profile.allow_unframed = bool(data['allow_unframed'])
    if not profile.allow_framed and not profile.allow_unframed:
        raise ProfilePricingError('Enable at least one option: Framed or Unframed.')

    if 'frame_pricing_mode' in data:
        frame_mode = str(data['frame_pricing_mode'] or '').upper()
        if frame_mode not in (GlobalPricingProfile.FRAME_PRICING_MODE_ADDITIONAL, GlobalPricingProfile.FRAME_PRICING_MODE_TOTAL):
            raise ProfilePricingError("frame_pricing_mode must be 'ADDITIONAL' or 'TOTAL'.")
        profile.frame_pricing_mode = frame_mode

    if 'is_active' in data:
        if not bool(data['is_active']) and profile.is_default:
            raise ProfilePricingError('Cannot deactivate the default pricing profile. Set another profile as default first.')
        profile.is_active = bool(data['is_active'])

    if data.get('is_default') is True and not profile.is_default:
        GlobalPricingProfile.objects.filter(is_default=True).exclude(pk=profile.pk).update(is_default=False)
        profile.is_default = True
        profile.is_active = True

    profile.save()
    if 'sizes' in data and data['sizes'] is not None:
        _save_profile_sizes(profile, data['sizes'])
    _sync_legacy_global_tiers_from_default(profile)
    bump_pricing_version()
    return profile


@transaction.atomic
def duplicate_pricing_profile(source: GlobalPricingProfile, new_name: Optional[str] = None) -> GlobalPricingProfile:
    base_name = (new_name or f'{source.name} (Copy)').strip()
    candidate = base_name
    counter = 2
    while GlobalPricingProfile.objects.filter(name__iexact=candidate).exists():
        candidate = f'{base_name} {counter}'
        counter += 1

    copy = GlobalPricingProfile.objects.create(
        name=candidate,
        slug=_unique_profile_slug(candidate),
        description=source.description,
        is_default=False,
        is_active=source.is_active,
        allow_framed=source.allow_framed,
        allow_unframed=source.allow_unframed,
        frame_pricing_mode=source.frame_pricing_mode,
    )
    for gsize in source.sizes.prefetch_related('tiers').all():
        new_size = GlobalPricingSize.objects.create(
            profile=copy,
            size_code=gsize.size_code,
            name=gsize.name,
            dimensions=gsize.dimensions,
            is_popular=gsize.is_popular,
            base_price=gsize.base_price,
            frame_price=gsize.frame_price,
            allow_framed=gsize.allow_framed,
            allow_unframed=gsize.allow_unframed,
            is_enabled=gsize.is_enabled,
            bulk_discount_enabled=gsize.bulk_discount_enabled,
            display_order=gsize.display_order,
        )
        tiers = [
            GlobalPricingProfileTier(
                pricing_size=new_size,
                min_quantity=t.min_quantity,
                max_quantity=t.max_quantity,
                price_per_poster=t.price_per_poster,
                is_active=t.is_active,
            )
            for t in gsize.tiers.all()
        ]
        if tiers:
            GlobalPricingProfileTier.objects.bulk_create(tiers)
    bump_pricing_version()
    return copy


# ============================================================================
# Unified Customer-Facing Purchase Options & Authoritative Price Resolver
# ============================================================================

def _resolve_abs_url(file_field, request=None):
    if not file_field:
        return ''
    try:
        url = file_field.url
    except ValueError:
        return ''
    if not url:
        return ''
    if request is not None and not str(url).startswith(('http://', 'https://')):
        try:
            return request.build_absolute_uri(url)
        except Exception:
            return url
    return url


def build_poster_purchase_options(
    poster: Poster,
    *,
    collection_slug_or_id: Optional[Any] = None,
    request: Any = None,
) -> Dict[str, Any]:
    """
    Returns complete, backend-authoritative purchasing options for a product:
    - Available sizes with dimensions, unframed price, frame price, framed total preview
    - allow_framed / allow_unframed flags & active frame_pricing_mode
    - Active custom pricing options
    - Optional collection-context pricing overrides (only when validly requested in collection context)
    - Active badges & materials
    """
    profile = get_effective_profile_for_poster(poster)
    frame_mode = get_effective_frame_mode(poster, profile)
    default_frame_name = get_default_frame_type_name()

    # Check valid collection context
    collection_obj = None
    collection_item = None
    if collection_slug_or_id not in (None, ''):
        qs = Collection.objects.filter(is_active=True)
        if str(collection_slug_or_id).isdigit():
            collection_obj = qs.filter(pk=int(collection_slug_or_id)).first()
        else:
            collection_obj = qs.filter(slug__iexact=str(collection_slug_or_id).strip()).first()
        if collection_obj:
            collection_item = CollectionItem.objects.filter(
                collection=collection_obj,
                poster=poster,
            ).first()
            if not collection_item:
                collection_obj = None

    # Profile size map
    profile_sizes: Dict[str, GlobalPricingSize] = {}
    if profile:
        for gs in profile.sizes.prefetch_related('tiers').all().order_by('display_order', 'id'):
            if gs.is_enabled:
                profile_sizes[gs.size_code] = gs
    profile_tiers_map = get_profile_tiers_by_size(profile, include_inactive=False)

    # Product size override map
    product_sizes: Dict[str, PosterSizePricing] = {
        sp.size: sp
        for sp in poster.size_pricings.prefetch_related('tiers').all()
    }

    # Combine available sizes in stable order (including any collection-only custom sizes)
    ordered_codes: List[str] = []
    col_custom_sizes = (collection_item.custom_size_prices or {}) if collection_item is not None else {}
    for code in list(profile_sizes.keys()) + list(product_sizes.keys()) + list(col_custom_sizes.keys()):
        code_upper = str(code).strip().upper()
        if code_upper and code_upper not in ordered_codes:
            ordered_codes.append(code_upper)
    if not ordered_codes:
        ordered_codes = ['A5', 'A4', 'A3']

    eff_poster_allow_framed = bool(poster.allow_framed and (profile.allow_framed if profile else True))
    eff_poster_allow_unframed = bool(poster.allow_unframed and (profile.allow_unframed if profile else True))

    resolved_sizes = []
    for code in ordered_codes:
        gs = profile_sizes.get(code)
        ps = product_sizes.get(code)
        col_sz = col_custom_sizes.get(code) if isinstance(col_custom_sizes, dict) else None
        if isinstance(col_sz, dict) and col_sz.get('is_enabled') is False:
            continue
        if col_sz is None:
            if ps is not None and not ps.is_enabled:
                continue
            if ps is None and gs is None:
                continue

        ref = DEFAULT_REFERENCE_FRAME_PRICES.get(code, {})
        name = (ps.name if ps and ps.name else '') or (gs.name if gs and gs.name else '') or ref.get('name', code)
        dimensions = (ps.dimensions if ps and ps.dimensions else '') or (gs.dimensions if gs and gs.dimensions else '') or ref.get('dimensions', '')
        is_popular = bool(gs.is_popular if gs else ref.get('is_popular', code == 'A4'))

        # Base unframed price hierarchy: Product override (SPECIAL) -> Profile size -> Poster base_price
        if poster.pricing_mode == Poster.PRICING_MODE_SPECIAL and ps is not None:
            unframed_price = to_decimal_money(ps.base_price)
            pricing_source = 'PRODUCT_OVERRIDE'
        elif gs is not None:
            unframed_price = to_decimal_money(gs.base_price)
            pricing_source = 'GLOBAL_PROFILE'
        elif ps is not None:
            unframed_price = to_decimal_money(ps.base_price)
            pricing_source = 'PRODUCT_OVERRIDE'
        else:
            unframed_price = to_decimal_money(poster.base_price)
            pricing_source = 'DEFAULT_FALLBACK'

        # Frame price hierarchy: Product size override -> Profile size -> Reference default
        if ps is not None and ps.frame_price is not None:
            frame_price = to_decimal_money(ps.frame_price)
            frame_source = 'PRODUCT_OVERRIDE'
        elif gs is not None:
            frame_price = to_decimal_money(gs.frame_price)
            frame_source = 'GLOBAL_PROFILE'
        else:
            frame_price = to_decimal_money(ref.get('frame_price', Decimal('0.00')))
            frame_source = 'DEFAULT_FALLBACK'

        # Framed / unframed enablement hierarchy
        size_allow_framed = eff_poster_allow_framed
        if ps is not None and ps.allow_framed is not None:
            size_allow_framed = size_allow_framed and ps.allow_framed
        elif gs is not None:
            size_allow_framed = size_allow_framed and gs.allow_framed

        size_allow_unframed = eff_poster_allow_unframed
        if ps is not None and ps.allow_unframed is not None:
            size_allow_unframed = size_allow_unframed and ps.allow_unframed
        elif gs is not None:
            size_allow_unframed = size_allow_unframed and gs.allow_unframed

        framed_final_price, _ = compute_framed_price(unframed_price, frame_price, frame_mode)

        # Apply collection-specific pricing override ONLY if validly inside collection context
        if collection_item is not None and collection_obj is not None:
            size_override = (collection_item.custom_size_prices or {}).get(code)
            if isinstance(size_override, dict):
                if size_override.get('dimensions'):
                    dimensions = str(size_override['dimensions']).strip()
                if size_override.get('name'):
                    name = str(size_override['name']).strip()
                if 'allow_unframed' in size_override and size_override['allow_unframed'] is not None:
                    size_allow_unframed = bool(size_override['allow_unframed'])
                if 'allow_framed' in size_override and size_override['allow_framed'] is not None:
                    size_allow_framed = bool(size_override['allow_framed'])
                if size_override.get('unframed') not in (None, ''):
                    unframed_price = to_decimal_money(size_override['unframed'])
                    pricing_source = 'COLLECTION'
                if size_override.get('frame_price') not in (None, ''):
                    frame_price = to_decimal_money(size_override['frame_price'])
                    framed_final_price, _ = compute_framed_price(unframed_price, frame_price, frame_mode)
                    frame_source = 'COLLECTION'
                if size_override.get('framed') not in (None, ''):
                    framed_final_price = to_decimal_money(size_override['framed'])
                    frame_source = 'COLLECTION'
            else:
                if collection_item.custom_unframed_price is not None:
                    unframed_price = to_decimal_money(collection_item.custom_unframed_price)
                    pricing_source = 'COLLECTION'
                elif collection_item.custom_price is not None:
                    unframed_price = to_decimal_money(collection_item.custom_price)
                    pricing_source = 'COLLECTION'
                if collection_item.custom_framed_price is not None:
                    framed_final_price = to_decimal_money(collection_item.custom_framed_price)
                    frame_source = 'COLLECTION'

            disc = collection_item.discount_percent if collection_item.discount_percent is not None else collection_obj.discount_percent
            if disc is not None and Decimal('0') < disc < Decimal('100'):
                multiplier = (Decimal('100') - disc) / Decimal('100')
                unframed_price = (unframed_price * multiplier).quantize(CENT, rounding=ROUND_HALF_UP)
                framed_final_price = (framed_final_price * multiplier).quantize(CENT, rounding=ROUND_HALF_UP)
                pricing_source = 'COLLECTION'

        resolved_tiers: List[Dict[str, Any]] = []
        size_bulk_enabled = False
        if pricing_source == 'GLOBAL_PROFILE' and poster.pricing_mode != Poster.PRICING_MODE_SPECIAL:
            size_bulk_enabled = bool(
                getattr(poster, 'bulk_discount_enabled', True)
                and getattr(poster, 'allow_bulk_purchase', True)
                and (gs.bulk_discount_enabled if gs is not None else True)
                and (ps.bulk_discount_enabled if ps is not None else True)
            )
            if size_bulk_enabled:
                resolved_tiers = list(profile_tiers_map.get(code, []))
                # Sync unframed_price with qty=1 tier if present
                t1 = next((t for t in resolved_tiers if int(t['min_quantity']) <= 1 and (t['max_quantity'] is None or int(t['max_quantity']) >= 1)), None)
                if t1:
                    unframed_price = to_decimal_money(t1['price_per_poster'])
                    framed_final_price, _ = compute_framed_price(unframed_price, frame_price, frame_mode)

        resolved_sizes.append({
            'size': code,
            'name': name,
            'dimensions': dimensions,
            'is_popular': is_popular,
            'unframed_price': f'{unframed_price:.2f}',
            'regular_unframed_price': f'{unframed_price:.2f}',
            'frame_price': f'{frame_price:.2f}',
            'framed_price': f'{framed_final_price:.2f}',
            'frame_pricing_mode': frame_mode,
            'frame_type_name': default_frame_name,
            'allow_unframed': size_allow_unframed,
            'allow_framed': size_allow_framed,
            'bulk_discount_enabled': size_bulk_enabled,
            'tiers': resolved_tiers,
            'pricing_source': pricing_source,
            'frame_source': frame_source,
        })

    custom_options = [
        {
            'id': opt.id,
            'name': opt.name,
            'size': opt.size,
            'dimensions': opt.dimensions,
            'is_framed': opt.is_framed,
            'frame_type': opt.frame_type or (default_frame_name if opt.is_framed else 'None'),
            'price': f'{opt.price:.2f}',
            'source': 'CUSTOM_OPTION',
        }
        for opt in poster.custom_pricing_options.filter(is_active=True).order_by('display_order', 'id')
    ]

    collection_custom_options = []
    if collection_item and isinstance(collection_item.custom_options, list):
        for idx, copt in enumerate(collection_item.custom_options):
            if not isinstance(copt, dict) or not copt.get('name') or copt.get('price') in (None, ''):
                continue
            collection_custom_options.append({
                'id': f'col-{collection_item.id}-{idx}',
                'name': str(copt['name']),
                'size': str(copt.get('size') or 'A4').upper(),
                'dimensions': str(copt.get('dimensions') or ''),
                'is_framed': bool(copt.get('is_framed', False)),
                'frame_type': str(copt.get('frame_type') or (default_frame_name if copt.get('is_framed') else 'None')),
                'price': f"{to_decimal_money(copt['price']):.2f}",
                'source': 'COLLECTION',
            })

    col_description = ''
    col_materials_list = []
    if collection_item is not None:
        col_description = collection_item.custom_description or ''
        col_materials_list = [
            {'id': m.id, 'name': m.name, 'description': m.description}
            for m in collection_item.custom_materials.filter(is_active=True).order_by('display_order', 'name')
        ]

    normal_img_url = _resolve_abs_url(poster.image, request=request)
    framed_img_url = _resolve_abs_url(getattr(poster, 'framed_image', None), request=request)

    return {
        'poster_id': poster.id,
        'pricing_version': get_pricing_version(),
        'pricing_mode': getattr(poster, 'pricing_mode', Poster.PRICING_MODE_STANDARD),
        'pricing_profile': {
            'id': profile.id,
            'name': profile.name,
            'frame_pricing_mode': frame_mode,
        } if profile else None,
        'collection': {
            'id': collection_obj.id,
            'name': collection_obj.name_en,
            'slug': collection_obj.slug,
        } if collection_obj else None,
        'collection_description': col_description,
        'collection_materials': col_materials_list,
        'image_url': normal_img_url,
        'framed_image_url': framed_img_url,
        'allow_framed': eff_poster_allow_framed,
        'allow_unframed': eff_poster_allow_unframed,
        'frame_pricing_mode': frame_mode,
        'default_frame_type': default_frame_name,
        'sizes': resolved_sizes,
        'custom_options': custom_options,
        'collection_options': collection_custom_options,
        'currency': 'INR',
    }


def resolve_single_line_price(
    poster: Poster,
    *,
    size: str = 'A4',
    is_framed: bool = False,
    frame_type: str = 'None',
    custom_option_id: Optional[int] = None,
    collection_id: Optional[int] = None,
    collection_option_name: Optional[str] = None,
    unframed_base_override: Optional[Decimal] = None,
) -> Dict[str, Any]:
    """
    Authoritative server-side price resolver for a single cart/order item.
    Strictly enforces hierarchy and NEVER trusts frontend-submitted prices.
    """
    norm_size = str(size or 'A4').strip().upper()
    wants_frame = bool(is_framed or (frame_type and str(frame_type).strip().lower() not in ('', 'none', 'unframed')))
    profile = get_effective_profile_for_poster(poster)
    frame_mode = get_effective_frame_mode(poster, profile)
    default_frame_name = get_default_frame_type_name()
    materials_str = ', '.join(
        poster.materials.filter(is_active=True).order_by('display_order', 'name').values_list('name', flat=True)
    )
    normal_img = ''
    framed_img = ''
    try:
        normal_img = poster.image.url if poster.image else ''
    except ValueError:
        normal_img = ''
    try:
        framed_img = poster.framed_image.url if getattr(poster, 'framed_image', None) else ''
    except ValueError:
        framed_img = ''

    # Priority 1: Valid Collection Context Pricing
    if collection_id:
        col_item = (
            CollectionItem.objects.select_related('collection')
            .prefetch_related('custom_materials')
            .filter(
                collection_id=collection_id,
                collection__is_active=True,
                poster=poster,
            )
            .first()
        )
        if col_item:
            col_mats = list(col_item.custom_materials.filter(is_active=True).order_by('display_order', 'name').values_list('name', flat=True))
            eff_materials = ', '.join(col_mats) if col_mats else materials_str
            col_desc_snap = (col_item.custom_description or '').strip()

            # 1a. Named collection custom option
            if collection_option_name and isinstance(col_item.custom_options, list):
                matched = next(
                    (
                        o for o in col_item.custom_options
                        if isinstance(o, dict)
                        and str(o.get('name', '')).strip().lower() == str(collection_option_name).strip().lower()
                        and str(o.get('size', norm_size)).strip().upper() == norm_size
                    ),
                    None,
                )
                if matched and matched.get('price') not in (None, ''):
                    price = to_decimal_money(matched['price'], allow_zero=False)
                    opt_framed = bool(matched.get('is_framed', wants_frame))
                    return {
                        'unit_price': price,
                        'frame_price': Decimal('0.00'),
                        'is_framed': opt_framed,
                        'frame_type': str(matched.get('frame_type') or (default_frame_name if opt_framed else 'None')),
                        'dimensions': str(matched.get('dimensions') or ''),
                        'custom_option_name': str(matched.get('name') or ''),
                        'pricing_source': 'COLLECTION',
                        'pricing_profile_id': profile.id if profile else None,
                        'pricing_profile_name': profile.name if profile else '',
                        'collection_id': col_item.collection_id,
                        'collection_name': col_item.collection.name_en,
                        'materials_snapshot': eff_materials[:500],
                        'selected_image_url': (framed_img or normal_img) if opt_framed else normal_img,
                        'collection_description_snapshot': col_desc_snap,
                    }

            # 1b. Collection size/frame overrides
            opts = build_poster_purchase_options(poster, collection_slug_or_id=collection_id)
            size_entry = next((s for s in opts['sizes'] if s['size'] == norm_size), None)
            if size_entry and (size_entry['pricing_source'] == 'COLLECTION' or size_entry['frame_source'] == 'COLLECTION'):
                if wants_frame and not size_entry['allow_framed']:
                    raise ProfilePricingError(f"Framed option is not available for '{poster.title}' ({norm_size}).")
                if not wants_frame and not size_entry['allow_unframed']:
                    raise ProfilePricingError(f"Unframed option is not available for '{poster.title}' ({norm_size}).")
                unit_p = to_decimal_money(size_entry['framed_price'] if wants_frame else size_entry['unframed_price'])
                f_comp = to_decimal_money(size_entry['frame_price']) if wants_frame else Decimal('0.00')
                return {
                    'unit_price': unit_p,
                    'frame_price': f_comp,
                    'is_framed': wants_frame,
                    'frame_type': default_frame_name if wants_frame else 'None',
                    'dimensions': size_entry['dimensions'],
                    'custom_option_name': '',
                    'pricing_source': 'COLLECTION',
                    'pricing_profile_id': profile.id if profile else None,
                    'pricing_profile_name': profile.name if profile else '',
                    'collection_id': col_item.collection_id,
                    'collection_name': col_item.collection.name_en,
                    'materials_snapshot': eff_materials[:500],
                    'selected_image_url': (framed_img or normal_img) if wants_frame else normal_img,
                    'collection_description_snapshot': col_desc_snap,
                }

    # Priority 2: Product-Specific Custom Pricing Option
    if custom_option_id:
        copt = ProductCustomPricingOption.objects.filter(
            pk=custom_option_id,
            poster=poster,
            is_active=True,
        ).first()
        if not copt:
            raise ProfilePricingError('Selected custom pricing option is invalid or inactive.')
        return {
            'unit_price': to_decimal_money(copt.price, allow_zero=False),
            'frame_price': Decimal('0.00'),
            'is_framed': copt.is_framed,
            'frame_type': copt.frame_type or (default_frame_name if copt.is_framed else 'None'),
            'dimensions': copt.dimensions,
            'custom_option_name': copt.name,
            'pricing_source': 'CUSTOM_OPTION',
            'pricing_profile_id': profile.id if profile else None,
            'pricing_profile_name': profile.name if profile else '',
            'collection_id': None,
            'collection_name': '',
            'materials_snapshot': materials_str[:500],
            'selected_image_url': (framed_img or normal_img) if copt.is_framed else normal_img,
            'collection_description_snapshot': '',
        }

    # Priority 3 & 4: Product-Specific Overrides -> Assigned Global Pricing Profile -> Fallback
    opts = build_poster_purchase_options(poster)
    size_entry = next((s for s in opts['sizes'] if s['size'] == norm_size), None)
    if not size_entry:
        raise ProfilePricingError(f"Size '{norm_size}' is not available for '{poster.title}'.")

    if wants_frame and not size_entry['allow_framed']:
        raise ProfilePricingError(f"Framed option is not available for '{poster.title}' ({norm_size}).")
    if not wants_frame and not size_entry['allow_unframed']:
        raise ProfilePricingError(f"Unframed option is not available for '{poster.title}' ({norm_size}).")

    base_unframed = (
        to_decimal_money(unframed_base_override)
        if unframed_base_override is not None
        else to_decimal_money(size_entry['unframed_price'])
    )

    if wants_frame:
        frame_val = to_decimal_money(size_entry['frame_price'])
        unit_p, frame_comp = compute_framed_price(base_unframed, frame_val, frame_mode)
        resolved_frame_type = default_frame_name
        source = size_entry['frame_source'] if frame_mode == GlobalPricingProfile.FRAME_PRICING_MODE_TOTAL else size_entry['pricing_source']
    else:
        unit_p = base_unframed
        frame_comp = Decimal('0.00')
        resolved_frame_type = 'None'
        source = size_entry['pricing_source']

    return {
        'poster_unit_price': base_unframed,
        'unit_price': unit_p,
        'frame_price': frame_comp,
        'frame_pricing_mode': frame_mode,
        'is_framed': wants_frame,
        'frame_type': resolved_frame_type,
        'dimensions': size_entry['dimensions'],
        'custom_option_name': '',
        'pricing_source': source,
        'pricing_profile_id': profile.id if profile else None,
        'pricing_profile_name': profile.name if profile else '',
        'collection_id': None,
        'collection_name': '',
        'materials_snapshot': materials_str[:500],
        'selected_image_url': (framed_img or normal_img) if wants_frame else normal_img,
        'collection_description_snapshot': '',
    }
