"""
Customer Admin URL Configuration
------------------------------
Maps admin customer management endpoints under /api/admin-portal/customers/
"""

from django.urls import path
from .admin_views import (
    CustomerListCreateView,
    CustomerDetailView,
    CustomerAddressDeleteView,
    CustomerRestoreView,
    CustomerBanCreateView,
    CustomerUnbanDirectView,
    CustomerExportCsvView,
    CustomerBulkActionView,
)

urlpatterns = [
    # Admin Portal - Customer Management
    path('', CustomerListCreateView.as_view(), name='admin_customer_list'),
    path('bulk-action/', CustomerBulkActionView.as_view(), name='admin_customer_bulk_action'),
    path('export.csv', CustomerExportCsvView.as_view(), name='admin_customer_export_csv'),
    path('ban/', CustomerBanCreateView.as_view(), name='admin_customer_ban'),
    path('ban/<int:pk>/', CustomerBanCreateView.as_view(), name='admin_customer_unban_by_ban_id'),
    path('<int:pk>/', CustomerDetailView.as_view(), name='admin_customer_detail'),
    path('<int:pk>/addresses/<int:address_id>/', CustomerAddressDeleteView.as_view(), name='admin_customer_address_delete'),
    path('<int:pk>/restore/', CustomerRestoreView.as_view(), name='admin_customer_restore'),
    path('<int:pk>/unban/', CustomerUnbanDirectView.as_view(), name='admin_customer_unban_direct'),
]
