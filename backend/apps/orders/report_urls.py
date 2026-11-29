"""
Admin Portal Reports URL Configuration
--------------------------------------
Mounted at /api/admin-portal/reports/ in config/urls.py.
"""

from django.urls import path
from .report_views import AdminReportDataView, AdminReportExportView

urlpatterns = [
    path('', AdminReportDataView.as_view(), name='admin_portal_reports_data'),
    path('export/', AdminReportExportView.as_view(), name='admin_portal_reports_export'),
]
