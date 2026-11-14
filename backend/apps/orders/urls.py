"""
Orders App URL Routing
----------------------
Maps customer checkout, order history, and administrative fulfillment endpoints[cite: 1].
"""

from django.urls import path
from .views import (
    CustomerOrderCreateView,
    CustomerOrderListView,
    AdminOrderListView,
    AdminOrderUpdateDeliveryView,
)
from .dashboard_views import AdminDashboardStatsView

urlpatterns = [
    # -------------------------------------------------------------
    # Customer Storefront Routes[cite: 1]
    # -------------------------------------------------------------
    path('checkout/', CustomerOrderCreateView.as_view(), name='customer_checkout'),
    path('my-orders/', CustomerOrderListView.as_view(), name='customer_my_orders'),

    # -------------------------------------------------------------
    # Admin Management & Analytics Routes[cite: 1]
    # -------------------------------------------------------------
    path('admin/orders/', AdminOrderListView.as_view(), name='admin_orders_list'),
    path('admin/orders/<int:pk>/delivery/', AdminOrderUpdateDeliveryView.as_view(), name='admin_order_delivery_patch'),
    path('admin/dashboard-stats/', AdminDashboardStatsView.as_view(), name='admin_dashboard_stats'),
]