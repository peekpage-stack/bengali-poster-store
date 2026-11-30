"""
Token Bucket Rate Limiting Middleware
-------------------------------------
Adds response headers (X-RateLimit-Limit, X-RateLimit-Remaining) across API responses
when throttled by TokenBucketThrottle.
"""

from typing import Callable
from django.http import HttpRequest, HttpResponse


class TokenBucketHeaderMiddleware:
    """
    Attaches rate limit information to outgoing API responses if populated by the throttler.
    """

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]):
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        response = self.get_response(request)

        # Retrieve any rate limit metadata attached to the request during throttle evaluation
        limit = getattr(request, '_token_bucket_limit', None)
        remaining = getattr(request, '_token_bucket_remaining', None)

        if limit is not None:
            response['X-RateLimit-Limit'] = str(int(limit))
        if remaining is not None:
            response['X-RateLimit-Remaining'] = str(int(remaining))

        return response
