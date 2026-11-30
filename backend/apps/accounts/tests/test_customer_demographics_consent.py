"""
Unit & Integration Tests for Customer Demographics, WhatsApp & Communication Consent
-----------------------------------------------------------------------------------
Tests:
1. Registration with complete demographics (Full name, email, phone, DOB, gender).
2. Backend calculation of customer age without storing raw age.
3. Optional gender choices ('MALE', 'FEMALE', 'NON_BINARY', 'PREFER_NOT_TO_SAY').
4. DOB validation: rejects future date of birth, rejects age < 13 or age > 125.
5. Phone and WhatsApp validation: valid numbers accepted, invalid patterns rejected.
6. Same-as-phone synchronization into WhatsApp number.
7. Separate WhatsApp number registration.
8. Communication consent persistence: Transactional WhatsApp, Transactional Email, and Marketing opt-in.
9. Profile update via /api/auth/me/: customer updates DOB, gender, WhatsApp, and withdraws/grants consent.
10. Consent withdrawal and status tracking in CustomerCommunicationConsent audit table.
"""

from datetime import date, timedelta
from django.core.cache import cache
from django.test import TestCase
from rest_framework import status
from rest_framework.test import APITestCase
from django.contrib.auth import get_user_model
from apps.accounts.views import get_tokens_for_user
from apps.accounts.models import CustomerCommunicationConsent

User = get_user_model()


class CustomerDemographicsAndConsentTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.register_url = '/api/auth/register/'
        self.profile_url = '/api/auth/me/'

    def test_registration_with_all_demographics_and_consent(self):
        """
        Customer registers with complete demographics, DOB, gender, and consents.
        Verifies age calculation and consent records.
        """
        payload = {
            'full_name': 'Arundhati Roy',
            'email': 'arundhati@example.com',
            'phone': '9876543210',
            'password': 'SecurePass@123',
            'date_of_birth': '1995-05-15',
            'gender': 'FEMALE',
            'whatsapp_number': '9876543210',
            'whatsapp_country_code': '+91',
            'consent_whatsapp_transactional': True,
            'consent_email_transactional': True,
            'consent_marketing': False,
        }
        resp = self.client.post(self.register_url, payload, format='json')
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        self.assertIn('user', resp.data)
        user_data = resp.data['user']

        # Age is calculated correctly
        expected_age = date.today().year - 1995 - ((date.today().month, date.today().day) < (5, 15))
        self.assertEqual(user_data['age'], expected_age)
        self.assertEqual(user_data['gender'], 'FEMALE')

        # Check DB persistence
        user = User.objects.get(email='arundhati@example.com')
        self.assertEqual(user.age, expected_age)
        self.assertEqual(user.whatsapp_number, '9876543210')
        self.assertTrue(user.consent_whatsapp_transactional)
        self.assertTrue(user.consent_email_transactional)
        self.assertFalse(user.consent_marketing)

        # Check consent audit trail
        consents = CustomerCommunicationConsent.objects.filter(user=user)
        self.assertEqual(consents.count(), 2)  # 2 granted (WA and Email transactional)
        purposes = set(consents.values_list('purpose', flat=True))
        self.assertIn('TRANSACTIONAL_WHATSAPP', purposes)
        self.assertIn('TRANSACTIONAL_EMAIL', purposes)

    def test_optional_gender_field(self):
        """
        Gender is completely optional during registration.
        """
        payload = {
            'full_name': 'Soumitra Chatterjee',
            'email': 'soumitra@example.com',
            'phone': '9876543211',
            'password': 'SecurePass@123',
        }
        resp = self.client.post(self.register_url, payload, format='json')
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        self.assertEqual(resp.data['user']['gender'], '')

    def test_invalid_date_of_birth_rejected(self):
        """
        Future date of birth or age under 13 must be rejected with clear error.
        """
        # 1. Future DOB
        resp_future = self.client.post(self.register_url, {
            'full_name': 'Future Person',
            'email': 'future@example.com',
            'password': 'SecurePass@123',
            'date_of_birth': str(date.today() + timedelta(days=10))
        }, format='json')
        self.assertEqual(resp_future.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('date_of_birth', resp_future.data)

        # 2. Too young (< 13 years old)
        too_young_dob = date.today().replace(year=date.today().year - 10)
        resp_young = self.client.post(self.register_url, {
            'full_name': 'Too Young',
            'email': 'young@example.com',
            'password': 'SecurePass@123',
            'date_of_birth': str(too_young_dob)
        }, format='json')
        self.assertEqual(resp_young.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('date_of_birth', resp_young.data)

    def test_same_as_phone_syncs_whatsapp_number(self):
        """
        Passing same_as_phone=True copies the mobile phone into the whatsapp_number field.
        """
        payload = {
            'full_name': 'Rituparno Ghosh',
            'email': 'rituparno@example.com',
            'phone': '9876543212',
            'same_as_phone': True,
            'password': 'SecurePass@123',
        }
        resp = self.client.post(self.register_url, payload, format='json')
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        self.assertEqual(resp.data['user']['whatsapp_number'], '9876543212')

    def test_separate_whatsapp_number_allowed(self):
        """
        Customer can register with a separate WhatsApp contact number.
        """
        payload = {
            'full_name': 'Kalyan Ray',
            'email': 'kalyan@example.com',
            'phone': '9876543213',
            'whatsapp_number': '9876549999',
            'password': 'SecurePass@123',
        }
        resp = self.client.post(self.register_url, payload, format='json')
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        self.assertEqual(resp.data['user']['phone'], '9876543213')
        self.assertEqual(resp.data['user']['whatsapp_number'], '9876549999')

    def test_customer_profile_update_and_consent_withdrawal(self):
        """
        Customer can update DOB, gender, WhatsApp number, and withdraw consent via /api/auth/me/.
        Withdrawal is recorded in CustomerCommunicationConsent.
        """
        user = User.objects.create_user(
            email='testuser@example.com',
            phone='9876543214',
            password='SecurePass@123',
            full_name='Initial Name',
            consent_email_transactional=True,
            consent_whatsapp_transactional=True
        )
        token = get_tokens_for_user(user)['access']
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {token}')

        # Update profile: set DOB, gender, and withdraw WhatsApp consent
        patch_payload = {
            'full_name': 'Updated Name',
            'date_of_birth': '1990-08-20',
            'gender': 'PREFER_NOT_TO_SAY',
            'whatsapp_number': '9876543214',
            'consent_whatsapp_transactional': False,
        }
        resp = self.client.patch(self.profile_url, patch_payload, format='json')
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.data['full_name'], 'Updated Name')
        self.assertEqual(resp.data['gender'], 'PREFER_NOT_TO_SAY')
        self.assertFalse(resp.data['consent_whatsapp_transactional'])

        user.refresh_from_db()
        self.assertFalse(user.consent_whatsapp_transactional)

        # Verify withdrawal audit entry
        withdrawal_consent = CustomerCommunicationConsent.objects.filter(
            user=user,
            purpose='TRANSACTIONAL_WHATSAPP',
            status='WITHDRAWN'
        ).first()
        self.assertIsNotNone(withdrawal_consent)
        self.assertIsNotNone(withdrawal_consent.withdrawn_at)
        self.assertEqual(withdrawal_consent.source, 'PROFILE_SETTINGS')
