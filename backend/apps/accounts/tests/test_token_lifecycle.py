from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from apps.accounts.views import get_tokens_for_user


class CustomerTokenLifecycleTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            email='token-customer@example.test',
            password='strong-customer-password-2026',
            full_name='Token Customer',
        )
        self.client = APIClient()

    def test_refresh_rotation_blacklists_previous_refresh_token(self):
        original_tokens = get_tokens_for_user(self.user)

        response = self.client.post(
            reverse('token_refresh'),
            {'refresh': original_tokens['refresh']},
            format='json',
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn('access', response.data)
        self.assertIn('refresh', response.data)
        self.assertNotEqual(response.data['refresh'], original_tokens['refresh'])

        replay = self.client.post(
            reverse('token_refresh'),
            {'refresh': original_tokens['refresh']},
            format='json',
        )
        self.assertEqual(replay.status_code, 401)

    def test_logout_revokes_refresh_token_idempotently(self):
        tokens = get_tokens_for_user(self.user)

        response = self.client.post(
            reverse('customer_logout'),
            {'refresh': tokens['refresh']},
            format='json',
        )
        repeat = self.client.post(
            reverse('customer_logout'),
            {'refresh': tokens['refresh']},
            format='json',
        )
        refresh_attempt = self.client.post(
            reverse('token_refresh'),
            {'refresh': tokens['refresh']},
            format='json',
        )

        self.assertEqual(response.status_code, 204)
        self.assertEqual(repeat.status_code, 204)
        self.assertEqual(refresh_attempt.status_code, 401)
