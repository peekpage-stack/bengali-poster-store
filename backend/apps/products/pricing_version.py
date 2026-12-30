"""
Centralised Pricing Version & Cache Invalidation Helper
-------------------------------------------------------
Tracks a monotonically changing pricing version token so customer frontends,
carts, and multi-worker API deployments immediately know when admin pricing,
profiles, tiers, frames, or product overrides have changed.
"""

from django.core.cache import cache
from django.db.models import Max

CACHE_KEY_VERSION = 'peekpage:pricing_version'
CACHE_KEY_GLOBAL_TABLE = 'global_poster_pricing_table'
CACHE_KEY_CATALOG_VERSION = 'peekpage:catalog_version'


def _compute_db_signature() -> str:
    """Computes a lightweight DB timestamp signature across all pricing tables."""
    from .models import (
        GlobalPosterPricingTier,
        GlobalPricingProfile,
        GlobalPricingProfileTier,
        GlobalPricingSize,
        Poster,
        PosterSizePricing,
        ProductCustomPricingOption,
    )

    timestamps = []
    for model in (
        GlobalPricingProfile,
        GlobalPricingSize,
        GlobalPricingProfileTier,
        GlobalPosterPricingTier,
        PosterSizePricing,
        ProductCustomPricingOption,
        Poster,
    ):
        try:
            latest = model.objects.aggregate(mx=Max('updated_at'))['mx']
            if latest is not None:
                timestamps.append(latest.isoformat())
        except Exception:
            continue
    return '|'.join(timestamps) or 'v0'


def get_pricing_version() -> str:
    """Returns current pricing version token combining cache counter and DB timestamp."""
    try:
        cached = cache.get(CACHE_KEY_VERSION)
        if cached:
            return str(cached)
    except Exception:
        pass

    import hashlib
    sig = _compute_db_signature()
    token = f"pv-{hashlib.sha256(sig.encode('utf-8')).hexdigest()[:12]}"
    try:
        cache.set(CACHE_KEY_VERSION, token, timeout=300)
    except Exception:
        pass
    return token


def bump_pricing_version() -> str:
    """Invalidates cached pricing tables and generates a fresh pricing version token."""
    import hashlib
    import time
    from django.utils import timezone

    try:
        cache.delete(CACHE_KEY_GLOBAL_TABLE)
        cache.delete(CACHE_KEY_VERSION)
        cache.delete(CACHE_KEY_CATALOG_VERSION)
    except Exception:
        pass

    raw = f"{timezone.now().isoformat()}|{time.time_ns()}"
    token = f"pv-{hashlib.sha256(raw.encode('utf-8')).hexdigest()[:12]}"
    try:
        cache.set(CACHE_KEY_VERSION, token, timeout=300)
    except Exception:
        pass
    return token
