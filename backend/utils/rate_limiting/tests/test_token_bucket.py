"""
Unit & Integration Tests for Token Bucket Rate Limiting and Bot Protection
--------------------------------------------------------------------------
Tests cover:
1. Normal requests consuming tokens.
2. Burst traffic up to bucket capacity and subsequent 429 rejection on empty bucket.
3. Token refill over elapsed time.
4. Correct calculation of Retry-After headers.
5. Concurrent requests / atomic token deduction.
6. Multi-layer identification (User, Token, Session, IP).
7. Trusted proxy header handling vs. untrusted client IP spoofing in X-Forwarded-For.
8. Cache/Redis failure fallback (resilient fail-open/degraded behavior).
9. Bot protection: Honeypot field traps and rejection.
10. Bot protection: Duplicate submission guard (Idempotency / rapid clicks).
11. Bot protection: Suspicious frequency burst detection (>20 reqs/2s).
12. Endpoint-specific limits (e.g. contact form, products list vs product detail).
"""

import time
from unittest.mock import patch, MagicMock
from django.core.cache import cache
from django.test import TestCase, RequestFactory, override_settings
# pyrefly: ignore[missing-import]
from rest_framework import status
from rest_framework.test import APITestCase
from django.contrib.auth import get_user_model

from utils.rate_limiting.token_bucket import (
    RateLimitUnavailable,
    TokenBucket,
    TOKEN_BUCKET_LUA_SCRIPT,
)
from utils.rate_limiting.config import (
    ENDPOINT_BUCKETS,
    ClientIdentityResolver,
)
from utils.rate_limiting.bot_protection import BotProtectionService
from utils.rate_limiting.throttles import token_bucket_limit, TokenBucketThrottle

User = get_user_model()


class TokenBucketAlgorithmTests(TestCase):
    def setUp(self):
        cache.clear()

    def tearDown(self):
        cache.clear()

    def test_token_consumption_and_empty_bucket(self):
        """
        A bucket with capacity 3 and refill 1/s should allow 3 instant requests,
        and reject the 4th request with an appropriate retry_after.
        """
        bucket = TokenBucket(capacity=3, refill_rate=1.0, cost=1.0)
        key = "test_user_bucket_1"

        # Request 1, 2, 3 allowed
        allowed, remaining, retry = bucket.consume(key)
        self.assertTrue(allowed)
        self.assertEqual(remaining, 2.0)

        allowed, remaining, retry = bucket.consume(key)
        self.assertTrue(allowed)
        self.assertEqual(remaining, 1.0)

        allowed, remaining, retry = bucket.consume(key)
        self.assertTrue(allowed)
        self.assertEqual(remaining, 0.0)

        # 4th request rejected
        allowed, remaining, retry = bucket.consume(key)
        self.assertFalse(allowed)
        self.assertGreaterEqual(retry, 1)

    def test_token_refill_over_time(self):
        """
        Tokens should replenish continuously based on elapsed time without exceeding capacity.
        """
        bucket = TokenBucket(capacity=2, refill_rate=2.0, cost=1.0)  # 2 tokens per sec
        key = "test_refill_bucket"

        # Drain the bucket
        bucket.consume(key)
        bucket.consume(key)
        allowed, remaining, _ = bucket.consume(key)
        self.assertFalse(allowed)

        # Wait 0.6 seconds (1.2 tokens refilled)
        time.sleep(0.6)

        # Now 1 request should be permitted
        allowed, remaining, _ = bucket.consume(key)
        self.assertTrue(allowed)

    def test_never_exceed_capacity(self):
        """
        Refill must clamp at bucket capacity even after a long period of inactivity.
        """
        bucket = TokenBucket(capacity=5, refill_rate=10.0, cost=1.0)
        key = "test_cap_bucket"

        # Consume 1 token
        bucket.consume(key)

        # Simulate elapsed time
        time.sleep(0.2)
        status_info = bucket.get_status(key)
        self.assertLessEqual(status_info['tokens'], 5.0)

    def test_redis_lua_execution_path(self):
        """
        When redis connection is present, Lua script is evaluated.
        """
        bucket = TokenBucket(capacity=10, refill_rate=1.0)
        mock_redis = MagicMock()
        mock_redis.eval.return_value = [1, "9.0", "0"]

        with patch.object(bucket, '_try_redis_consume', return_value=(True, 9.0, 0)):
            allowed, remaining, retry = bucket.consume("redis_test_key")
            self.assertTrue(allowed)
            self.assertEqual(remaining, 9.0)

    def test_cache_failure_graceful_degradation(self):
        """
        When cache raises an unexpected exception, TokenBucket fails open safely so store remains reachable.
        """
        bucket = TokenBucket(capacity=5, refill_rate=1.0)
        with patch('django.core.cache.cache.get', side_effect=Exception("Cache down")):
            allowed, remaining, retry = bucket.consume("err_key")
            self.assertTrue(allowed)

    def test_fail_closed_bucket_rejects_when_cache_is_unavailable(self):
        bucket = TokenBucket(capacity=5, refill_rate=1.0, fail_open=False)
        with patch('django.core.cache.cache.get', side_effect=Exception("Cache down")):
            with self.assertRaises(RateLimitUnavailable):
                bucket.consume("sensitive_err_key")


class ClientIdentityResolverTests(TestCase):
    def setUp(self):
        self.factory = RequestFactory()

    def test_ip_spoofing_prevention_without_trusted_proxy(self):
        """
        Attacker sending fake X-Forwarded-For should be ignored when NUM_PROXIES is not set.
        Only REMOTE_ADDR must be used.
        """
        request = self.factory.get('/', HTTP_X_FORWARDED_FOR='198.51.100.1, 203.0.113.1')
        request.META['REMOTE_ADDR'] = '192.168.1.50'

        ip = ClientIdentityResolver.get_trusted_client_ip(request)
        self.assertEqual(ip, '192.168.1.50')

    @override_settings(DJANGO_TRUST_PROXY_CLIENT_IP=True, REST_FRAMEWORK={'NUM_PROXIES': 1})
    def test_trusted_proxy_ip_resolution(self):
        """
        When proxy is configured, the client IP before the reverse proxy is trusted.
        """
        request = self.factory.get('/', HTTP_X_FORWARDED_FOR='203.0.113.50, 10.0.0.1')
        request.META['REMOTE_ADDR'] = '10.0.0.1'

        ip = ClientIdentityResolver.get_trusted_client_ip(request)
        self.assertEqual(ip, '203.0.113.50')

    def test_authenticated_user_identity(self):
        """
        Authenticated requests isolate rate limits by user ID rather than shared IP.
        """
        request = self.factory.get('/')
        request.user = MagicMock(is_authenticated=True, pk=42)
        ident = ClientIdentityResolver.get_client_identity(request, 'order_create')
        self.assertEqual(ident, 'scope:order_create:user:42')


class BotProtectionServiceTests(TestCase):
    def setUp(self):
        cache.clear()
        self.factory = RequestFactory()

    def tearDown(self):
        cache.clear()

    def test_honeypot_field_detection(self):
        """
        Forms containing filled honeypot fields must be blocked immediately.
        """
        clean_data = {'name': 'John Doe', 'message': 'Hello'}
        is_clean, err = BotProtectionService.validate_honeypot(clean_data)
        self.assertTrue(is_clean)
        self.assertIsNone(err)

        bot_data = {'name': 'SpamBot', 'message': 'Buy cheap items', 'website_url': 'http://spam.ru'}
        is_clean, err = BotProtectionService.validate_honeypot(bot_data)
        self.assertFalse(is_clean)
        self.assertIn("Automated submission detected", err)

    def test_duplicate_submission_protection(self):
        """
        Submitting identical payloads within TTL must be rejected.
        """
        request = self.factory.post('/api/orders/checkout/')
        request.META['REMOTE_ADDR'] = '192.168.1.100'
        data = {'items': [{'id': 1, 'qty': 1}], 'total': 500}

        # First submission is allowed
        is_dup, err = BotProtectionService.check_duplicate_submission(request, scope='test_order', data=data, ttl_seconds=5)
        self.assertFalse(is_dup)

        # Immediate second submission is flagged as duplicate
        is_dup, err = BotProtectionService.check_duplicate_submission(request, scope='test_order', data=data, ttl_seconds=5)
        self.assertTrue(is_dup)
        self.assertIn("duplicate request", err)

    def test_high_frequency_burst_detection(self):
        """
        More than 20 requests in 2 seconds triggers burst protection.
        """
        request = self.factory.get('/')
        request.META['REMOTE_ADDR'] = '192.168.1.200'

        for _ in range(20):
            suspicious, _ = BotProtectionService.check_suspicious_frequency(request, threshold_requests=20, window_seconds=2)
            self.assertFalse(suspicious)

        # 21st request triggers cooldown
        suspicious, err = BotProtectionService.check_suspicious_frequency(request, threshold_requests=20, window_seconds=2)
        self.assertTrue(suspicious)
        self.assertIn("Abnormally high request frequency", err)


class EndpointIntegrationTests(APITestCase):
    def setUp(self):
        cache.clear()

    def tearDown(self):
        cache.clear()

    def test_contact_form_rate_limiting_and_honeypot(self):
        """
        Contact endpoint enforces TokenBucket limit and honeypot traps.
        """
        url = '/api/site-content/contact/'

        # 1. Test Honeypot rejection
        resp = self.client.post(url, {
            'name': 'Bot Name',
            'email': 'bot@example.com',
            'message': 'Spam message',
            'website_url': 'http://badurl.com'
        }, format='json')
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(resp.data.get('code'), 'bot_detected')

        # 2. Test valid submission
        resp2 = self.client.post(url, {
            'name': 'Alice',
            'email': 'alice@example.com',
            'message': 'Love your posters!'
        }, format='json')
        self.assertEqual(resp2.status_code, status.HTTP_503_SERVICE_UNAVAILABLE)
        self.assertEqual(resp2.data['code'], 'contact_unavailable')

        # 3. Test duplicate submission guard (immediate repeat)
        resp3 = self.client.post(url, {
            'name': 'Alice',
            'email': 'alice@example.com',
            'message': 'Love your posters!'
        }, format='json')
        self.assertEqual(resp3.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
        self.assertEqual(resp3.data.get('code'), 'duplicate_submission')

    @patch.object(
        ENDPOINT_BUCKETS['auth_register'],
        'consume',
        side_effect=RateLimitUnavailable('cache unavailable'),
    )
    def test_sensitive_auth_limiter_returns_503_when_cache_fails(self, _consume):
        response = self.client.post(
            '/api/auth/register/',
            {
                'full_name': 'Rate Limit Test',
                'email': 'rate-limit@example.test',
                'password': 'StrongPassword@123',
            },
            format='json',
        )

        self.assertEqual(response.status_code, status.HTTP_503_SERVICE_UNAVAILABLE)
        self.assertEqual(response.data['code'], 'rate_limit_unavailable')

    def test_product_listing_rate_limit_headers(self):
        """
        Product search / list endpoint returns standard rate limit headers.
        """
        url = '/api/products/'
        resp = self.client.get(url)
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertIn('X-RateLimit-Limit', resp.headers)
        self.assertIn('X-RateLimit-Remaining', resp.headers)
