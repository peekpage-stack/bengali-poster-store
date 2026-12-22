"""
Phase 7 — Comprehensive Security Audit & Penetration Tests
---------------------------------------------------------
Verifies authentication, rate-limiting, IP spoofing resistance, JWT revocation
on ban/deletion, minor DOB tamper protection, mass-assignment rejection,
HTML/XSS escaping in invoices & packing slips, CSV formula injection protection,
MongoDB regex escaping, category thumbnail upload validation, and order
cancellation inventory restoration.
"""

import io
import json
import logging
from datetime import date, timedelta
from decimal import Decimal
from unittest.mock import Mock, patch

import bcrypt
from django.conf import settings
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from PIL import Image
from rest_framework import status
from rest_framework.test import APIClient

from apps.accounts.models import CustomerBanHistory, CustomerGuardian, User
from apps.accounts.security import CustomerLoginSecurityService
from apps.accounts.views import get_tokens_for_user
from apps.admin_auth.permissions import ADMIN_ACCESS_COOKIE_NAME
from apps.orders.models import Order, OrderItem
from apps.orders.services.documents import (
    get_invoice_data,
    get_packing_slip_data,
    render_invoice_html,
    render_packing_slip_html,
)
from apps.products.models import Poster
from apps.products.serializers import CategoryCreateUpdateSerializer
from utils.security_validation import sanitize_csv_cell, sanitize_text


class Phase7SecurityAuditTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()

    def tearDown(self):
        cache.clear()

    def test_xff_spoofing_ignored_when_proxy_not_trusted(self):
        """Spoofing X-Forwarded-For must NOT change resolved client IP when DJANGO_TRUST_PROXY_CLIENT_IP is False."""
        req = self.client.get('/').wsgi_request
        req.META['REMOTE_ADDR'] = '203.0.113.10'
        req.META['HTTP_X_FORWARDED_FOR'] = '1.2.3.4, 5.6.7.8'
        resolved = CustomerLoginSecurityService.get_client_ip(req)
        self.assertEqual(resolved, '203.0.113.10')

    def test_minor_cannot_tamper_date_of_birth_to_bypass_guardian_consent(self):
        """A minor (<18) must NOT be able to PATCH date_of_birth to an adult DOB via /api/auth/me/."""
        minor_dob = date.today() - timedelta(days=15 * 365)
        minor = User.objects.create_user(
            email='minor_tamper@example.com',
            phone='9811112222',
            password='StrongPassword@123',
            full_name='Minor Tamper',
            date_of_birth=minor_dob,
        )
        tokens = get_tokens_for_user(minor)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens['access']}")

        resp = self.client.patch(
            '/api/auth/me/',
            {'date_of_birth': '1990-01-01'},
            format='json',
        )
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('date_of_birth', resp.data)
        minor.refresh_from_db()
        self.assertEqual(minor.date_of_birth, minor_dob)

    def test_profile_update_rejects_mass_assignment_privileged_fields(self):
        """PATCH /api/auth/me/ must reject unexpected privileged fields (is_staff, is_superuser, is_active)."""
        user = User.objects.create_user(
            email='massassign@example.com',
            phone='9811113333',
            password='StrongPassword@123',
            full_name='Regular User',
        )
        tokens = get_tokens_for_user(user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens['access']}")

        resp = self.client.patch(
            '/api/auth/me/',
            {'full_name': 'Regular User', 'is_staff': True, 'is_superuser': True},
            format='json',
        )
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
        user.refresh_from_db()
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)

    def test_banned_customer_existing_jwt_immediately_rejected(self):
        """Existing access and refresh tokens must be rejected once a customer is banned."""
        user = User.objects.create_user(
            email='banned_jwt@example.com',
            phone='9811114444',
            password='StrongPassword@123',
            full_name='Banned Soon',
        )
        tokens = get_tokens_for_user(user)

        CustomerBanHistory.objects.create(
            user=user,
            ban_type='PERMANENT',
            reason='Chargeback abuse',
            banned_by='admin',
            banned_at=timezone.now(),
        )

        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens['access']}")
        me_resp = self.client.get('/api/auth/me/')
        self.assertEqual(me_resp.status_code, status.HTTP_401_UNAUTHORIZED)

        self.client.credentials()
        refresh_resp = self.client.post(
            reverse('token_refresh'),
            {'refresh': tokens['refresh']},
            format='json',
        )
        self.assertEqual(refresh_resp.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_admin_login_lockout_and_failed_audit_logging(self):
        """Repeated failed admin logins trigger lockout and write sanitized audit logs without passwords."""
        admin_doc = {
            '_id': 'adm-1',
            'username': 'sec-admin',
            'password': bcrypt.hashpw(b'RightAdminPass!2026', bcrypt.gensalt()).decode(),
            'role': 'admin',
            'admin_role': 'order_manager',
            'token_version': 0,
        }
        admin_col = Mock()
        admin_col.find_one.side_effect = lambda q: admin_doc if q.get('username') == 'sec-admin' else None
        audit_col = Mock()

        def _cap():
            from apps.admin_auth.captcha import CACHE_PREFIX
            r = self.client.get(reverse('admin_captcha'))
            cid = r.data['challenge_id']
            return cid, list(cache.get(f'{CACHE_PREFIX}{cid}')['answer_ids'])

        with patch('apps.admin_auth.views.get_admin_collection', return_value=admin_col), \
             patch('apps.admin_auth.views.get_admin_logs_collection', return_value=audit_col), \
             patch('apps.admin_auth.views.AdminLoginIPThrottle.allow_request', return_value=True), \
             patch('apps.admin_auth.views.AdminLoginSustainedThrottle.allow_request', return_value=True), \
             patch('apps.admin_auth.views.AdminLoginUsernameThrottle.allow_request', return_value=True), \
             patch('apps.admin_auth.views.AdminCaptchaIPThrottle.allow_request', return_value=True):
            for idx in range(4):
                cid, ans = _cap()
                resp = self.client.post(
                    reverse('admin_login'),
                    {'username': 'sec-admin', 'password': f'WrongPass!{idx}', 'captcha_id': cid, 'captcha_selection': ans},
                    format='json',
                )
                self.assertEqual(resp.status_code, status.HTTP_401_UNAUTHORIZED)

            # 5th failed attempt triggers lockout (429)
            cid5, ans5 = _cap()
            resp_5 = self.client.post(
                reverse('admin_login'),
                {'username': 'sec-admin', 'password': 'WrongPass!4', 'captcha_id': cid5, 'captcha_selection': ans5},
                format='json',
            )
            self.assertEqual(resp_5.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
            self.assertIn('Retry-After', resp_5)

            # Even correct password is blocked while locked out
            cid6, ans6 = _cap()
            resp_locked = self.client.post(
                reverse('admin_login'),
                {'username': 'sec-admin', 'password': 'RightAdminPass!2026', 'captcha_id': cid6, 'captcha_selection': ans6},
                format='json',
            )
            self.assertEqual(resp_locked.status_code, status.HTTP_429_TOO_MANY_REQUESTS)

        logged_docs = [call.args[0] for call in audit_col.insert_one.call_args_list]
        self.assertTrue(any(d.get('action') == 'ADMIN_LOGIN_FAILED' for d in logged_docs))
        self.assertTrue(any(d.get('action') == 'ADMIN_LOCKOUT_TRIGGERED' for d in logged_docs))
        for doc in logged_docs:
            self.assertNotIn('password', doc)
            self.assertNotIn('WrongPass', json.dumps(doc, default=str))

    def test_guardian_order_notification_never_logs_pii(self):
        """Guardian notification logs must NOT expose guardian email or phone PII."""
        minor_dob = date.today() - timedelta(days=15 * 365 + 10)
        minor = User.objects.create_user(
            email='minor_log@example.com',
            phone='9811115555',
            password='StrongPassword@123',
            full_name='Minor Log Check',
            date_of_birth=minor_dob,
        )
        CustomerGuardian.objects.create(
            user=minor,
            guardian_name='Guardian Name',
            guardian_email='guardian_log@example.com',
            guardian_phone='9811115556',
            relationship='MOTHER',
            notify_order_placed=True,
        )
        poster = Poster.objects.create(title='Log Poster', base_price=Decimal('100.00'), stock=5)
        order = Order.objects.create(
            user=minor,
            full_name='Minor Log Check',
            phone='9811115555',
            address='12 Street',
            city='Kolkata',
            pincode='700073',
            total_amount=Decimal('100.00'),
        )
        from apps.accounts.guardian_service import GuardianNotificationService

        with self.assertLogs('apps.accounts.guardian_service', level='INFO') as cm:
            GuardianNotificationService.send_order_placed_notification(order)

        combined_logs = '\n'.join(cm.output)
        self.assertNotIn('guardian_log@example.com', combined_logs)
        self.assertNotIn('9811115556', combined_logs)

    def test_invoice_and_packing_slip_escape_stored_xss_payloads(self):
        """HTML invoices and packing slips must HTML-escape all user/admin fields to defeat Stored XSS."""
        user = User.objects.create_user(
            email='xss@example.com',
            phone='9811116666',
            password='StrongPassword@123',
            full_name='<img src=x onerror=alert(1)>',
        )
        poster = Poster.objects.create(
            title='Safe Poster <script>alert(9)</script>',
            description='Art print',
            base_price=Decimal('399.00'),
            stock=10,
        )
        order = Order.objects.create(
            user=user,
            full_name='<script>alert("xss")</script>',
            phone='9811116666',
            address='<img src=x onerror=alert(2)>',
            city='Kolkata<svg onload=alert(3)>',
            pincode='700073',
            total_amount=Decimal('399.00'),
            courier_name='<b onmouseover=alert(4)>Courier</b>',
            tracking_number='<script>evil()</script>',
            delivery_notes='<iframe src="javascript:alert(5)">',
            internal_notes='<img src=x onerror=alert(6)>',
        )
        OrderItem.objects.create(
            order=order,
            poster=poster,
            poster_title=poster.title,
            price=Decimal('399.00'),
            quantity=1,
        )

        invoice_html = render_invoice_html(get_invoice_data(order))
        slip_html = render_packing_slip_html(get_packing_slip_data(order))

        for rendered in (invoice_html, slip_html):
            self.assertNotIn('<script>alert("xss")</script>', rendered)
            self.assertNotIn('<img src=x onerror=', rendered)
            self.assertNotIn('<svg onload=', rendered)
            self.assertNotIn('<iframe src=', rendered)
            self.assertIn('&lt;script&gt;', rendered)

    def test_sanitize_text_defeats_nested_script_tags(self):
        """Nested script payloads like <<script>script>alert(1) must not reassemble <script>."""
        cleaned = sanitize_text('<<script>script>alert(1)<</script>/script>')
        self.assertNotIn('<script>', cleaned.lower())

    def test_csv_formula_injection_neutralized(self):
        """Spreadsheet formula prefixes (=, +, -, @, tab, CR) must be neutralized in CSV exports."""
        for payload in ('=CMD|"/C calc"!A0', '+SUM(A1:A2)', '-1+1', '@SUM(1+1)', '\t=1+1', '\r=1+1'):
            safe = sanitize_csv_cell(payload)
            self.assertTrue(safe.startswith("'"), f"Payload not quoted: {payload} -> {safe}")
        self.assertEqual(sanitize_csv_cell(42), 42)
        self.assertEqual(sanitize_csv_cell('Normal Name'), 'Normal Name')

    def test_mongodb_admin_user_search_escapes_regex_injection(self):
        """AdminUserListCreateView must escape regex metacharacters passed in ?username=."""
        admin_col = Mock()
        cursor = Mock()
        cursor.sort.return_value = cursor
        cursor.skip.return_value = cursor
        cursor.limit.return_value = []
        admin_col.count_documents.return_value = 0
        admin_col.find.return_value = cursor

        with patch('apps.admin_auth.admin_user_views.get_admin_collection', return_value=admin_col), \
             patch('apps.admin_auth.permissions.get_admin_collection', return_value=admin_col), \
             patch('apps.admin_auth.admin_user_views.IsMongoDBAdminAuthenticated.has_permission', return_value=True):
            resp = self.client.get('/api/admin-portal/admin-users/', {'username': '(a+)+$'})

        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        query_used = admin_col.find.call_args.args[0]
        self.assertEqual(query_used['username']['$regex'], r'\(a\+\)\+\$')

    def test_category_thumbnail_rejects_malicious_fake_image(self):
        """CategoryCreateUpdateSerializer must reject fake image payloads (e.g. HTML/JS disguised as .jpg)."""
        fake_image = SimpleUploadedFile(
            '../../evil.jpg',
            b'<script>alert(1)</script>',
            content_type='image/jpeg',
        )
        serializer = CategoryCreateUpdateSerializer(data={
            'name_en': 'Test Cat',
            'thumbnail': fake_image,
        })
        self.assertFalse(serializer.is_valid())
        self.assertIn('thumbnail', serializer.errors)

        # Valid image succeeds and gets a UUID filename
        buf = io.BytesIO()
        Image.new('RGB', (10, 10), color='red').save(buf, format='PNG')
        valid_image = SimpleUploadedFile('../../../avatar.png', buf.getvalue(), content_type='image/png')
        valid_ser = CategoryCreateUpdateSerializer(data={
            'name_en': 'Valid Cat',
            'thumbnail': valid_image,
        })
        self.assertTrue(valid_ser.is_valid(), valid_ser.errors)
        self.assertNotIn('..', valid_ser.validated_data['thumbnail'].name)
        self.assertTrue(valid_ser.validated_data['thumbnail'].name.endswith('.png'))

    def test_customer_order_cancel_validates_reason_and_restores_stock(self):
        """CustomerOrderCancelView rejects non-string reason safely and restores inventory."""
        user = User.objects.create_user(
            email='cancelstock@example.com',
            phone='9811117777',
            password='StrongPassword@123',
            full_name='Cancel Stock User',
        )
        poster = Poster.objects.create(
            title='Cancel Test Poster',
            description='Test',
            base_price=Decimal('250.00'),
            stock=7,
        )
        order = Order.objects.create(
            user=user,
            full_name='Cancel Stock User',
            phone='9811117777',
            address='12 College Street',
            city='Kolkata',
            pincode='700073',
            total_amount=Decimal('500.00'),
            status='PROCESSING',
            inventory_deducted=True,
            inventory_restored=False,
        )
        OrderItem.objects.create(
            order=order,
            poster=poster,
            poster_title=poster.title,
            price=Decimal('250.00'),
            quantity=3,
        )

        tokens = get_tokens_for_user(user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens['access']}")

        # Malformed non-string reason must return 400 (never 500 AttributeError)
        bad_resp = self.client.post(
            reverse('customer_order_cancel', kwargs={'pk': order.id}),
            {'reason': ['bad', 'list']},
            format='json',
        )
        self.assertEqual(bad_resp.status_code, status.HTTP_400_BAD_REQUEST)

        # Valid cancel restores stock (7 + 3 = 10)
        ok_resp = self.client.post(
            reverse('customer_order_cancel', kwargs={'pk': order.id}),
            {'reason': 'Ordered wrong size'},
            format='json',
        )
        self.assertEqual(ok_resp.status_code, status.HTTP_200_OK)
        poster.refresh_from_db()
        order.refresh_from_db()
        self.assertEqual(poster.stock, 10)
        self.assertTrue(order.inventory_restored)
        self.assertEqual(order.status, 'CANCELLED')

    def test_contact_form_rejects_malformed_types_and_invalid_email(self):
        """PublicContactFormView handles non-string types and invalid emails with 400 instead of 500."""
        bad_type = self.client.post(
            reverse('public_contact_form'),
            {'name': ['xss'], 'email': 'a@b.com', 'message': 'hi'},
            format='json',
        )
        self.assertEqual(bad_type.status_code, status.HTTP_400_BAD_REQUEST)

        bad_email = self.client.post(
            reverse('public_contact_form'),
            {'name': 'User', 'email': 'not-an-email', 'message': 'Hello there'},
            format='json',
        )
        self.assertEqual(bad_email.status_code, status.HTTP_400_BAD_REQUEST)

    def test_default_drf_permission_is_authenticated(self):
        """DRF DEFAULT_PERMISSION_CLASSES must fail-closed (IsAuthenticated)."""
        self.assertIn(
            'rest_framework.permissions.IsAuthenticated',
            settings.REST_FRAMEWORK.get('DEFAULT_PERMISSION_CLASSES', ()),
        )
