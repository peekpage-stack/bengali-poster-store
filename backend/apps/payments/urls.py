"""
Payments App URL Configuration
-------------------------------
Mounted at /api/admin-portal/payments/ and /api/admin-portal/refunds/
"""

from django.urls import path
from . import views

urlpatterns = [
    # Dashboard stats
    path('dashboard/', views.PaymentDashboardStatsView.as_view(), name='payment-dashboard'),
    path('stats/', views.PaymentDashboardStatsView.as_view(), name='payment-stats'),

    # Payment transactions
    path('', views.PaymentListView.as_view(), name='payment-list'),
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
