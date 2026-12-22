"""
Automated tests for mandatory Terms & Conditions acceptance during order placement.
Covers API bypass prevention, immutable versioned storage, policy update history
preservation, idempotent duplicate protection, and read-only admin visibility.
"""

from datetime import date
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from rest_framework.test import APIClient

from apps.orders.models import Order, OrderTermsAcceptance
from apps.orders.serializers import AdminOrderDeliveryUpdateSerializer, AdminOrderDetailSerializer
from apps.products.models import Poster
from apps.site_content.models import SiteContent, StoreSettings

User = get_user_model()


class TermsAcceptanceCheckoutTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            email='terms_buyer@example.com',
            phone='9876543210',
            password='StrongPassword!2026',
            full_name='Terms Buyer',
        )
        self.other_user = User.objects.create_user(
            email='other_buyer@example.com',
            phone='9876543211',
            password='StrongPassword!2026',
            full_name='Other Buyer',
        )
        store = StoreSettings.get_solo()
        store.default_shipping_charge = Decimal('69.00')
        store.free_shipping_threshold = Decimal('0.00')
        store.save()

        self.terms_block = SiteContent.objects.create(
            key='terms_and_conditions',
            title_en='Terms & Conditions',
            content_en='Version 1 official PeekPage terms.',
            is_published=True,
            effective_date=date(2026, 12, 22),
        )
        self.poster = Poster.objects.create(
            title='Terms Test Poster',
            base_price=Decimal('150.00'),
            stock=20,
            is_active=True,
            pricing_mode='SPECIAL',
        )
        self.client = APIClient()
        self.client.force_authenticate(self.user)

    def _base_payload(self, **overrides):
        data = {
            'full_name': 'Terms Buyer',
            'phone': '9876543210',
            'address': 'Grand Trunk Road, Rishra, West Bengal',
            'city': 'Rishra',
            'pincode': '712248',
            'coupon_code': '',
            'expected_total': '219.00',  # 150 + 69 flat shipping
            'items': [
                {
                    'poster_id': self.poster.id,
                    'size': 'A4',
                    'frame_type': 'None',
                    'mat_type': 'none',
                    'quantity': 1,
                }
            ],
        }
        data.update(overrides)
        return data

    def test_missing_terms_accepted_is_rejected(self):
        resp = self.client.post(
            '/api/orders/checkout/',
            self._base_payload(),
            format='json',
            HTTP_IDEMPOTENCY_KEY='terms-missing-0001',
        )
        self.assertEqual(resp.status_code, 400)
        self.assertIn('terms_accepted', resp.data)
        self.assertEqual(Order.objects.count(), 0)
        self.assertEqual(OrderTermsAcceptance.objects.count(), 0)
        self.poster.refresh_from_db()
        self.assertEqual(self.poster.stock, 20)

    def test_false_terms_accepted_is_rejected(self):
        resp = self.client.post(
            '/api/orders/checkout/',
            self._base_payload(terms_accepted=False),
            format='json',
            HTTP_IDEMPOTENCY_KEY='terms-false-0001',
        )
        self.assertEqual(resp.status_code, 400)
        self.assertIn('terms_accepted', resp.data)
        self.assertEqual(
            str(resp.data['terms_accepted'][0]),
            'Please read and accept the Terms & Conditions before placing your order.',
        )
        self.assertEqual(Order.objects.count(), 0)
        self.assertEqual(OrderTermsAcceptance.objects.count(), 0)

    def test_true_terms_accepted_creates_immutable_versioned_record(self):
        resp = self.client.post(
            '/api/orders/checkout/',
            self._base_payload(
                terms_accepted=True,
                # Attempted spoofed version & timestamp must be ignored
                policy_version='FAKE-VERSION',
                accepted_at='2000-01-01T00:00:00Z',
            ),
            format='json',
            HTTP_IDEMPOTENCY_KEY='terms-valid-0001',
        )
        self.assertEqual(resp.status_code, 201)
        order = Order.objects.get(pk=resp.data['id'])
        acceptance = order.terms_acceptance
        self.assertTrue(acceptance.accepted)
        self.assertEqual(acceptance.customer_id, self.user.id)
        self.assertTrue(acceptance.policy_version.startswith('TC-2026-12-22-'))
        self.assertNotEqual(acceptance.policy_version, 'FAKE-VERSION')
        self.assertEqual(acceptance.accepted_at.year, 2026)

        # Updating existing record must be blocked
        acceptance.policy_version = 'TAMPERED'
        with self.assertRaises(ValidationError):
            acceptance.save()
        acceptance.refresh_from_db()
        self.assertNotEqual(acceptance.policy_version, 'TAMPERED')

        # Verify response includes read-only terms_acceptance
        self.assertTrue(resp.data['terms_acceptance']['accepted'])
        self.assertEqual(resp.data['terms_acceptance']['policy_version'], acceptance.policy_version)

        # Duplicate idempotent submission does NOT create duplicate acceptance records
        replay = self.client.post(
            '/api/orders/checkout/',
            self._base_payload(
                terms_accepted=True,
                policy_version='FAKE-VERSION',
                accepted_at='2000-01-01T00:00:00Z',
            ),
            format='json',
            HTTP_IDEMPOTENCY_KEY='terms-valid-0001',
        )
        self.assertEqual(replay.status_code, 200)
        self.assertTrue(replay.data['idempotent_replay'])
        self.assertEqual(Order.objects.count(), 1)
        self.assertEqual(OrderTermsAcceptance.objects.count(), 1)

    def test_historical_acceptance_unchanged_after_policy_update(self):
        first = self.client.post(
            '/api/orders/checkout/',
            self._base_payload(terms_accepted=True),
            format='json',
            HTTP_IDEMPOTENCY_KEY='terms-history-0001',
        )
        self.assertEqual(first.status_code, 201)
        old_order = Order.objects.get(pk=first.data['id'])
        old_version = old_order.terms_acceptance.policy_version

        # Admin updates published Terms & Conditions
        self.terms_block.content_en = 'Version 2 updated PeekPage terms with new clauses.'
        self.terms_block.effective_date = date(2027, 1, 15)
        self.terms_block.save()

        second = self.client.post(
            '/api/orders/checkout/',
            self._base_payload(terms_accepted=True),
            format='json',
            HTTP_IDEMPOTENCY_KEY='terms-history-0002',
        )
        self.assertEqual(second.status_code, 201)
        new_order = Order.objects.get(pk=second.data['id'])
        new_version = new_order.terms_acceptance.policy_version

        self.assertNotEqual(old_version, new_version)
        self.assertTrue(new_version.startswith('TC-2027-01-15-'))
        # Reload first order acceptance — must remain untouched
        old_order.terms_acceptance.refresh_from_db()
        self.assertEqual(old_order.terms_acceptance.policy_version, old_version)
        self.assertEqual(old_order.terms_acceptance.policy_effective_date, date(2026, 12, 22))

    def test_admin_serializer_read_only_and_rejects_modification(self):
        resp = self.client.post(
            '/api/orders/checkout/',
            self._base_payload(terms_accepted=True),
            format='json',
            HTTP_IDEMPOTENCY_KEY='terms-admin-0001',
        )
        self.assertEqual(resp.status_code, 201)
        order = Order.objects.get(pk=resp.data['id'])

        detail = AdminOrderDetailSerializer(order).data
        self.assertTrue(detail['terms_acceptance']['accepted'])
        self.assertEqual(detail['terms_acceptance']['policy_version'], order.terms_acceptance.policy_version)

        # Admin cannot inject/override terms_accepted via fulfilment update serializer
        bad_update = AdminOrderDeliveryUpdateSerializer(
            data={
                'expected_updated_at': order.updated_at.isoformat(),
                'terms_accepted': False,
            }
        )
        self.assertFalse(bad_update.is_valid())
        self.assertIn('terms_accepted', bad_update.errors)
