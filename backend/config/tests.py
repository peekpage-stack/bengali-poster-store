from unittest.mock import patch

from django.test import SimpleTestCase
from django.urls import reverse


class HealthCheckTests(SimpleTestCase):
    def test_liveness_is_lightweight_and_does_not_expose_details(self):
        response = self.client.get(reverse('health-live'))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {'status': 'ok'})
        self.assertIn('no-store', response.headers['Cache-Control'])

    def test_readiness_returns_only_generic_status_when_database_is_unavailable(self):
        with patch(
            'config.health.database_is_ready',
            return_value=False,
        ):
            response = self.client.get(reverse('health-ready'))

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json(), {'status': 'not_ready'})
        self.assertNotIn('private database details', response.content.decode())
