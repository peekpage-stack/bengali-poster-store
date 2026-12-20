"""
Token Bucket Rate Limiter with Redis Lua and Django Cache Fallback
--------------------------------------------------------------------------------
Provides Redis-atomic rate limiting and a best-effort Django cache fallback.

Key properties of each bucket:
- capacity: Maximum burst token capacity.
- refill_rate: Tokens added per second.
- cost: Tokens consumed per accepted request.
- last_refilled: Timestamp of last refill calculation.
- current_tokens: Available tokens remaining.

Features:
- Native Redis Lua script execution when redis client is available.
- Non-atomic Django cache fallback for environments without a shared Redis backend.
- Calculates exact retry-after seconds on rejection.
- Zero-drift floating-point token replenishment.
"""

import time
import math
import logging
from typing import Tuple, Optional, Any
from django.core.cache import cache
from django.conf import settings

logger = logging.getLogger(__name__)

# Atomic Token Bucket Lua Script for Redis
# KEYS[1]: Rate limit key
# ARGV[1]: Bucket capacity (max tokens, float)
# ARGV[2]: Refill rate (tokens per second, float)
# ARGV[3]: Request cost (tokens to consume, float)
# ARGV[4]: Current timestamp (seconds float)
# ARGV[5]: Key expiration TTL (seconds integer)
# Returns:
# [allowed (1 or 0), remaining_tokens (float), retry_after_seconds (float)]
TOKEN_BUCKET_LUA_SCRIPT = """
local key = KEYS[1]
local capacity = tonumber(ARGV[1])
local refill_rate = tonumber(ARGV[2])
local cost = tonumber(ARGV[3])
local now = tonumber(ARGV[4])
local ttl = tonumber(ARGV[5])

local data = redis.call('HMGET', key, 'tokens', 'last_refilled')
local tokens = tonumber(data[1])
local last_refilled = tonumber(data[2])

if tokens == nil or last_refilled == nil then
    tokens = capacity
    last_refilled = now
else
    local elapsed = math.max(0, now - last_refilled)
    tokens = math.min(capacity, tokens + (elapsed * refill_rate))
    last_refilled = now
end

local allowed = 0
local retry_after = 0

if tokens >= cost then
    allowed = 1
    tokens = tokens - cost
else
    allowed = 0
    local needed = cost - tokens
    if refill_rate > 0 then
        retry_after = math.ceil(needed / refill_rate)
    else
        retry_after = ttl
    end
    if retry_after <= 0 then
        retry_after = 1
    end
end

redis.call('HMSET', key, 'tokens', tokens, 'last_refilled', last_refilled)
redis.call('EXPIRE', key, ttl)

return {allowed, tostring(tokens), tostring(retry_after)}
"""


class RateLimitUnavailable(Exception):
    """Raised when an endpoint's configured fail-closed limiter cannot use its cache."""


class TokenBucket:
    """
    Token Bucket evaluator with atomic operations.
    """

    def __init__(
        self,
        capacity: float,
        refill_rate: float,
        cost: float = 1.0,
        ttl_seconds: Optional[int] = None,
        fail_open: bool = True,
    ):
        """
        :param capacity: Maximum number of tokens the bucket can hold.
        :param refill_rate: Tokens added per second.
        :param cost: Number of tokens consumed per request.
        :param ttl_seconds: Expiration TTL for stale buckets.
        """
        self.capacity = float(capacity)
        self.refill_rate = float(refill_rate)
        self.cost = float(cost)
        self.fail_open = fail_open
        # Default TTL is time to fill bucket from 0 to full + safety margin
        if ttl_seconds is not None:
            self.ttl_seconds = int(ttl_seconds)
        else:
            time_to_fill = (self.capacity / self.refill_rate) if self.refill_rate > 0 else 3600
            self.ttl_seconds = max(300, int(math.ceil(time_to_fill * 2)))

    def consume(self, key: str, custom_cost: Optional[float] = None) -> Tuple[bool, float, int]:
        """
        Attempts to consume tokens from the bucket identified by `key`.

        Returns:
            (allowed: bool, remaining_tokens: float, retry_after_seconds: int)
        """
        cost = float(custom_cost) if custom_cost is not None else self.cost
        now = time.time()

        # 1. Attempt Redis Lua execution if redis connection exists
        redis_result = self._try_redis_consume(key, cost, now)
        if redis_result is not None:
            return redis_result

        # 2. Resilient fallback using Django Cache backend
        return self._fallback_consume(key, cost, now)

    def _try_redis_consume(self, key: str, cost: float, now: float) -> Optional[Tuple[bool, float, int]]:
        """
        Checks if underlying cache is a redis client and executes atomic Lua script.
        Handles redis disconnection gracefully by returning None to fall back.
        """
        try:
            # Check for direct or raw redis client in django-redis or django.core.cache
            client = getattr(cache, 'client', None)
            raw_client = getattr(client, 'get_client', None)
            redis_conn = raw_client() if callable(raw_client) else None

            if redis_conn is None:
                # Check cache._cache for direct redis instance
                redis_conn = getattr(cache, '_cache', None)

            if redis_conn is not None and hasattr(redis_conn, 'eval'):
                res = redis_conn.eval(
                    TOKEN_BUCKET_LUA_SCRIPT,
                    1,
                    key,
                    self.capacity,
                    self.refill_rate,
                    cost,
                    now,
                    self.ttl_seconds
                )
                if res and isinstance(res, (list, tuple)) and len(res) >= 3:
                    allowed = bool(int(res[0]) == 1)
                    remaining = max(0.0, float(res[1]))
                    retry_after = int(float(res[2]))
                    return allowed, remaining, retry_after
        except Exception as exc:
            logger.warning(f"Redis TokenBucket Lua execution failed, falling back to cache: {exc}")
            return None
        return None

    def _fallback_consume(self, key: str, cost: float, now: float) -> Tuple[bool, float, int]:
        """
        Best-effort token bucket update using Django cache; get/set is not atomic.
        Stores state: {'tokens': float, 'last_refilled': float}.
        """
        cache_key = f"tb:{key}"
        try:
            data = cache.get(cache_key)
            if not data or not isinstance(data, dict):
                tokens = self.capacity
                last_refilled = now
            else:
                tokens = float(data.get('tokens', self.capacity))
                last_refilled = float(data.get('last_refilled', now))

            # Refill tokens
            elapsed = max(0.0, now - last_refilled)
            tokens = min(self.capacity, tokens + (elapsed * self.refill_rate))
            last_refilled = now

            if tokens >= cost:
                tokens -= cost
                cache.set(cache_key, {'tokens': tokens, 'last_refilled': last_refilled}, timeout=self.ttl_seconds)
                return True, round(tokens, 2), 0
            else:
                needed = cost - tokens
                retry_after = math.ceil(needed / self.refill_rate) if self.refill_rate > 0 else self.ttl_seconds
                retry_after = max(1, int(retry_after))
                # Update last_refilled to prevent losing fractional replenished tokens
                cache.set(cache_key, {'tokens': tokens, 'last_refilled': last_refilled}, timeout=self.ttl_seconds)
                return False, round(tokens, 2), retry_after
        except Exception as exc:
            logger.error(f"Fallback TokenBucket cache failure on {key}: {exc}")
            if not self.fail_open:
                raise RateLimitUnavailable from exc
            return True, self.capacity, 0

    def get_status(self, key: str) -> dict:
        """
        Inspect current tokens without consuming. Useful for rate limit headers (X-RateLimit-Remaining).
        """
        cache_key = f"tb:{key}"
        now = time.time()
        try:
            data = cache.get(cache_key)
            if not data or not isinstance(data, dict):
                return {
                    'tokens': self.capacity,
                    'capacity': self.capacity,
                    'refill_rate': self.refill_rate,
                }
            tokens = float(data.get('tokens', self.capacity))
            last_refilled = float(data.get('last_refilled', now))
            elapsed = max(0.0, now - last_refilled)
            current = min(self.capacity, tokens + (elapsed * self.refill_rate))
            return {
                'tokens': round(current, 2),
                'capacity': self.capacity,
                'refill_rate': self.refill_rate,
            }
        except Exception:
            return {
                'tokens': self.capacity,
                'capacity': self.capacity,
                'refill_rate': self.refill_rate,
            }
