"""
Admin Auth App URL Configuration
--------------------------------
Maps admin authentication endpoints under /api/admin-portal/
"""

from django.urls import path
from .views import AdminLoginView, AdminVerifyTokenView, AdminAuditLogsView

urlpatterns = [
    # Admin login: returns signed JWT
    path('login/', AdminLoginView.as_view(), name='admin_login'),

    # Verify session token: called by React admin panel on initial render
    path('verify/', AdminVerifyTokenView.as_view(), name='admin_verify_token'),

    # View security audit logs from MongoDB
    path('logs/', AdminAuditLogsView.as_view(), name='admin_audit_logs'),
]