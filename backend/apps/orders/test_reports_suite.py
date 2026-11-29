"""
Reports & Analytics Test Suite
------------------------------
Tests AdminReportDataView, AdminReportExportView (CSV, XLSX, PDF),
and distinction between Actual Verified Revenue and Profit Estimates.
"""

import io
import zipfile
from unittest.mock import Mock, patch
from django.test import SimpleTestCase
from django.utils import timezone
from rest_framework.test import APIRequestFactory

from apps.orders.report_views import AdminReportDataView, AdminReportExportView
from apps.orders.services.report_exports import (
    export_report_csv,
    export_report_xlsx,
    export_report_pdf,
)


class ReportViewsAndExportsTests(SimpleTestCase):
    def setUp(self):
        self.factory = APIRequestFactory()
        self.admin_user = {'username': 'superadmin', 'role': 'admin'}
        self.perm_patcher = patch(
            'apps.admin_auth.permissions.IsMongoDBAdminAuthenticated.has_permission',
            return_value=True,
        )
        self.perm_patcher.start()
        self.addCleanup(self.perm_patcher.stop)

        self.sample_report = {
            'report_type': 'profit',
            'title': 'Profit Estimates Report',
            'subtitle': 'Period: All Time · Currency: INR',
            'is_estimate': True,
            'disclaimer': 'PROFIT ESTIMATE ONLY (Not audited accounting profit).',
            'summary_cards': [
                {'label': 'Actual Net Revenue', 'value': '₹1000.00', 'note': 'Verified', 'tone': 'actual'},
                {'label': 'Est. Product COGS', 'value': '₹400.00', 'note': 'Costed', 'tone': 'estimate'},
                {'label': 'Est. Gross Profit', 'value': '₹600.00', 'note': 'Estimate', 'tone': 'estimate'},
            ],
            'columns': [
                {'key': 'sku', 'label': 'SKU', 'align': 'left'},
                {'key': 'title', 'label': 'Poster Title', 'align': 'left'},
                {'key': 'merchandise_value', 'label': 'Sales (₹)', 'align': 'right'},
                {'key': 'estimated_profit', 'label': 'Est. Profit (₹)', 'align': 'right'},
            ],
            'rows': [
                {
                    'sku': 'PST-001',
                    'title': 'Pather Panchali · পথের পাঁচালী',
                    'merchandise_value': '1000.00',
                    'estimated_profit': '600.00',
                }
            ],
            'metadata': {'currency': 'INR', 'total_rows': 1},
        }

    def test_report_data_view_rejects_invalid_type(self):
        request = self.factory.get('/api/admin-portal/reports/?type=unknown_report')
        request.admin_user = self.admin_user
        view = AdminReportDataView.as_view()
        response = view(request)
        self.assertEqual(response.status_code, 400)

    def test_report_data_view_rejects_invalid_date_range(self):
        today = timezone.localdate()
        future = today + timezone.timedelta(days=5)
        request = self.factory.get(
            f'/api/admin-portal/reports/?type=sales&start_date={today}&end_date={future}'
        )
        request.admin_user = self.admin_user
        view = AdminReportDataView.as_view()
        response = view(request)
        self.assertEqual(response.status_code, 400)

    def test_report_data_view_returns_profit_estimate_payload(self):
        with patch('apps.orders.report_views.build_report', return_value=self.sample_report):
            request = self.factory.get('/api/admin-portal/reports/?type=profit')
            request.admin_user = self.admin_user
            view = AdminReportDataView.as_view()
            response = view(request)
            self.assertEqual(response.status_code, 200)
            self.assertTrue(response.data['is_estimate'])
            self.assertIn('PROFIT ESTIMATE ONLY', response.data['disclaimer'])
            self.assertEqual(response.data['summary_cards'][0]['tone'], 'actual')
            self.assertEqual(response.data['summary_cards'][2]['tone'], 'estimate')

    def test_export_view_rejects_invalid_format(self):
        request = self.factory.get('/api/admin-portal/reports/export/?type=sales&format=docx')
        request.admin_user = self.admin_user
        view = AdminReportExportView.as_view()
        response = view(request)
        self.assertEqual(response.status_code, 400)

    def test_export_csv_output_utf8_bom_and_content(self):
        with patch('apps.orders.report_views.build_report', return_value=self.sample_report):
            request = self.factory.get('/api/admin-portal/reports/export/?type=profit&format=csv')
            request.admin_user = self.admin_user
            view = AdminReportExportView.as_view()
            response = view(request)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response['Content-Type'], 'text/csv; charset=utf-8')
            body = response.content.decode('utf-8')
            self.assertTrue(body.startswith('\ufeff'))
            self.assertIn('Profit Estimates Report', body)
            self.assertIn('পথের পাঁচালী', body)
            self.assertIn('600.00', body)

    def test_export_xlsx_output_valid_ooxml_zip(self):
        with patch('apps.orders.report_views.build_report', return_value=self.sample_report):
            request = self.factory.get('/api/admin-portal/reports/export/?type=profit&format=xlsx')
            request.admin_user = self.admin_user
            view = AdminReportExportView.as_view()
            response = view(request)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(
                response['Content-Type'],
                'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
            )
            with zipfile.ZipFile(io.BytesIO(response.content), 'r') as zf:
                names = zf.namelist()
                self.assertIn('[Content_Types].xml', names)
                self.assertIn('xl/worksheets/sheet1.xml', names)
                sheet_xml = zf.read('xl/worksheets/sheet1.xml').decode('utf-8')
                self.assertIn('PST-001', sheet_xml)
                self.assertIn('600.00', sheet_xml)

    def test_export_pdf_output_valid_pdf_header(self):
        with patch('apps.orders.report_views.build_report', return_value=self.sample_report):
            request = self.factory.get('/api/admin-portal/reports/export/?type=profit&format=pdf')
            request.admin_user = self.admin_user
            view = AdminReportExportView.as_view()
            response = view(request)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response['Content-Type'], 'application/pdf')
            self.assertTrue(response.content.startswith(b'%PDF-'))

    def test_direct_exporter_empty_rows_pdf(self):
        resp = export_report_pdf(
            report_type='sales',
            title='Empty Sales Report',
            subtitle='Period: Today',
            summary_items=[('Total Orders', '0')],
            columns=[('period', 'Period'), ('orders', 'Orders')],
            rows=[],
        )
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.content.startswith(b'%PDF-'))
