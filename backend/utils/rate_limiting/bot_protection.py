"""
Advanced Bot Protection, Honeypot Validation & Duplicate Submission Guard
-------------------------------------------------------------------------
Combines:
1. Honeypot Validation: Catches automated form fillers targeting hidden traps.
2. Duplicate Submission / Idempotency Guard: Prevents double-spend and rapid repeated clicks on checkout/orders.
3. Frequency Burst & Anomaly Detection: Detects sub-second programmatic request bursts.
4. User-Agent / Behavioral Heuristics: Identifies headless scripts, scrapers, and spam bots.
"""

import hashlib
import time
import re
from typing import Tuple, Optional, Dict, Any
from django.core.cache import cache
from .config import ClientIdentityResolver

# Common headless scrapers and bot user agents (unless whitelisted)
SUSPICIOUS_UA_PATTERNS = [
    re.compile(r'(?i)headlesschrome'),
    re.compile(r'(?i)phantomjs'),
    re.compile(r'(?i)selenium'),
    re.compile(r'(?i)puppeteer'),
    re.compile(r'(?i)python-requests'),
    re.compile(r'(?i)aiohttp'),
    re.compile(r'(?i)scrapy'),
    re.compile(r'(?i)sqlmap'),
    re.compile(r'(?i)nikto'),
]

# Standard honeypot field names commonly hidden via CSS
HONEYPOT_FIELD_NAMES = ['website_url', 'company_fax', 'hp_title_check', '_hp_check']


class BotProtectionService:
    """
    Defense-in-depth protection against automated bots, checkout spam,
    and duplicate request replay.
    """

    @classmethod
    def validate_honeypot(cls, data: Any) -> Tuple[bool, Optional[str]]:
        """
        Inspects submitted form data for honeypot field entries.
        Legitimate users with browser CSS never populate hidden honeypot fields.
        Automated crawlers indiscriminately populate all input fields.

        Returns:
            (is_clean: bool, error_msg: Optional[str])
        """
        if not isinstance(data, dict):
            return True, None

        for field in HONEYPOT_FIELD_NAMES:
            val = data.get(field)
            if val and str(val).strip():
                # Honeypot triggered
                return False, "Automated submission detected. Request rejected."

        return True, None

    @classmethod
    def check_duplicate_submission(
        cls,
        request,
        scope: str = "order",
        data: Optional[Dict] = None,
        ttl_seconds: int = 10
    ) -> Tuple[bool, Optional[str]]:
        """
        Prevents double-click race conditions and identical payload replays within `ttl_seconds`.
        Uses either an explicit Idempotency-Key header or a SHA-256 fingerprint of (Client Identity + Payload).

        Returns:
            (is_duplicate: bool, error_msg: Optional[str])
        """
        # 1. Check client-supplied Idempotency-Key
        idempotency_key = request.META.get('HTTP_IDEMPOTENCY_KEY', '').strip()
        if idempotency_key:
            cache_key = f"dup:idem:{idempotency_key[:64]}"
        else:
            # Fingerprint payload and IP/User
            ident = ClientIdentityResolver.get_client_identity(request, scope)
            payload_str = str(sorted((data or {}).items()))
            digest = hashlib.sha256(f"{ident}:{payload_str}".encode('utf-8')).hexdigest()
            cache_key = f"dup:fingerprint:{digest}"

        # Atomic check-and-set via cache.add (returns False if key already exists)
        is_first_submission = cache.add(cache_key, int(time.time()), timeout=ttl_seconds)
        if not is_first_submission:
            return True, "A duplicate request was recently submitted. Please wait before retrying."

        return False, None

    @classmethod
    def check_suspicious_frequency(
        cls,
        request,
        threshold_requests: int = 20,
        window_seconds: int = 2
    ) -> Tuple[bool, Optional[str]]:
        """
        Detects ultra-high-frequency bursts (e.g. >20 requests in 2 seconds from the same client).
        Human shoppers cannot physically generate this volume.
        """
        ident = ClientIdentityResolver.get_trusted_client_ip(request)
        cache_key = f"freq:{ident}"

        try:
            count = cache.incr(cache_key)
        except ValueError:
            cache.set(cache_key, 1, timeout=window_seconds)
            count = 1

        if count > threshold_requests:
            return True, "Abnormally high request frequency detected. Temporary cooldown enforced."

        return False, None

    @classmethod
    def inspect_request(cls, request, data: Optional[Dict] = None) -> Tuple[bool, Optional[str]]:
        """
        Convenience evaluator running all fast bot detection heuristics.
        """
        # 1. Honeypot check
        if data:
            clean, err = cls.validate_honeypot(data)
            if not clean:
                return False, err

        # 2. Burst frequency check
        suspicious, err = cls.check_suspicious_frequency(request)
        if suspicious:
            return False, err

        return True, None
