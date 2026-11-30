"""
Tests for Full-Page Activity Logs Endpoint, Filtering, Pagination, CSV Export, and Permissions
"""

from datetime import datetime, timedelta, timezone as dt_timezone
from unittest.mock import patch

import jwt
from django.conf import settings
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIRequestFactory

from apps.admin_auth.views import AdminAuditLogsExportCsvView, AdminAuditLogsView


class _FakeCursor:
    def __init__(self, docs):
        self._docs = list(docs)

    def sort(self, field, direction):
        reverse = direction == -1
        self._docs.sort(key=lambda d: d.get(field) or datetime.min.replace(tzinfo=dt_timezone.utc), reverse=reverse)
        return self

    def limit(self, n):
        self._docs = self._docs[:n]
        return self

    def __iter__(self):
        return iter(self._docs)


class _FakeCollection:
    def __init__(self, docs):
        self._docs = docs

    def find(self, query, projection=None):
        docs = self._docs
        if 'timestamp' in query:
            ts_q = query['timestamp']
            filtered = []
            for d in docs:
                ts = d.get('timestamp')
                if ts is None:
                    continue
                if '$gte' in ts_q and ts < ts_q['$gte']:
                    continue
                if '$lte' in ts_q and ts > ts_q['$lte']:
                    continue
                filtered.append(d)
            docs = filtered
        return _FakeCursor(docs)


class ActivityLogsTests(TestCase):
    def setUp(self):
        self.factory = APIRequestFactory()
        now = datetime(2026, 11, 29, 12, 0, 0, tzinfo=dt_timezone.utc)
        self.sample_docs = [
            {
                'admin': 'superadmin',
                'admin_id': 'adm-1',
                'action': 'CUSTOMER_DELETED',
                'customer_id': 42,
                'customer_email': 'cust42@example.com',
                'timestamp': now,
            },
            {
                'admin': 'orders_op',
                'admin_id': 'adm-2',
                'action': 'ORDER_DELETION_SCHEDULED',
                'order_id': 105,
                'previous_status': 'PROCESSING',
                'timestamp': now - timedelta(minutes=10),
            },
            {
                'admin': 'orders_op',
                'admin_id': 'adm-2',
                'action': 'ORDER_BULK_STATUS',
                'order_ids': [101, 102],
                'target_status': 'CONFIRMED',
                'ip_address': '192.168.1.50',
                'timestamp': now - timedelta(minutes=20),
            },
            {
                'admin': 'superadmin',
                'admin_id': 'adm-1',
                'action': 'STORE_SETTINGS_UPDATED',
                'updated_fields': ['invoice_prefix', 'tax_percentage'],
                'timestamp': now - timedelta(minutes=30),
            },
            {
                'admin': 'unknown_user',
                'action': 'ADMIN_LOGIN_FAILED',
                'ip': '203.0.113.10',
                'timestamp': now - timedelta(days=2),
            },
        ]
        self.fake_col = _FakeCollection(self.sample_docs)

    def test_pagination_filtering_and_non_fabrication(self):
        with patch('apps.admin_auth.views.get_admin_logs_collection', return_value=self.fake_col), \
             patch.object(AdminAuditLogsView, 'permission_classes', []):
            # Page 1, size 2
            req = self.factory.get('/api/admin-portal/logs/?page=1&page_size=2')
            resp = AdminAuditLogsView.as_view()(req)
            self.assertEqual(resp.status_code, 200)
            self.assertEqual(resp.data['count'], 5)
            self.assertEqual(resp.data['total_pages'], 3)
            self.assertEqual(len(resp.data['logs']), 2)
            first = resp.data['logs'][0]
            self.assertEqual(first['module'], 'Customers')
            self.assertEqual(first['record_id'], '42')
            self.assertEqual(first['ip_address'], '')  # Never fabricated
            self.assertIsNone(first['previous_value'])
            self.assertIn('IST', first['timestamp_ist'])

            # Filter by module=Orders and record_id=105
            req_orders = self.factory.get('/api/admin-portal/logs/?module=Orders&record_id=105')
            resp_orders = AdminAuditLogsView.as_view()(req_orders)
            self.assertEqual(resp_orders.data['count'], 1)
            self.assertEqual(resp_orders.data['logs'][0]['action'], 'ORDER_DELETION_SCHEDULED')

            # Filter by result=failure
            req_fail = self.factory.get('/api/admin-portal/logs/?result=failure')
            resp_fail = AdminAuditLogsView.as_view()(req_fail)
            self.assertEqual(resp_fail.data['count'], 1)
            self.assertEqual(resp_fail.data['logs'][0]['action'], 'ADMIN_LOGIN_FAILED')
            self.assertEqual(resp_fail.data['logs'][0]['ip_address'], '203.0.113.10')

            # Filter by admin=superadmin and module=Settings
            req_settings = self.factory.get('/api/admin-portal/logs/?admin=superadmin&module=Settings')
            resp_settings = AdminAuditLogsView.as_view()(req_settings)
            self.assertEqual(resp_settings.data['count'], 1)
            self.assertEqual(resp_settings.data['logs'][0]['new_value'], 'invoice_prefix, tax_percentage')

    def test_logs_are_read_only_and_csv_export_works(self):
        with patch('apps.admin_auth.views.get_admin_logs_collection', return_value=self.fake_col), \
             patch.object(AdminAuditLogsView, 'permission_classes', []), \
             patch.object(AdminAuditLogsExportCsvView, 'permission_classes', []):
            # Mutating methods rejected
            post_req = self.factory.post('/api/admin-portal/logs/', {}, format='json')
            del_req = self.factory.delete('/api/admin-portal/logs/')
            self.assertEqual(AdminAuditLogsView.as_view()(post_req).status_code, 405)
            self.assertEqual(AdminAuditLogsView.as_view()(del_req).status_code, 405)

            # CSV export with module filter
            csv_req = self.factory.get('/api/admin-portal/logs/export.csv?module=Customers')
            csv_resp = AdminAuditLogsExportCsvView.as_view()(csv_req)
            self.assertEqual(csv_resp.status_code, 200)
            self.assertIn('text/csv', csv_resp['Content-Type'])
            body = csv_resp.content.decode('utf-8')
            self.assertIn('CUSTOMER_DELETED', body)
            self.assertNotIn('ORDER_BULK_STATUS', body)

    def test_unauthorized_admin_cannot_view_or_export_logs(self):
        token = jwt.encode(
            {
                'username': 'product_admin',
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
        req = self.factory.get('/api/admin-portal/logs/')
        req.COOKIES['peekpage_admin_access'] = token
        with patch('apps.admin_auth.permissions.get_admin_collection') as mock_admin, \
             patch('apps.admin_auth.permissions.get_role', return_value={'id': 'product_manager', 'permissions': ['products']}):
            mock_admin.return_value.find_one.return_value = {
                '_id': 'a2', 'username': 'product_admin', 'role': 'admin', 'admin_role': 'product_manager', 'is_active': True, 'token_version': 1,
            }
            resp = AdminAuditLogsView.as_view()(req)
        self.assertEqual(resp.status_code, 403)
