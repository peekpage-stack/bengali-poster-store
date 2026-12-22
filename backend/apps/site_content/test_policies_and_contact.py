"""
Tests for PeekPage legal policy publishing, Contact Us persistence,
₹69 flat shipping calculation, StoreSettings exposure, and password security.
"""

from datetime import date
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from apps.accounts.serializers import AdminCustomerDetailSerializer, AdminCustomerListSerializer
from apps.orders.services.pricing import calculate_checkout
from apps.products.models import Poster
from apps.site_content.models import ContactInquiry, SiteContent, SocialMediaLink, StoreSettings

User = get_user_model()


class PoliciesAndContactTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.settings_obj = StoreSettings.get_solo()
        self.settings_obj.store_name = 'PeekPage'
        self.settings_obj.contact_email = 'peekpagewebsite@gmail.com'
        self.settings_obj.contact_phone = '+91 8697876239'
        self.settings_obj.whatsapp_number = 'https://wa.me/8697876239'
        self.settings_obj.store_address = 'Grand Trunk Road, Rishra 712248, West Bengal, India'
        self.settings_obj.business_hours = '24 hours a day, 7 days a week'
        self.settings_obj.gst_enabled = False
        self.settings_obj.gst_number = ''
        self.settings_obj.tax_percentage = Decimal('0.00')
        self.settings_obj.default_shipping_charge = Decimal('69.00')
        self.settings_obj.free_shipping_threshold = Decimal('0.00')
        self.settings_obj.estimated_delivery_days = 'Confirmed after order confirmation'
        self.settings_obj.save()

    def test_draft_content_is_hidden_from_public(self):
        SiteContent.objects.create(
            key='draft_policy',
            title_en='Draft Policy',
            content_en='Secret placeholder text',
            is_published=False,
        )
        SiteContent.objects.create(
            key='privacy_policy',
            title_en='Privacy Policy',
            content_en='Published privacy policy.',
            is_published=True,
            effective_date=date(2026, 12, 22),
        )

        list_resp = self.client.get('/api/site-content/')
        self.assertEqual(list_resp.status_code, 200)
        self.assertIn('privacy_policy', list_resp.data)
        self.assertNotIn('draft_policy', list_resp.data)
        self.assertEqual(list_resp.data['privacy_policy']['effective_date'], '2026-12-22')

        draft_resp = self.client.get('/api/site-content/draft_policy/')
        self.assertEqual(draft_resp.status_code, 404)

        pub_resp = self.client.get('/api/site-content/privacy_policy/')
        self.assertEqual(pub_resp.status_code, 200)
        self.assertEqual(pub_resp.data['title_en'], 'Privacy Policy')

    def test_public_settings_exposes_confirmed_non_secret_info(self):
        SocialMediaLink.objects.create(platform='instagram', url='https://www.instagram.com/peekpage_/', is_active=True)
        SocialMediaLink.objects.create(platform='whatsapp', url='https://wa.me/8697876239', is_active=True)

        resp = self.client.get('/api/site-content/settings/')
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data['store_name'], 'PeekPage')
        self.assertEqual(resp.data['contact_email'], 'peekpagewebsite@gmail.com')
        self.assertEqual(resp.data['default_shipping_charge'], '69.00')
        self.assertEqual(resp.data['free_shipping_threshold'], '0.00')
        self.assertFalse(resp.data['gst_enabled'])
        self.assertNotIn('smtp', str(resp.data).lower())
        self.assertNotIn('secret', str(resp.data).lower())
        self.assertNotIn('password', str(resp.data).lower())

        soc_resp = self.client.get('/api/site-content/social-links/')
        self.assertEqual(soc_resp.status_code, 200)
        platforms = {item['platform'] for item in soc_resp.data}
        self.assertEqual(platforms, {'instagram', 'whatsapp'})

    @patch('apps.site_content.public_views.send_mail')
    def test_contact_form_persists_to_database_and_validates(self, mock_send_mail):
        bad_resp = self.client.post('/api/site-content/contact/', {
            'name': 'Test User',
            'email': 'not-an-email',
            'message': 'Hello',
        }, format='json')
        self.assertEqual(bad_resp.status_code, 400)
        self.assertEqual(ContactInquiry.objects.count(), 0)

        # Honeypot check (uses backend BotProtectionService field name)
        bot_resp = self.client.post('/api/site-content/contact/', {
            'name': 'Bot',
            'email': 'bot@example.com',
            'message': 'Buy spam',
            'website_url': 'https://spam.example',
        }, format='json')
        self.assertEqual(bot_resp.status_code, 400)
        self.assertEqual(ContactInquiry.objects.count(), 0)

        ok_resp = self.client.post('/api/site-content/contact/', {
            'name': 'Arup Sen',
            'email': 'arup@example.com',
            'order_id': 'ORD-42',
            'subject': 'Order Enquiry',
            'message': 'When will my poster be confirmed?',
        }, format='json')
        self.assertEqual(ok_resp.status_code, 201)
        self.assertEqual(ContactInquiry.objects.count(), 1)
        inquiry = ContactInquiry.objects.first()
        self.assertEqual(inquiry.full_name, 'Arup Sen')
        self.assertEqual(inquiry.email, 'arup@example.com')
        self.assertEqual(inquiry.order_id, 'ORD-42')
        self.assertEqual(inquiry.status, 'NEW')
        mock_send_mail.assert_called_once()
        self.assertEqual(mock_send_mail.call_args.kwargs['recipient_list'], ['peekpagewebsite@gmail.com'])

    def test_flat_69_shipping_applies_regardless_of_subtotal(self):
        poster = Poster.objects.create(
            title='Shipping Test Poster',
            base_price=Decimal('500.00'),
            stock=10,
            is_active=True,
            pricing_mode='SPECIAL',
        )
        quote = calculate_checkout([{'poster_id': poster.id, 'size': 'A4', 'frame_type': 'None', 'mat_type': 'none', 'quantity': 2}])
        self.assertEqual(quote['shipping_charge'], Decimal('69.00'))
        self.assertEqual(quote['subtotal'], Decimal('1000.00'))
        self.assertEqual(quote['total_amount'], Decimal('1069.00'))

    def test_passwords_are_hashed_and_never_exposed(self):
        user = User.objects.create_user(
            email='secure_customer@example.com',
            phone='9876543210',
            password='StrongPassword!2026',
            full_name='Priya Das',
        )
        self.assertTrue(user.password.startswith('pbkdf2_sha256$'))
        self.assertNotEqual(user.password, 'StrongPassword!2026')
        self.assertTrue(user.check_password('StrongPassword!2026'))

        list_data = AdminCustomerListSerializer(user).data
        detail_data = AdminCustomerDetailSerializer(user).data
        self.assertNotIn('password', list_data)
        self.assertNotIn('password', detail_data)
        self.assertNotIn('pbkdf2_sha256', str(list_data))
        self.assertNotIn('pbkdf2_sha256', str(detail_data))

    def test_admin_content_and_inquiries_require_admin_auth(self):
        for url in (
            '/api/admin-portal/site-content/blocks/',
            '/api/admin-portal/site-content/inquiries/',
            '/api/admin-portal/settings/',
        ):
            resp = self.client.get(url)
            self.assertIn(resp.status_code, (401, 403), f'Expected auth rejection on {url}, got {resp.status_code}')
