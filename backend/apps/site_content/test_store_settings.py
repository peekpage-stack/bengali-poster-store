"""
Tests for Database-Backed Store Settings & Integration with Pricing / Invoices
"""

from datetime import timedelta
from decimal import Decimal
from unittest.mock import Mock, patch

import jwt
from django.conf import settings
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIRequestFactory

from apps.accounts.models import User
from apps.orders.models import Order, OrderItem
from apps.orders.services.documents import get_invoice_data
from apps.orders.services.pricing import calculate_checkout
from apps.products.models import Poster
from apps.site_content.models import StoreSettings
from apps.site_content.views import StoreSettingsAdminView


class StoreSettingsTests(TestCase):
    def setUp(self):
        self.factory = APIRequestFactory()
        self.admin_user = {'_id': 'admin-1', 'username': 'superadmin', 'role': 'superadmin'}
        self.admin_role = {'id': 'super_admin', 'permissions': ['admin_users']}

    def _attach_admin(self, req):
        req.admin_user = self.admin_user
        req.admin_role = self.admin_role
        return req

    def test_get_and_update_store_settings_persists_across_refresh(self):
        get_req = self._attach_admin(self.factory.get('/api/admin-portal/settings/'))
        with patch.object(StoreSettingsAdminView, 'permission_classes', []):
            get_resp = StoreSettingsAdminView.as_view()(get_req)

        self.assertEqual(get_resp.status_code, 200)
        self.assertEqual(get_resp.data['currency_code'], 'INR')
        self.assertEqual(get_resp.data['timezone_name'], 'Asia/Kolkata')
        for secret_key in ('password', 'secret', 'api_key', 'smtp_password'):
            self.assertNotIn(secret_key, get_resp.data)

        update_payload = {
            **get_resp.data,
            'store_name': 'Bangla Canvas Studio',
            'contact_email': 'hello@banglacanvas.in',
            'gst_enabled': True,
            'gst_number': '19AABCB1234F1Z2',
            'tax_percentage': '12.00',
            'default_shipping_charge': '60.00',
            'free_shipping_threshold': '499.00',
            'invoice_prefix': 'BCS-',
            'cod_enabled': False,
        }
        put_req = self._attach_admin(self.factory.put('/api/admin-portal/settings/', update_payload, format='json'))
        with patch.object(StoreSettingsAdminView, 'permission_classes', []), \
             patch('apps.admin_auth.mongo.get_admin_logs_collection') as mock_mongo:
            mock_insert = Mock()
            mock_mongo.return_value.insert_one = mock_insert
            put_resp = StoreSettingsAdminView.as_view()(put_req)

        self.assertEqual(put_resp.status_code, 200)
        self.assertTrue(mock_insert.called)
        self.assertEqual(mock_insert.call_args[0][0]['action'], 'STORE_SETTINGS_UPDATED')

        # Simulate refresh by calling GET again
        refresh_req = self._attach_admin(self.factory.get('/api/admin-portal/settings/'))
        with patch.object(StoreSettingsAdminView, 'permission_classes', []):
            refresh_resp = StoreSettingsAdminView.as_view()(refresh_req)
        self.assertEqual(refresh_resp.status_code, 200)
        self.assertEqual(refresh_resp.data['store_name'], 'Bangla Canvas Studio')
        self.assertEqual(refresh_resp.data['invoice_prefix'], 'BCS-')
        self.assertEqual(refresh_resp.data['default_shipping_charge'], '60.00')
        self.assertEqual(refresh_resp.data['free_shipping_threshold'], '499.00')
        self.assertFalse(refresh_resp.data['cod_enabled'])

    def test_validation_rejects_invalid_store_settings(self):
        invalid_req = self._attach_admin(self.factory.patch(
            '/api/admin-portal/settings/',
            {
                'gst_enabled': True,
                'gst_number': '',
                'tax_percentage': '150.00',
                'default_shipping_charge': '-10.00',
                'timezone_name': 'Invalid/Zone',
            },
            format='json',
        ))
        with patch.object(StoreSettingsAdminView, 'permission_classes', []):
            resp = StoreSettingsAdminView.as_view()(invalid_req)

        self.assertEqual(resp.status_code, 400)
        self.assertIn('tax_percentage', resp.data)
        self.assertIn('default_shipping_charge', resp.data)
        self.assertIn('timezone_name', resp.data)

    def test_unauthorized_admin_cannot_access_store_settings(self):
        token = jwt.encode(
            {
                'username': 'order_admin',
                'role': 'admin',
                'token_type': 'admin_access',
                'token_version': 1,
                'iss': 'peekpage-admin-auth',
                'aud': 'peekpage-admin-api',
                'exp': timezone.now() + timedelta(minutes=10),
                'iat': timezone.now(),
            },
            settings.ADMIN_JWT_SIGNING_KEY,
            algorithm='HS256',
        )
        req = self.factory.get('/api/admin-portal/settings/')
        req.COOKIES['peekpage_admin_access'] = token
        with patch('apps.admin_auth.permissions.get_admin_collection') as mock_admin, \
             patch('apps.admin_auth.permissions.get_role', return_value={'id': 'order_manager', 'permissions': ['orders']}):
            mock_admin.return_value.find_one.return_value = {
                '_id': 'a2', 'username': 'order_admin', 'role': 'admin', 'admin_role': 'order_manager', 'is_active': True, 'token_version': 1,
            }
            resp = StoreSettingsAdminView.as_view()(req)
        self.assertEqual(resp.status_code, 403)

    def test_pricing_and_invoice_use_database_store_settings(self):
        cfg = StoreSettings.get_solo()
        cfg.store_name = 'Custom Kolkata Press'
        cfg.invoice_prefix = 'CKP-'
        cfg.default_shipping_charge = Decimal('75.00')
        cfg.free_shipping_threshold = Decimal('500.00')
        cfg.save()

        poster = Poster.objects.create(
            title='Test Print', description='Desc', base_price=Decimal('350.00'), stock=10, category='Art',
        )
        pricing = calculate_checkout([{'poster_id': poster.id, 'quantity': 1, 'size': 'A4', 'frame_type': 'None'}])
        self.assertEqual(pricing['shipping_charge'], Decimal('75.00'))

        customer = User.objects.create_user(email='inv@example.com', phone='9300000001', full_name='Inv User', password='pass')
        order = Order.objects.create(
            user=customer, full_name='Inv User', phone='9300000001', address='123 St',
            city='Kolkata', pincode='700001', total_amount=Decimal('425.00'), shipping_charge=Decimal('75.00'),
        )
        OrderItem.objects.create(order=order, poster=poster, price=Decimal('350.00'), quantity=1)
        invoice = get_invoice_data(order)
        self.assertTrue(invoice['invoice_number'].startswith('CKP-'))
        self.assertEqual(invoice['seller']['name'], 'Custom Kolkata Press')
