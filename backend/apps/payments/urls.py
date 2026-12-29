"""
Payments App URL Configuration
-------------------------------
Mounted at /api/admin-portal/payments/ and /api/admin-portal/refunds/
"""

from django.urls import path
from . import views
from . import monitoring_views

urlpatterns = [
    # Dashboard stats & monitoring overview
    path('dashboard/', views.PaymentDashboardStatsView.as_view(), name='payment-dashboard'),
    path('stats/', views.PaymentDashboardStatsView.as_view(), name='payment-stats'),
    path('monitoring/', monitoring_views.PaymentMonitoringOverviewView.as_view(), name='payment-monitoring'),
    path('webhooks/', monitoring_views.WebhookEventListView.as_view(), name='payment-webhook-list'),
    path('webhooks/<int:pk>/retry/', monitoring_views.WebhookEventRetryView.as_view(), name='payment-webhook-retry'),
    path('disputes/', monitoring_views.PaymentDisputeListView.as_view(), name='payment-dispute-list'),
    path('disputes/<int:pk>/', monitoring_views.PaymentDisputeUpdateView.as_view(), name='payment-dispute-update'),
    path('security-alerts/', monitoring_views.PaymentSecurityAlertListView.as_view(), name='payment-security-alert-list'),
    path('security-alerts/<int:pk>/', monitoring_views.PaymentSecurityAlertUpdateView.as_view(), name='payment-security-alert-update'),
    path('gateway-health/', monitoring_views.PaymentGatewayHealthView.as_view(), name='payment-gateway-health'),
    path('reconcile/', monitoring_views.PaymentReconciliationView.as_view(), name='payment-reconcile'),

    # Payment transactions
    path('', views.PaymentListView.as_view(), name='payment-list'),
    path('export/', views.PaymentExportCsvView.as_view(), name='payment-export'),
    path('refresh-status/', views.PaymentRefreshStatusView.as_view(), name='payment-refresh-status'),
    path('cod/mark-collected/', views.CodMarkCollectedView.as_view(), name='payment-cod-collected'),
    path('<int:pk>/', views.PaymentDetailView.as_view(), name='payment-detail'),
    path('<int:pk>/verify/', views.PaymentVerifyView.as_view(), name='payment-verify'),
    path('<int:pk>/refund/', views.PaymentInitiateRefundView.as_view(), name='payment-initiate-refund'),

    # Refunds management
    path('refunds/', views.RefundRequestListView.as_view(), name='refund-list'),
    path('refunds/<int:pk>/approve/', views.RefundApproveView.as_view(), name='refund-approve'),
    path('refunds/<int:pk>/reject/', views.RefundRejectView.as_view(), name='refund-reject'),
    path('<int:pk>/approve/', views.RefundApproveView.as_view(), name='refund-direct-approve'),
    path('<int:pk>/reject/', views.RefundRejectView.as_view(), name='refund-direct-reject'),
]
