"""
Admin Login Calculation CAPTCHA Service
---------------------------------------
Generates cryptographically random, server-verified arithmetic (math)
CAPTCHA challenges exclusively for the PeekPage Admin Panel login.

Security guarantees:
- Uses `secrets` CSPRNG for challenge IDs, operands, operator, and jitter.
- Renders the equation strictly as an inline SVG image; the plain-text
  equation and numeric answer are NEVER sent to the client.
- Challenge answers are stored ONLY in server-side cache.
- Bound to client IP digest and expires after 180 seconds (3 minutes).
- Single-use: deleted immediately on successful verification.
- Refreshing invalidates the previous challenge immediately.
- Limits failed verification attempts (max 5 per challenge) and compares
  answers in constant time without exposing answers in errors or logs.
"""

from __future__ import annotations

import hashlib
import secrets
from datetime import datetime, timezone

from django.core.cache import cache

CAPTCHA_TTL_SECONDS = 180
CAPTCHA_MAX_ATTEMPTS = 5
CACHE_PREFIX = 'admin_captcha:v2:'

_SECURE_RNG = secrets.SystemRandom()


def _ip_digest(client_ip: str) -> str:
    return hashlib.sha256((client_ip or 'unknown').strip().encode('utf-8')).hexdigest()


def _cache_key(challenge_id: str) -> str:
    return f'{CACHE_PREFIX}{challenge_id}'


def _generate_equation() -> tuple[str, int]:
    """Generates a simple mental-math equation with a non-negative integer answer."""
    op = _SECURE_RNG.choice(['+', '-', '*'])
    if op == '+':
        a = _SECURE_RNG.randint(5, 29)
        b = _SECURE_RNG.randint(2, 19)
        return f'{a} + {b} = ?', a + b
    if op == '-':
        a = _SECURE_RNG.randint(12, 39)
        b = _SECURE_RNG.randint(2, a - 1)
        return f'{a} \u2212 {b} = ?', a - b
    # Multiplication with easy single-digit operands
    a = _SECURE_RNG.randint(2, 9)
    b = _SECURE_RNG.randint(2, 9)
    return f'{a} \u00d7 {b} = ?', a * b


def _render_equation_svg(equation_text: str) -> str:
    """
    Renders the calculation equation into a crisp, high-contrast inline SVG
    with subtle visual noise/jitter matching the PeekPage Admin Panel palette.
    """
    width = 240
    height = 64

    noise_lines = []
    for _ in range(4):
        x1 = _SECURE_RNG.randint(0, width)
        y1 = _SECURE_RNG.randint(0, height)
        x2 = _SECURE_RNG.randint(0, width)
        y2 = _SECURE_RNG.randint(0, height)
        color = _SECURE_RNG.choice(['rgba(155,77,56,0.18)', 'rgba(45,41,38,0.13)'])
        noise_lines.append(
            f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{color}" stroke-width="1.2" />'
        )

    noise_dots = [
        f'<circle cx="{_SECURE_RNG.randint(6, width - 6)}" cy="{_SECURE_RNG.randint(6, height - 6)}" '
        f'r="{_SECURE_RNG.choice(["1", "1.3", "1.6"])}" fill="rgba(45,41,38,0.16)" />'
        for _ in range(14)
    ]

    # Render each non-space token slightly jittered for light bot resistance while remaining super legible
    tokens = equation_text.split(' ')
    chars = []
    total_width = len(tokens) * 34
    start_x = max(18, (width - total_width) // 2 + 12)
    palette = ['#2D2926', '#3A322D', '#9B4D38', '#4A3A31']

    for idx, token in enumerate(tokens):
        x = start_x + idx * 38 + _SECURE_RNG.randint(-2, 2)
        y = 40 + _SECURE_RNG.randint(-4, 4)
        angle = _SECURE_RNG.randint(-10, 10)
        color = palette[idx % len(palette)]
        chars.append(
            f'<text x="{x}" y="{y}" '
            f'transform="rotate({angle} {x} {y})" '
            f'font-family="Georgia, Cambria, serif" font-size="26" font-weight="700" '
            f'text-anchor="middle" fill="{color}">{token}</text>'
        )

    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
        f'width="100%" height="{height}" role="img" aria-label="Math calculation security challenge">'
        f'<rect width="{width}" height="{height}" rx="8" fill="#FAF6F1" />'
        + ''.join(noise_lines)
        + ''.join(noise_dots)
        + ''.join(chars)
        + '</svg>'
    )


def invalidate_challenge(challenge_id: str | None) -> None:
    if challenge_id and isinstance(challenge_id, str):
        cache.delete(_cache_key(challenge_id.strip()))


def generate_admin_captcha(client_ip: str, previous_challenge_id: str | None = None) -> dict:
    """
    Invalidates any previous challenge ID and creates a brand-new server-stored
    calculation CAPTCHA challenge. Never returns the answer or plain equation.
    """
    invalidate_challenge(previous_challenge_id)

    equation_text, answer = _generate_equation()
    challenge_id = secrets.token_urlsafe(24)
    now_ts = int(datetime.now(timezone.utc).timestamp())

    cache.set(
        _cache_key(challenge_id),
        {
            'answer': str(answer),
            'ip_digest': _ip_digest(client_ip),
            'attempts': 0,
            'used': False,
            'expires_at': now_ts + CAPTCHA_TTL_SECONDS,
        },
        timeout=CAPTCHA_TTL_SECONDS,
    )

    return {
        'challenge_id': challenge_id,
        'type': 'calculation',
        'prompt': 'Solve the calculation below to verify you are human',
        'svg': _render_equation_svg(equation_text),
        'expires_in_seconds': CAPTCHA_TTL_SECONDS,
        'max_attempts': CAPTCHA_MAX_ATTEMPTS,
    }


def verify_admin_captcha(
    challenge_id: str | None,
    submitted_answer,
    client_ip: str,
) -> tuple[bool, str, str]:
    """
    Verifies a submitted calculation CAPTCHA answer on the backend.
    Returns (ok, error_code, error_message).
    """
    if not challenge_id or not isinstance(challenge_id, str):
        return False, 'captcha_required', 'Please complete the calculation CAPTCHA before signing in.'

    raw_answer = '' if submitted_answer is None else str(submitted_answer).strip()
    if not raw_answer:
        return False, 'captcha_required', 'Please enter the answer to the calculation CAPTCHA.'

    # Validate integer syntax safely
    try:
        normalized_answer = str(int(raw_answer))
    except (ValueError, TypeError):
        return False, 'captcha_invalid_format', 'Please enter a valid whole number for the CAPTCHA answer.'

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

    # Bind to originating client IP digest
    if not secrets.compare_digest(str(record.get('ip_digest', '')), _ip_digest(client_ip)):
        cache.delete(key)
        return False, 'captcha_invalid', 'CAPTCHA challenge does not match this session. Please refresh and try again.'

    attempts = int(record.get('attempts', 0))
    if attempts >= CAPTCHA_MAX_ATTEMPTS:
        cache.delete(key)
        return False, 'captcha_locked', 'Too many incorrect CAPTCHA attempts. Please refresh for a new challenge.'

    expected = str(record.get('answer', '')).strip()
    if not expected or not secrets.compare_digest(normalized_answer, expected):
        attempts += 1
        remaining_ttl = max(1, int(record['expires_at']) - now_ts)
        if attempts >= CAPTCHA_MAX_ATTEMPTS:
            cache.delete(key)
            return False, 'captcha_locked', 'Too many incorrect CAPTCHA attempts. Please refresh for a new challenge.'
        record['attempts'] = attempts
        cache.set(key, record, timeout=remaining_ttl)
        left = CAPTCHA_MAX_ATTEMPTS - attempts
        return False, 'captcha_incorrect', f'Incorrect calculation answer. {left} attempt(s) remaining.'

    # Delete immediately so the challenge cannot be replayed
    cache.delete(key)
    return True, '', ''
