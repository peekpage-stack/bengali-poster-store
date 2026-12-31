from decimal import Decimal
from io import BytesIO
from unittest.mock import Mock, patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from PIL import Image
from rest_framework.test import APIClient, APIRequestFactory, force_authenticate

from apps.accounts.models import User
from apps.orders.models import Order
from apps.orders.services.pricing import calculate_checkout
from apps.products.models import Poster, PosterSizePricing
from apps.site_content.models import SiteContent, StoreSettings
from apps.site_content.shipping import (
    calculate_shipping,
    invalidate_shipping_cache,
    replace_shipping_placeholders,
)
from apps.site_content.views import StoreSettingsAdminView


def _make_img(name='p.png'):
    buf = BytesIO()
    Image.new('RGB', (20, 26), color=(194, 101, 42)).save(buf, format='PNG')
    return SimpleUploadedFile(name, buf.getvalue(), content_type='image/png')


class CentralizedDeliveryChargeTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.factory = APIRequestFactory()
        self.user = User.objects.create_user(
            email='shipbuyer@example.com',
            phone='9876543210',
            password='StrongPassword!123',
        )
        self.store = StoreSettings.get_solo()
        self.store.default_shipping_charge = Decimal('69.00')
        self.store.free_shipping_threshold = Decimal('499.00')
        self.store.free_shipping_enabled = True
        self.store.shipping_is_active = True
        self.store.save()

        self.poster = Poster.objects.create(
            title='Shipping Test Poster',
            category='Classic Cinema',
            base_price=Decimal('199.00'),
            stock=20,
            image=_make_img(),
            is_active=True,
        )
        PosterSizePricing.objects.create(
            poster=self.poster,
            size='A4',
            base_price=Decimal('199.00'),
            is_enabled=True,
        )
        SiteContent.objects.create(
            key='custom_shipping_page',
            title_en='Shipping {{DELIVERY_CHARGE}}',
            content_en='Standard delivery charge: {{DELIVERY_CHARGE}}. Free above: {{FREE_SHIPPING_THRESHOLD}}. {{SHIPPING_INFORMATION}}',
            is_published=True,
        )

    def _update_shipping_via_admin(self, **fields):
        req = self.factory.patch('/api/admin-portal/settings/', fields, format='json')
        req.admin_user = {'_id': 'adm-1', 'username': 'shipping-admin', 'role': 'superadmin'}
        audit_col = Mock()
        with patch.object(StoreSettingsAdminView, 'permission_classes', []), \
             patch('apps.admin_auth.mongo.get_admin_logs_collection', return_value=audit_col):
            resp = StoreSettingsAdminView.as_view()(req)
        return resp, audit_col

    def test_centralized_updates_69_to_79_to_49_reflect_everywhere(self):
        # Initial ₹69
        r1 = self.client.get('/api/site-content/settings/')
        self.assertEqual(r1.status_code, 200)
        self.assertEqual(r1.data['default_shipping_charge'], '69.00')
        self.assertIn('₹69', r1.data['shipping_information'])

        # Update to ₹79
        upd1, audit1 = self._update_shipping_via_admin(default_shipping_charge='79.00')
        self.assertEqual(upd1.status_code, 200)
        audit_doc = audit1.insert_one.call_args.args[0]
        self.assertEqual(audit_doc['action'], 'STORE_SETTINGS_UPDATED')
        self.assertEqual(audit_doc['shipping_changes']['default_shipping_charge'], {'previous': '69.00', 'new': '79.00'})

        r2 = self.client.get('/api/site-content/settings/')
        self.assertEqual(r2.data['default_shipping_charge'], '79.00')
        self.assertIn('₹79', r2.data['shipping_information'])
        page2 = self.client.get('/api/site-content/custom_shipping_page/')
        self.assertIn('₹79', page2.data['content_en'])
        self.assertEqual(page2.data['title_en'], 'Shipping ₹79')
        llms2 = self.client.get('/llms.txt')
        self.assertIn('₹79', llms2.content.decode('utf-8'))

        # Update to ₹49
        upd2, _ = self._update_shipping_via_admin(default_shipping_charge='49.00')
        self.assertEqual(upd2.status_code, 200)
        r3 = self.client.get('/api/site-content/settings/')
        self.assertEqual(r3.data['default_shipping_charge'], '49.00')
        page3 = self.client.get('/api/site-content/custom_shipping_page/')
        self.assertIn('₹49', page3.data['content_en'])
        self.assertIn('₹499', page3.data['content_en'])

    def test_free_shipping_toggle_and_active_toggle(self):
        # Threshold applies when enabled
        res_free = calculate_shipping(Decimal('500.00'))
        self.assertEqual(res_free['shipping_charge'], Decimal('0.00'))
        self.assertEqual(res_free['rule'], 'FREE_SHIPPING_THRESHOLD')

        # Disable free shipping threshold
        self._update_shipping_via_admin(free_shipping_enabled=False)
        res_paid = calculate_shipping(Decimal('500.00'))
        self.assertEqual(res_paid['shipping_charge'], Decimal('69.00'))
        self.assertEqual(res_paid['rule'], 'FLAT_RATE')

        # Disable shipping entirely
        self._update_shipping_via_admin(shipping_is_active=False)
        res_off = calculate_shipping(Decimal('100.00'))
        self.assertEqual(res_off['shipping_charge'], Decimal('0.00'))
        self.assertEqual(res_off['rule'], 'SHIPPING_DISABLED')

    def test_historical_order_snapshot_protected_after_shipping_changes(self):
        quote1 = calculate_checkout(
            [{'poster_id': self.poster.id, 'size': 'A4', 'quantity': 1, 'is_framed': False}],
        )
        self.assertEqual(quote1['shipping_charge'], Decimal('69.00'))
        self.assertEqual(quote1['shipping_rule'], 'FLAT_RATE')

        order = Order.objects.create(
            user=self.user,
            full_name='Buyer',
            phone='9876543210',
            address='1 Test Road',
            city='Kolkata',
            pincode='700001',
            total_amount=quote1['total_amount'],
            shipping_charge=quote1['shipping_charge'],
            shipping_rule=quote1['shipping_rule'],
            payment_method='COD',
        )

        # Change shipping twice after order confirmation
        self._update_shipping_via_admin(default_shipping_charge='79.00')
        self._update_shipping_via_admin(default_shipping_charge='129.00')

        order.refresh_from_db()
        self.assertEqual(order.shipping_charge, Decimal('69.00'))
        self.assertEqual(order.shipping_rule, 'FLAT_RATE')
        self.assertEqual(order.total_amount, quote1['total_amount'])

        # New orders immediately use ₹129
        quote2 = calculate_checkout(
            [{'poster_id': self.poster.id, 'size': 'A4', 'quantity': 1, 'is_framed': False}],
        )
        self.assertEqual(quote2['shipping_charge'], Decimal('129.00'))

    def test_frontend_shipping_manipulation_ignored_server_side(self):
        self._update_shipping_via_admin(default_shipping_charge='79.00')
        self.client.force_authenticate(user=self.user)
        resp = self.client.post(
            '/api/orders/checkout/preview/',
            {
                'items': [{'poster_id': self.poster.id, 'size': 'A4', 'quantity': 1, 'is_framed': False}],
                'shipping_charge': '0.00',  # manipulated client value
                'total_amount': '1.00',
            },
            format='json',
        )
        # Endpoint either rejects spoofed fields (400) or calculates authoritative ₹79.00
        if resp.status_code == 200:
            self.assertEqual(resp.data['shipping_charge'], '79.00')
        else:
            self.assertEqual(resp.status_code, 400)

    def test_placeholders_escape_html_and_never_inject_script(self):
        self.store.currency_symbol = '<script>x</script>'
        self.store.default_shipping_charge = Decimal('79.00')
        invalidate_shipping_cache()
        rendered = replace_shipping_placeholders('Fee: {{DELIVERY_CHARGE}}', cfg={
            'default_shipping_charge': Decimal('79.00'),
            'free_shipping_threshold': Decimal('0.00'),
            'free_shipping_enabled': False,
            'shipping_is_active': True,
            'currency_symbol': '<script>',
        }, escape_html=True)
        self.assertNotIn('<script>', rendered)
        self.assertIn('&lt;script&gt;', rendered)
