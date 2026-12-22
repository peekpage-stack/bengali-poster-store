"""
Admin Login Interactive CAPTCHA Service
---------------------------------------
Generates cryptographically random, server-verified visual symbol-selection
CAPTCHA challenges exclusively for the PeekPage Admin Panel login.

Security guarantees:
- Uses `secrets` CSPRNG for challenge IDs, tile IDs, selection order, and target symbol.
- Challenge answers are stored ONLY in server-side cache (never sent to frontend).
- Each tile renders a slightly rotated/jittered inline SVG with an opaque random ID.
- Bound to client IP digest and expires after 180 seconds (3 minutes).
- Single-use: marked consumed / deleted immediately on successful verification.
- Refreshing invalidates the previous challenge immediately.
- Limits failed verification attempts (max 5 per challenge) and exposes no answers in errors or logs.
"""

from __future__ import annotations

import hashlib
import secrets
from datetime import datetime, timezone

from django.core.cache import cache

CAPTCHA_TTL_SECONDS = 180
CAPTCHA_MAX_ATTEMPTS = 5
CAPTCHA_TILE_COUNT = 6
CAPTCHA_MATCH_COUNT = 2
CACHE_PREFIX = 'admin_captcha:v1:'

# High-contrast, unmistakable geometric symbol paths (24x24 viewBox)
_SYMBOLS: dict[str, dict[str, str]] = {
    'star': {
        'label': 'Star',
        'path': '<polygon points="12,2.5 14.9,8.7 21.7,9.5 16.7,14.2 18,21 12,17.6 6,21 7.3,14.2 2.3,9.5 9.1,8.7" />',
    },
    'heart': {
        'label': 'Heart',
        'path': '<path d="M12 20.4s-7.4-4.7-9.2-9C1.3 7.7 3.7 4 7.4 4c2 0 3.5 1.1 4.6 2.6C13.1 5.1 14.6 4 16.6 4c3.7 0 6.1 3.7 4.6 7.4-1.8 4.3-9.2 9-9.2 9z" />',
    },
    'triangle': {
        'label': 'Triangle',
        'path': '<polygon points="12,3.2 21,19.8 3,19.8" />',
    },
    'diamond': {
        'label': 'Diamond',
        'path': '<polygon points="12,2.8 20.6,12 12,21.2 3.4,12" />',
    },
    'circle': {
        'label': 'Circle',
        'path': '<circle cx="12" cy="12" r="7.8" />',
    },
    'square': {
        'label': 'Square',
        'path': '<rect x="4.5" y="4.5" width="15" height="15" rx="2" />',
    },
    'moon': {
        'label': 'Crescent Moon',
        'path': '<path d="M19.5 14.8A8.2 8.2 0 0 1 9.2 4.5a8.5 8.5 0 1 0 10.3 10.3z" />',
    },
    'plus': {
        'label': 'Plus Sign',
        'path': '<path d="M9.4 3.5h5.2v5.9h5.9v5.2h-5.9v5.9H9.4v-5.9H3.5V9.4h5.9z" />',
    },
}

_SECURE_RNG = secrets.SystemRandom()


def _ip_digest(client_ip: str) -> str:
    return hashlib.sha256((client_ip or 'unknown').strip().encode('utf-8')).hexdigest()


def _cache_key(challenge_id: str) -> str:
    return f'{CACHE_PREFIX}{challenge_id}'


def _render_symbol_svg(symbol_key: str) -> str:
    """Renders a slightly jittered, high-contrast inline SVG without revealing symbol names."""
    shape = _SYMBOLS[symbol_key]['path']
    angle = _SECURE_RNG.randint(-18, 18)
    dx = _SECURE_RNG.randint(-1, 1)
    dy = _SECURE_RNG.randint(-1, 1)
    scale = _SECURE_RNG.choice(['0.94', '0.98', '1.02', '1.06'])
    stroke = _SECURE_RNG.choice(['#2D2926', '#3A322D', '#9B4D38'])
    fill = _SECURE_RNG.choice(['none', 'rgba(155,77,56,0.12)', 'rgba(45,41,38,0.08)'])
    # Subtle distractor dots for light bot resistance without hurting human legibility
    dots = ''.join(
        f'<circle cx="{_SECURE_RNG.randint(2, 22)}" cy="{_SECURE_RNG.randint(2, 22)}" r="0.6" fill="rgba(45,41,38,0.18)" />'
        for _ in range(3)
    )
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" '
        'width="40" height="40" aria-hidden="true" focusable="false">'
        f'{dots}'
        f'<g transform="translate({12 + dx} {12 + dy}) rotate({angle}) scale({scale}) translate(-12 -12)" '
        f'fill="{fill}" stroke="{stroke}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round">'
        f'{shape}'
        '</g></svg>'
    )


def invalidate_challenge(challenge_id: str | None) -> None:
    if challenge_id and isinstance(challenge_id, str):
        cache.delete(_cache_key(challenge_id.strip()))


def generate_admin_captcha(client_ip: str, previous_challenge_id: str | None = None) -> dict:
    """
    Invalidates any previous challenge ID and creates a brand-new server-stored
    symbol-selection challenge. Never returns the answer set to the client.
    """
    invalidate_challenge(previous_challenge_id)

    all_keys = list(_SYMBOLS.keys())
    target_key = _SECURE_RNG.choice(all_keys)
    distractor_pool = [k for k in all_keys if k != target_key]
    distractors = _SECURE_RNG.sample(distractor_pool, CAPTCHA_TILE_COUNT - CAPTCHA_MATCH_COUNT)

    chosen_symbols = [target_key] * CAPTCHA_MATCH_COUNT + distractors
    _SECURE_RNG.shuffle(chosen_symbols)

    options = []
    answer_ids = []
    for sym_key in chosen_symbols:
        tile_id = secrets.token_hex(6)
        options.append({
            'id': tile_id,
            'svg': _render_symbol_svg(sym_key),
        })
        if sym_key == target_key:
            answer_ids.append(tile_id)

    challenge_id = secrets.token_urlsafe(24)
    now_ts = int(datetime.now(timezone.utc).timestamp())
    cache.set(
        _cache_key(challenge_id),
        {
            'answer_ids': sorted(answer_ids),
            'ip_digest': _ip_digest(client_ip),
            'attempts': 0,
            'used': False,
            'expires_at': now_ts + CAPTCHA_TTL_SECONDS,
        },
        timeout=CAPTCHA_TTL_SECONDS,
    )

    target_label = _SYMBOLS[target_key]['label']
    return {
        'challenge_id': challenge_id,
        'prompt': f'Select all {CAPTCHA_MATCH_COUNT} {target_label} symbols',
        'target_count': CAPTCHA_MATCH_COUNT,
        'options': options,
        'expires_in_seconds': CAPTCHA_TTL_SECONDS,
        'max_attempts': CAPTCHA_MAX_ATTEMPTS,
    }


def verify_admin_captcha(
    challenge_id: str | None,
    selected_ids: list | None,
    client_ip: str,
) -> tuple[bool, str, str]:
    """
    Verifies a submitted interactive CAPTCHA answer on the backend.
    Returns (ok, error_code, error_message).
    """
    if not challenge_id or not isinstance(challenge_id, str):
        return False, 'captcha_required', 'Please complete the security CAPTCHA before signing in.'

    if not isinstance(selected_ids, list) or not selected_ids:
        return False, 'captcha_required', 'Please select the matching symbols to complete the CAPTCHA.'

    cleaned_id = challenge_id.strip()
    key = _cache_key(cleaned_id)
    record = cache.get(key)
    if not record or not isinstance(record, dict):
        return False, 'captcha_expired', 'CAPTCHA challenge has expired or is invalid. Please refresh and try again.'

    now_ts = int(datetime.now(timezone.utc).timestamp())
    if record.get('used'):
        return False, 'captcha_reused', 'This CAPTCHA challenge has already been used. Please refresh for a new one.'

    if now_ts >= int(record.get('expires_at', 0)):
        cache.delete(key)
        return False, 'captcha_expired', 'CAPTCHA challenge has expired. Please refresh and try again.'

    # Bind to the originating client IP digest to prevent cross-client token forwarding
    if not secrets.compare_digest(str(record.get('ip_digest', '')), _ip_digest(client_ip)):
        cache.delete(key)
        return False, 'captcha_invalid', 'CAPTCHA challenge does not match this session. Please refresh and try again.'

    attempts = int(record.get('attempts', 0))
    if attempts >= CAPTCHA_MAX_ATTEMPTS:
        cache.delete(key)
        return False, 'captcha_locked', 'Too many incorrect CAPTCHA attempts. Please refresh for a new challenge.'

    # Normalize unique string selections
    normalized_selection = sorted({str(item).strip() for item in selected_ids if isinstance(item, str) and item.strip()})
    expected = sorted(record.get('answer_ids', []))

    if not expected or normalized_selection != expected:
        attempts += 1
        remaining_ttl = max(1, int(record['expires_at']) - now_ts)
        if attempts >= CAPTCHA_MAX_ATTEMPTS:
            cache.delete(key)
            return False, 'captcha_locked', 'Too many incorrect CAPTCHA attempts. Please refresh for a new challenge.'
        record['attempts'] = attempts
        cache.set(key, record, timeout=remaining_ttl)
        left = CAPTCHA_MAX_ATTEMPTS - attempts
        return False, 'captcha_incorrect', f'Incorrect CAPTCHA selection. {left} attempt(s) remaining.'

    # Mark used & delete immediately so the challenge cannot be replayed
    cache.delete(key)
    return True, '', ''
