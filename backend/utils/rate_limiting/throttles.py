"""
Token Bucket Rate Limiting Decorators and DRF Throttle Integration
------------------------------------------------------------------
Integrates TokenBucket seamlessly into Django and Django Rest Framework (DRF) views.
"""

from functools import wraps
from django.http import JsonResponse
from rest_framework import status
from rest_framework.exceptions import APIException
from rest_framework.throttling import BaseThrottle
from .token_bucket import RateLimitUnavailable, TokenBucket
from .config import ENDPOINT_BUCKETS, ClientIdentityResolver


class RateLimitUnavailableAPI(APIException):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    default_detail = {
        'error': 'Rate limiting is temporarily unavailable.',
        'code': 'rate_limit_unavailable',
    }
    default_code = 'rate_limit_unavailable'


def token_bucket_limit(
    scope_or_bucket,
    cost: float = 1.0,
    identity_func=None
):
    """
    Decorator for Django / DRF API views to enforce Token Bucket rate limits.

    :param scope_or_bucket: Name of scope in ENDPOINT_BUCKETS (e.g. 'order_create')
                            or an instance of TokenBucket.
    :param cost: Token cost for this call.
    :param identity_func: Optional custom callable (request -> identity_str).
    """
    def decorator(view_func):
        @wraps(view_func)
        def wrapper(request, *args, **kwargs):
            # Resolve bucket
            if isinstance(scope_or_bucket, TokenBucket):
                bucket = scope_or_bucket
                scope_name = 'custom'
            else:
                scope_name = str(scope_or_bucket)
                bucket = ENDPOINT_BUCKETS.get(scope_name, ENDPOINT_BUCKETS['general_api'])

            # Resolve identity
            if identity_func:
                ident = identity_func(request)
            else:
                ident = ClientIdentityResolver.get_client_identity(request, scope_name)

            try:
                allowed, remaining, retry_after = bucket.consume(ident, custom_cost=cost)
            except RateLimitUnavailable:
                return JsonResponse({
                    'error': 'Rate limiting is temporarily unavailable.',
                    'code': 'rate_limit_unavailable',
                }, status=status.HTTP_503_SERVICE_UNAVAILABLE)

            if not allowed:
                response = JsonResponse({
                    'error': 'Too Many Requests',
                    'detail': 'Rate limit exceeded. Please try again later.',
                    'retry_after': retry_after
                }, status=status.HTTP_429_TOO_MANY_REQUESTS)
                response['Retry-After'] = str(retry_after)
                response['X-RateLimit-Limit'] = str(int(bucket.capacity))
                response['X-RateLimit-Remaining'] = str(int(remaining))
                return response

            response = view_func(request, *args, **kwargs)
            # Add informative rate limit headers to successful responses
            try:
                response['X-RateLimit-Limit'] = str(int(bucket.capacity))
                response['X-RateLimit-Remaining'] = str(int(remaining))
            except Exception:
                pass
            return response
        return wrapper
    return decorator


class TokenBucketThrottle(BaseThrottle):
    """
    DRF BaseThrottle adapter using TokenBucket.
    Attach directly to `throttle_classes = [TokenBucketThrottle]`.
    Set `token_bucket_scope = 'order_create'` on the APIView.
    """
    scope = 'general_api'

    def __init__(self):
        self.retry_after = 0

    def allow_request(self, request, view):
        scope_name = getattr(view, 'token_bucket_scope', self.scope)
        bucket = ENDPOINT_BUCKETS.get(scope_name, ENDPOINT_BUCKETS.get('general_api'))

        ident = ClientIdentityResolver.get_client_identity(request, scope_name)
        cost = getattr(view, 'token_bucket_cost', 1.0)

        try:
            allowed, remaining, retry_after = bucket.consume(ident, custom_cost=cost)
        except RateLimitUnavailable as error:
            raise RateLimitUnavailableAPI() from error
        self.retry_after = retry_after
        self.remaining = remaining
        self.capacity = bucket.capacity

        # Attach to underlying WSGI/ASGI HttpRequest for middleware to add standard headers on response
        try:
            http_req = getattr(request, '_request', request)
            setattr(http_req, '_token_bucket_limit', bucket.capacity)
            setattr(http_req, '_token_bucket_remaining', remaining)
            setattr(request, '_token_bucket_limit', bucket.capacity)
            setattr(request, '_token_bucket_remaining', remaining)
        except Exception:
            pass

        return allowed

    def wait(self):
        """
        Returns number of seconds to wait before retrying.
        """
        return self.retry_after
