"""
Promotions App URL Configuration
---------------------------------
Mounted at /api/admin-portal/coupons/
"""

from django.urls import path
from . import views

urlpatterns = [
    path('', views.CouponListView.as_view(), name='coupon-list'),
    path('<str:pk>/', views.CouponDetailView.as_view(), name='coupon-detail'),
    path('<str:pk>/toggle-active/', views.CouponToggleActiveView.as_view(), name='coupon-toggle-active'),
    path('<str:pk>/usages/', views.CouponUsageListView.as_view(), name='coupon-usages'),
]
