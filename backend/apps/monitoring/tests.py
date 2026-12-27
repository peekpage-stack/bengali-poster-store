from unittest.mock import patch

from django.test import TestCase
from rest_framework.test import APIClient

from apps.monitoring.models import MonitoringEvent, VisitorSession

ADMIN_USER = {'_id': 'admin-mon-1', 'username': 'monadmin', 'admin_role': 'super_admin', 'permissions': ['reports']}


class MonitoringTests(TestCase):
    def setUp(self):
        self.client = APIClient()

    def _auth_patch(self):
        def fake_has_perm(self_perm, request, view):
            request.admin_user = ADMIN_USER
            return True
        return patch('apps.admin_auth.permissions.IsMongoDBAdminAuthenticated.has_permission', fake_has_perm)

    def test_admin_monitoring_requires_auth(self):
        self.assertIn(self.client.get('/api/admin-portal/monitoring/overview/').status_code, (401, 403))
        self.assertIn(self.client.get('/api/admin-portal/monitoring/live-visitors/').status_code, (401, 403))
        self.assertIn(self.client.get('/api/admin-portal/monitoring/health/').status_code, (401, 403))

    def test_public_beacon_tracks_anonymous_session_and_admin_reads_metrics(self):
        res1 = self.client.post('/api/monitoring/track/', {
            'session_id': 'anon-sess-123456',
            'event_type': 'page_view',
            'path': '/shop',
            'device_type': 'Desktop',
            'browser': 'Chrome',
            'referrer': 'https://google.com/search?q=bengali+posters',
        }, format='json')
        self.assertEqual(res1.status_code, 200)

        res2 = self.client.post('/api/monitoring/track/', {
            'session_id': 'anon-sess-123456',
            'event_type': 'add_to_cart',
            'path': '/product/1',
            'device_type': 'Desktop',
            'browser': 'Chrome',
        }, format='json')
        self.assertEqual(res2.status_code, 200)

        self.assertEqual(VisitorSession.objects.count(), 1)
        self.assertEqual(MonitoringEvent.objects.count(), 2)

        with self._auth_patch():
            ov = self.client.get('/api/admin-portal/monitoring/overview/?range=today')
            self.assertEqual(ov.status_code, 200)
            self.assertEqual(ov.data['kpis']['active_visitors'], 1)
            self.assertEqual(ov.data['funnel']['add_to_cart'], 1)
            self.assertIn('postgres', ov.data['health'])
            self.assertIn('mongodb', ov.data['health'])
            self.assertEqual(ov.data['traffic_sources'][0]['source'], 'google.com')

            live = self.client.get('/api/admin-portal/monitoring/live-visitors/')
            self.assertEqual(live.status_code, 200)
            self.assertEqual(live.data['active_count'], 1)
            self.assertNotIn('email', live.data['active_visitors'][0])
