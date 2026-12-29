"""
Orders App URL Routing
----------------------
Maps customer checkout, order history, and administrative fulfillment endpoints[cite: 1].
"""

from django.urls import path
from .views import (
    CheckoutPreviewView,
    CheckoutRecoveryView,
    CustomerOrderCreateView,
    CustomerOrderDetailView,
    CustomerOrderListView,
    CustomerOrderInvoiceView,
    CustomerOrderCancelView,
    AdminOrderListView,
    AdminOrderDetailView,
    AdminOrderUpdateDeliveryView,
)
from .dashboard_views import AdminDashboardStatsView
from .razorpay_views import customer_payment_detail, customer_payment_history

urlpatterns = [
    # -------------------------------------------------------------
    # Customer Storefront Routes[cite: 1]
    # -------------------------------------------------------------
    path('checkout/preview/', CheckoutPreviewView.as_view(), name='customer_checkout_preview'),
    path('checkout/recover/', CheckoutRecoveryView.as_view(), name='customer_checkout_recovery'),
    path('checkout/', CustomerOrderCreateView.as_view(), name='customer_checkout'),
    path('my-orders/', CustomerOrderListView.as_view(), name='customer_my_orders'),
    path('my-orders/<str:pk>/', CustomerOrderDetailView.as_view(), name='customer_order_detail'),
    path('my-orders/<str:pk>/invoice/', CustomerOrderInvoiceView.as_view(), name='customer_order_invoice'),
    path('my-orders/<str:pk>/cancel/', CustomerOrderCancelView.as_view(), name='customer_order_cancel'),
    path('payments/', customer_payment_history, name='customer_payment_history'),
    path('payments/<int:pk>/', customer_payment_detail, name='customer_payment_detail'),

    # -------------------------------------------------------------
    # Admin Management & Analytics Routes[cite: 1]
    # -------------------------------------------------------------
    path('admin/orders/', AdminOrderListView.as_view(), name='admin_orders_list'),
    path('admin/orders/<int:pk>/', AdminOrderDetailView.as_view(), name='admin_order_detail'),
    path('admin/orders/<int:pk>/delivery/', AdminOrderUpdateDeliveryView.as_view(), name='admin_order_delivery_patch'),
    path('admin/dashboard-stats/', AdminDashboardStatsView.as_view(), name='admin_dashboard_stats'),
]