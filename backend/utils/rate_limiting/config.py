"""
Endpoint Rate Limit Configurations and Client Identity Resolvers
-----------------------------------------------------------------
Defines Token Bucket capacities, refill rates, and costs tailored for each endpoint tier.
Also provides secure client IP extraction that protects against header spoofing.
"""

import ipaddress
from typing import Optional, Tuple
from django.conf import settings
from .token_bucket import TokenBucket

# -----------------------------------------------------------------------
# Endpoint Rate Limit Configurations
# Format: TokenBucket(capacity, refill_rate_per_sec, cost, ttl_seconds)
# -----------------------------------------------------------------------
# Examples:
# - Login: 5 attempts burst, 1 token per 3 minutes (0.0055/s). Cost=1.
# - Registration: 3 burst, 1 token per 10 minutes (0.00167/s). Cost=1.
# - Password Reset: 3 burst, 1 token per 10 minutes (0.00167/s). Cost=1.
# - OTP / Verification: 5 burst, 1 token per 2 minutes (0.00833/s). Cost=1.
# - Checkout / Order creation: 5 burst, 1 token per 30 seconds (0.0333/s). Cost=1.
# - Cart operations: 30 burst, 2 tokens per second. Cost=1.
# - Product Search: 40 burst, 4 tokens per second. Cost=1.
# - Product Details: 120 burst, 10 tokens per second. Cost=1.
# - Customer Profile Updates: 10 burst, 1 token per 10 seconds (0.1/s). Cost=1.
# - Contact / Feedback Form: 5 burst, 1 token per 60 seconds (0.0167/s). Cost=1.
# - Anonymous / General API: 60 burst, 2 tokens per second. Cost=1.
# -----------------------------------------------------------------------

_IS_DEV = getattr(settings, 'APP_ENV', 'development') == 'development'

ENDPOINT_BUCKETS = {
    'auth_login': TokenBucket(capacity=5, refill_rate=5.0 / (15 * 60), cost=1.0, ttl_seconds=1800),
    'auth_register': TokenBucket(
        capacity=30 if _IS_DEV else 10,
        refill_rate=(60.0 if _IS_DEV else 20.0) / 3600.0,
        cost=1.0,
        ttl_seconds=3600,
    ),
    'auth_password_reset': TokenBucket(capacity=3, refill_rate=3.0 / (30 * 60), cost=1.0, ttl_seconds=3600),
    'auth_otp': TokenBucket(capacity=5, refill_rate=5.0 / (10 * 60), cost=1.0, ttl_seconds=1800),
    'order_create': TokenBucket(capacity=5, refill_rate=1.0 / 30.0, cost=1.0, ttl_seconds=600),
    'cart_mutation': TokenBucket(capacity=30, refill_rate=2.0, cost=1.0, ttl_seconds=300),
    'product_search': TokenBucket(capacity=40, refill_rate=4.0, cost=1.0, ttl_seconds=300),
    'product_detail': TokenBucket(capacity=120, refill_rate=10.0, cost=1.0, ttl_seconds=300),
    'profile_update': TokenBucket(capacity=10, refill_rate=0.1, cost=1.0, ttl_seconds=600),
    'contact_form': TokenBucket(capacity=5, refill_rate=1.0 / 60.0, cost=1.0, ttl_seconds=1800),
    'general_api': TokenBucket(capacity=60, refill_rate=2.0, cost=1.0, ttl_seconds=300),
}


class ClientIdentityResolver:
    """
    Safely resolves client IP and identifier without blindly trusting spoofable proxy headers.
    """

    @classmethod
    def get_trusted_client_ip(cls, request) -> str:
        """
        Extracts real client IP address.
        Only trusts X-Forwarded-For if explicitly configured via NUM_PROXIES or trusted reverse proxy settings.
        Prevents attackers from injecting fake IP addresses via X-Forwarded-For: 1.1.1.1.
        """
        if not request:
            return "127.0.0.1"

        remote_addr = request.META.get('REMOTE_ADDR', '127.0.0.1').strip()
        num_proxies = getattr(settings, 'REST_FRAMEWORK', {}).get('NUM_PROXIES', 0)
        trust_proxy = getattr(settings, 'DJANGO_TRUST_PROXY_CLIENT_IP', False) or (num_proxies > 0)

        if not trust_proxy:
            # When no proxy is trusted, REMOTE_ADDR is the only tamper-proof IP address
            return remote_addr

        x_forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
        if not x_forwarded_for:
            return remote_addr

        # Split and clean all IP addresses in the forwarded chain
        ip_list = [ip.strip() for ip in x_forwarded_for.split(',') if ip.strip()]
        if not ip_list:
            return remote_addr

        # If NUM_PROXIES is configured, the client IP is located at -num_proxies - 1
        # Example: Client (ip_list[0]) -> Proxy1 (ip_list[1]) -> Django: len=2, num_proxies=1 -> index -2
        if len(ip_list) >= (num_proxies + 1) and num_proxies > 0:
            candidate_ip = ip_list[-num_proxies - 1]
        elif num_proxies > 0 and len(ip_list) == num_proxies:
            candidate_ip = ip_list[0]
        else:
            candidate_ip = ip_list[0]

        # Validate that the candidate is a valid IPv4/IPv6 address
        try:
            ipaddress.ip_address(candidate_ip)
            return candidate_ip
        except ValueError:
            return remote_addr

    @classmethod
    def get_client_identity(cls, request, scope: str) -> str:
        """
        Builds a composite rate-limiting key using:
        1. Authenticated User ID (if authenticated)
        2. Session Key / Auth Token hash
        3. Client IP address
        4. Target Scope / Endpoint
        """
        ip = cls.get_trusted_client_ip(request)

        # 1. Authenticated user
        user = getattr(request, 'user', None)
        if user and getattr(user, 'is_authenticated', False):
            user_id = str(user.pk)
            return f"scope:{scope}:user:{user_id}"

        # 2. Authorization header token hash (for stateless mobile / frontend clients)
        auth_header = request.META.get('HTTP_AUTHORIZATION', '')
        if auth_header and auth_header.startswith('Bearer '):
            import hashlib
            token_hash = hashlib.sha256(auth_header.encode('utf-8')).hexdigest()[:16]
            return f"scope:{scope}:token:{token_hash}"

        # 3. Session key if available
        session_key = getattr(getattr(request, 'session', None), 'session_key', None)
        if session_key:
            return f"scope:{scope}:sess:{session_key}"

        # 4. Anonymous visitor IP fallback
        return f"scope:{scope}:ip:{ip}"
