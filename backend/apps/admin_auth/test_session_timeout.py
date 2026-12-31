from datetime import datetime, timedelta, timezone
from unittest.mock import Mock, patch

import bcrypt
import jwt
from django.conf import settings
from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from .permissions import ADMIN_ACCESS_COOKIE_NAME


class AdminSessionInactivityTimeoutTests(TestCase):
    def setUp(self):
        cache.clear()
        self.admin = {
            '_id': 'admin-timeout-id',
            'username': 'timeout-admin',
            'password': bcrypt.hashpw(b'StrongAdminPass!2026', bcrypt.gensalt()).decode(),
            'role': 'admin',
            'token_version': 0,
        }
        self.admin_collection = Mock()
        self.admin_collection.find_one.side_effect = lambda query: (
            self.admin if query.get('username') == self.admin['username'] else None
        )

        def fake_update_one(query, update):
            # Honor conditional session_expires_at filter like real MongoDB
            exp_filter = query.get('session_expires_at')
            if isinstance(exp_filter, dict) and '$gt' in exp_filter:
                stored = self.admin.get('session_expires_at')
                if not isinstance(stored, datetime) or stored <= exp_filter['$gt']:
                    return Mock(matched_count=0, modified_count=0)
            if '$set' in update:
                self.admin.update(update['$set'])
            if '$inc' in update:
                for key, val in update['$inc'].items():
                    self.admin[key] = self.admin.get(key, 0) + val
            if '$unset' in update:
                for key in update['$unset']:
                    self.admin.pop(key, None)
            return Mock(matched_count=1, modified_count=1)

        self.admin_collection.update_one.side_effect = fake_update_one
        self.audit_collection = Mock()
        self.client = APIClient()

        for target in (
            'apps.admin_auth.permissions.get_admin_collection',
            'apps.admin_auth.views.get_admin_collection',
        ):
            p = patch(target, return_value=self.admin_collection)
            p.start()
            self.addCleanup(p.stop)

        p_logs = patch(
            'apps.admin_auth.views.get_admin_logs_collection',
            return_value=self.audit_collection,
        )
        p_logs.start()
        self.addCleanup(p_logs.stop)

        # Bypass CAPTCHA for unit testing session lifecycle
        p_captcha = patch(
            'apps.admin_auth.views.verify_admin_captcha',
            return_value=(True, None, None),
        )
        p_captcha.start()
        self.addCleanup(p_captcha.stop)

    def _login(self):
        resp = self.client.post(
            reverse('admin_login'),
            {'username': 'timeout-admin', 'password': 'StrongAdminPass!2026'},
            format='json',
        )
        self.assertEqual(resp.status_code, 200)
        return resp

    def test_default_timeout_is_90_minutes(self):
        self.assertEqual(settings.ADMIN_ACCESS_TOKEN_LIFETIME_MINUTES, 90)
        resp = self._login()
        self.assertEqual(resp.data['inactivity_timeout_seconds'], 5400)
        self.assertIn('session_expires_at', resp.data)
        self.assertIn('server_time', resp.data)
        self.assertIn('active_session_id', self.admin)
        self.assertIn('session_expires_at', self.admin)

    def test_polling_verify_does_not_extend_inactivity_expiry(self):
        self._login()
        initial_expiry = self.admin['session_expires_at']

        resp = self.client.get(reverse('admin_verify_token'))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(self.admin['session_expires_at'], initial_expiry)
        self.assertEqual(
            datetime.fromisoformat(resp.data['session_expires_at']),
            initial_expiry,
        )

    def test_activity_endpoint_extends_active_session(self):
        self._login()
        # Simulate session halfway to expiration (45 minutes left)
        halfway = datetime.now(timezone.utc) + timedelta(minutes=45)
        self.admin['session_expires_at'] = halfway

        resp = self.client.post(reverse('admin_session_activity'))
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.data['valid'])
        new_expiry = self.admin['session_expires_at']
        self.assertGreater(new_expiry, halfway + timedelta(minutes=40))

    def test_expired_session_rejected_and_cannot_be_extended(self):
        self._login()
        # Force inactivity expiration in the past (> 90 min idle)
        self.admin['session_expires_at'] = datetime.now(timezone.utc) - timedelta(seconds=5)

        verify_resp = self.client.get(reverse('admin_verify_token'))
        self.assertIn(verify_resp.status_code, (401, 403))

        extend_resp = self.client.post(reverse('admin_session_activity'))
        self.assertIn(extend_resp.status_code, (401, 403))

    def test_expired_jwt_rejected_even_if_mongo_future(self):
        self._login()
        expired_token = jwt.encode(
            {
                'username': self.admin['username'],
                'role': 'admin',
                'token_type': 'admin_access',
                'token_version': 0,
                'sid': self.admin['active_session_id'],
                'iss': 'peekpage-admin-auth',
                'aud': 'peekpage-admin-api',
                'iat': datetime.now(timezone.utc) - timedelta(minutes=100),
                'exp': datetime.now(timezone.utc) - timedelta(minutes=10),
            },
            settings.ADMIN_JWT_SIGNING_KEY,
            algorithm='HS256',
        )
        self.client.cookies[ADMIN_ACCESS_COOKIE_NAME] = expired_token
        resp = self.client.get(reverse('admin_verify_token'))
        self.assertIn(resp.status_code, (401, 403))

    def test_mismatched_session_id_rejected(self):
        self._login()
        self.admin['active_session_id'] = 'other-session-id'
        resp = self.client.get(reverse('admin_verify_token'))
        self.assertIn(resp.status_code, (401, 403))

    def test_logout_clears_session_metadata_and_revokes_token(self):
        self._login()
        old_cookie = self.client.cookies[ADMIN_ACCESS_COOKIE_NAME].value
        logout_resp = self.client.post(reverse('admin_logout'))
        self.assertEqual(logout_resp.status_code, 204)
        self.assertNotIn('active_session_id', self.admin)
        self.assertNotIn('session_expires_at', self.admin)
        self.assertEqual(self.admin['token_version'], 1)

        self.client.cookies[ADMIN_ACCESS_COOKIE_NAME] = old_cookie
        resp = self.client.get(reverse('admin_verify_token'))
        self.assertIn(resp.status_code, (401, 403))
