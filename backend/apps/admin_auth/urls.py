"""
Admin Auth App URL Configuration
--------------------------------
Maps admin authentication endpoints under /api/admin-portal/
"""

from django.urls import path
from .views import (
    AdminAuditLogsView,
    AdminAuditLogsExportCsvView,
    AdminCaptchaChallengeView,
    AdminCsrfTokenView,
    AdminLoginView,
    AdminLogoutView,
    AdminSessionActivityView,
    AdminVerifyTokenView,
)
from .management_views import (
    AdminLoginHistoryView,
    AdminPermissionsView,
    AdminProfilePasswordView,
    AdminProfileView,
    AdminRoleDetailView,
    AdminRoleListCreateView,
)

urlpatterns = [
    path('csrf/', AdminCsrfTokenView.as_view(), name='admin_csrf_token'),
    path('captcha/', AdminCaptchaChallengeView.as_view(), name='admin_captcha'),
    path('login/', AdminLoginView.as_view(), name='admin_login'),

    # Verify session token: called by React admin panel on initial render
    path('verify/', AdminVerifyTokenView.as_view(), name='admin_verify_token'),
    path('session/activity/', AdminSessionActivityView.as_view(), name='admin_session_activity'),
    path('logout/', AdminLogoutView.as_view(), name='admin_logout'),
    path('profile/', AdminProfileView.as_view(), name='admin_profile'),
    path('profile/password/', AdminProfilePasswordView.as_view(), name='admin_profile_password'),
    path('login-history/', AdminLoginHistoryView.as_view(), name='admin_login_history'),
    path('permissions/', AdminPermissionsView.as_view(), name='admin_permissions'),
    path('roles/', AdminRoleListCreateView.as_view(), name='admin_role_list_create'),
    path('roles/<str:role_id>/', AdminRoleDetailView.as_view(), name='admin_role_detail'),

    # View security audit logs from MongoDB
    path('logs/export.csv', AdminAuditLogsExportCsvView.as_view(), name='admin_audit_logs_export_csv'),
    path('logs/', AdminAuditLogsView.as_view(), name='admin_audit_logs'),
]