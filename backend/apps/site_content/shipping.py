"""
Centralized Dynamic Delivery Charge Service
-------------------------------------------
Single authoritative source for:
- Reading and caching active StoreSettings shipping rules
- Calculating order shipping charges server-side using Decimal arithmetic
- Building and safely substituting admin-managed page placeholders:
    {{DELIVERY_CHARGE}}
    {{FREE_SHIPPING_THRESHOLD}}
    {{SHIPPING_INFORMATION}}
"""

from decimal import Decimal, ROUND_HALF_UP
from html import escape as html_escape
import logging
import re

from django.core.cache import cache

logger = logging.getLogger(__name__)

SHIPPING_CONFIG_CACHE_KEY = 'peekpage:shipping_config:v1'
SHIPPING_VERSION_CACHE_KEY = 'peekpage:shipping_config_version:v1'
SHIPPING_CACHE_TTL_SECONDS = 300

CENT = Decimal('0.01')
DEFAULT_FALLBACK_CHARGE = Decimal('69.00')
DEFAULT_FALLBACK_THRESHOLD = Decimal('0.00')

PLACEHOLDER_PATTERN = re.compile(
    r'\{\{\s*(DELIVERY_CHARGE|FREE_SHIPPING_THRESHOLD|SHIPPING_INFORMATION)\s*\}\}'
)


def _money(value):
    return Decimal(str(value or 0)).quantize(CENT, rounding=ROUND_HALF_UP)


def format_inr_plain(amount, *, currency_symbol='₹'):
    """Format Decimal INR amount cleanly (₹69, ₹79.50, or FREE when 0)."""
    dec = _money(amount)
    if dec <= Decimal('0.00'):
        return 'FREE'
    if dec == dec.to_integral_value():
        return f'{currency_symbol}{int(dec)}'
    return f'{currency_symbol}{dec:.2f}'


def get_shipping_version():
    version = cache.get(SHIPPING_VERSION_CACHE_KEY)
    if version is None:
        try:
            from .models import StoreSettings
            obj = StoreSettings.get_solo()
            ts = int(obj.updated_at.timestamp()) if obj.updated_at else 1
            version = f'{ts}'
        except Exception:
            version = '1'
        cache.set(SHIPPING_VERSION_CACHE_KEY, version, timeout=SHIPPING_CACHE_TTL_SECONDS)
    return str(version)


def invalidate_shipping_cache(updated_at=None):
    """Invalidate cached shipping config and bump its version string."""
    cache.delete(SHIPPING_CONFIG_CACHE_KEY)
    if updated_at is not None:
        new_version = f'{updated_at.timestamp():.6f}'
    else:
        from django.utils import timezone
        new_version = f'{timezone.now().timestamp():.6f}'
    cache.set(SHIPPING_VERSION_CACHE_KEY, new_version, timeout=SHIPPING_CACHE_TTL_SECONDS)
    return new_version


def get_shipping_config(*, store_cfg=None, force_refresh=False):
    """
    Returns normalized active shipping configuration dictionary from PostgreSQL.
    """
    if store_cfg is not None:
        return _config_from_model(store_cfg)

    if not force_refresh:
        cached = cache.get(SHIPPING_CONFIG_CACHE_KEY)
        if isinstance(cached, dict):
            return cached

    try:
        from .models import StoreSettings
        obj = StoreSettings.get_solo()
        cfg = _config_from_model(obj)
        cache.set(SHIPPING_CONFIG_CACHE_KEY, cfg, timeout=SHIPPING_CACHE_TTL_SECONDS)
        return cfg
    except Exception:
        logger.warning('Could not load StoreSettings for shipping config; using safe defaults.')
        return {
            'default_shipping_charge': DEFAULT_FALLBACK_CHARGE,
            'free_shipping_threshold': DEFAULT_FALLBACK_THRESHOLD,
            'free_shipping_enabled': False,
            'shipping_is_active': True,
            'estimated_delivery_days': '3–5 business days',
            'currency_symbol': '₹',
            'updated_at': None,
            'updated_by': '',
            'shipping_version': '1',
        }


def _config_from_model(obj):
    charge = max(Decimal('0.00'), _money(getattr(obj, 'default_shipping_charge', DEFAULT_FALLBACK_CHARGE)))
    threshold = max(Decimal('0.00'), _money(getattr(obj, 'free_shipping_threshold', DEFAULT_FALLBACK_THRESHOLD)))
    free_enabled = bool(getattr(obj, 'free_shipping_enabled', True))
    is_active = bool(getattr(obj, 'shipping_is_active', True))
    symbol = getattr(obj, 'currency_symbol', '₹') or '₹'
    updated_at = getattr(obj, 'updated_at', None)
    return {
        'default_shipping_charge': charge,
        'free_shipping_threshold': threshold,
        'free_shipping_enabled': free_enabled,
        'shipping_is_active': is_active,
        'estimated_delivery_days': getattr(obj, 'estimated_delivery_days', '3–5 business days') or '3–5 business days',
        'currency_symbol': symbol,
        'updated_at': updated_at.isoformat() if updated_at else None,
        'updated_by': getattr(obj, 'updated_by', '') or '',
        'shipping_version': f'{updated_at.timestamp():.6f}' if updated_at else '1',
    }


def build_shipping_information(cfg=None):
    """Build a human-readable dynamic shipping description from active config."""
    active = cfg or get_shipping_config()
    symbol = active.get('currency_symbol', '₹')
    if not active.get('shipping_is_active', True):
        return 'Shipping is currently FREE across India.'

    charge = _money(active.get('default_shipping_charge', DEFAULT_FALLBACK_CHARGE))
    threshold = _money(active.get('free_shipping_threshold', Decimal('0.00')))
    free_enabled = bool(active.get('free_shipping_enabled', True))

    if charge <= Decimal('0.00'):
        return 'Free shipping across India on all orders.'
    charge_text = format_inr_plain(charge, currency_symbol=symbol)
    if free_enabled and threshold > Decimal('0.00'):
        thresh_text = format_inr_plain(threshold, currency_symbol=symbol)
        return f'Flat {charge_text} shipping across India (Free on orders of {thresh_text} or more).'
    return f'Flat {charge_text} shipping across India per order.'


def build_shipping_placeholders(cfg=None):
    """Return mapping of supported admin-managed shipping placeholders."""
    active = cfg or get_shipping_config()
    symbol = active.get('currency_symbol', '₹')
    is_active = bool(active.get('shipping_is_active', True))
    charge = Decimal('0.00') if not is_active else _money(active.get('default_shipping_charge', DEFAULT_FALLBACK_CHARGE))
    threshold = _money(active.get('free_shipping_threshold', Decimal('0.00')))
    free_enabled = bool(active.get('free_shipping_enabled', True))

    if is_active and free_enabled and threshold > Decimal('0.00'):
        thresh_label = format_inr_plain(threshold, currency_symbol=symbol)
    elif not is_active or charge <= Decimal('0.00'):
        thresh_label = 'All orders'
    else:
        thresh_label = 'Disabled'

    return {
        'DELIVERY_CHARGE': format_inr_plain(charge, currency_symbol=symbol),
        'FREE_SHIPPING_THRESHOLD': thresh_label,
        'SHIPPING_INFORMATION': build_shipping_information(active),
    }


def replace_shipping_placeholders(text, *, cfg=None, escape_html=False):
    """
    Safely substitute {{DELIVERY_CHARGE}}, {{FREE_SHIPPING_THRESHOLD}}, and
    {{SHIPPING_INFORMATION}} inside admin-managed text or HTML content.
    Never executes arbitrary HTML or JavaScript.
    """
    if not text or not isinstance(text, str) or '{{' not in text:
        return text
    values = build_shipping_placeholders(cfg)

    def _sub(match):
        key = match.group(1)
        val = values.get(key, match.group(0))
        return html_escape(val) if escape_html else val

    return PLACEHOLDER_PATTERN.sub(_sub, text)


def calculate_shipping(subtotal, *, is_free_shipping_coupon=False, store_cfg=None):
    """
    Authoritative server-side delivery charge calculation.
    Always uses active PostgreSQL StoreSettings via get_shipping_config().
    """
    sub = max(Decimal('0.00'), _money(subtotal))
    cfg = get_shipping_config(store_cfg=store_cfg, force_refresh=(store_cfg is None))
    std_charge = _money(cfg['default_shipping_charge'])
    free_threshold = _money(cfg['free_shipping_threshold'])
    free_enabled = bool(cfg.get('free_shipping_enabled', True))
    is_active = bool(cfg.get('shipping_is_active', True))

    if not is_active:
        amount = Decimal('0.00')
        rule = 'SHIPPING_DISABLED'
    elif is_free_shipping_coupon:
        amount = Decimal('0.00')
        rule = 'FREE_SHIPPING_COUPON'
    elif std_charge <= Decimal('0.00'):
        amount = Decimal('0.00')
        rule = 'FREE_STANDARD_SHIPPING'
    elif free_enabled and free_threshold > Decimal('0.00') and sub >= free_threshold:
        amount = Decimal('0.00')
        rule = 'FREE_SHIPPING_THRESHOLD'
    else:
        amount = std_charge
        rule = 'FLAT_RATE'

    return {
        'shipping_charge': amount,
        'rule': rule,
        'standard_charge': std_charge,
        'free_shipping_threshold': free_threshold,
        'free_shipping_enabled': free_enabled,
        'shipping_is_active': is_active,
        'shipping_information': build_shipping_information(cfg),
    }
