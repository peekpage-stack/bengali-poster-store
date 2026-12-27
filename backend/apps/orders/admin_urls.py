"""
Orders Admin Portal URL Configuration
--------------------------------------
Mounted at /api/admin-portal/orders/ in config/urls.py.

Endpoint map
------------
GET  /                              – paginated order list with filters
GET  /export.csv                    – export filtered orders to CSV
GET  /returns/                      – list all return requests
PATCH /returns/<pk>/                – review/update a return request
GET  /<pk>/                         – order detail + status history + returns
PATCH /<pk>/                        – update any combo of fulfilment fields
PATCH /<pk>/status/                 – status-only update (lighter payload)
PATCH /<pk>/courier/                – courier / AWB / tracking-url only
POST  /<pk>/cancel/                 – explicit cancellation with undo token
GET   /<pk>/history/                – full status-change timeline
GET   /<pk>/invoice/                – generate invoice (JSON or HTML)
GET   /<pk>/packing-slip/           – generate packing slip (JSON or HTML)
GET/POST /<pk>/returns/             – list or create return request for this order
GET   /by-customer/<customer_id>/   – all orders for one customer
"""

from django.urls import path
from .admin_views import (
    AdminPortalOrderListView,
    AdminPortalOrderDetailView,
    AdminPortalOrderUpdateView,
    AdminPortalOrderStatusView,
    AdminPortalOrderCourierView,
    AdminPortalOrderCancelView,
    AdminPortalOrderStatusHistoryView,
    AdminPortalCustomerOrdersView,
    AdminPortalOrderInvoiceView,
    AdminPortalOrderPackingSlipView,
    AdminPortalReturnRequestListView,
    AdminPortalReturnRequestReviewView,
    AdminPortalOrderCsvExportView,
    AdminPortalOrderNotifyCustomerView,
    AdminPortalOrderDeleteView,
    AdminPortalOrderCancelDeletionView,
    AdminPortalOrderPendingDeletionsView,
    AdminPortalOrderBulkStatusView,
    AdminPortalOrderShippingAddressView,
    AdminPortalOrderAddressHistoryView,
)

urlpatterns = [
    # Collection & Global utilities
    path('', AdminPortalOrderListView.as_view(), name='admin_portal_order_list'),
    path('pending-deletions/', AdminPortalOrderPendingDeletionsView.as_view(), name='admin_portal_order_pending_deletions'),
    path('bulk-status/', AdminPortalOrderBulkStatusView.as_view(), name='admin_portal_order_bulk_status'),
    path('export.csv', AdminPortalOrderCsvExportView.as_view(), name='admin_portal_order_export_csv'),
    path('returns/', AdminPortalReturnRequestListView.as_view(), name='admin_portal_order_returns_list'),
    path('returns/<int:pk>/', AdminPortalReturnRequestReviewView.as_view(), name='admin_portal_order_returns_review'),

    # By-customer sub-resource (must come before /<pk>/ to avoid ambiguity)
    path('by-customer/<int:customer_id>/', AdminPortalCustomerOrdersView.as_view(), name='admin_portal_customer_orders'),

    # Individual order
    path('<int:pk>/', AdminPortalOrderDetailView.as_view(), name='admin_portal_order_detail'),
    path('<int:pk>/update/', AdminPortalOrderUpdateView.as_view(), name='admin_portal_order_update'),
    path('<int:pk>/status/', AdminPortalOrderStatusView.as_view(), name='admin_portal_order_status'),
    path('<int:pk>/courier/', AdminPortalOrderCourierView.as_view(), name='admin_portal_order_courier'),
    path('<int:pk>/shipping-address/', AdminPortalOrderShippingAddressView.as_view(), name='admin_portal_order_shipping_address'),
    path('<int:pk>/address-history/', AdminPortalOrderAddressHistoryView.as_view(), name='admin_portal_order_address_history'),
    path('<int:pk>/notify-customer/', AdminPortalOrderNotifyCustomerView.as_view(), name='admin_portal_order_notify_customer'),
    path('<int:pk>/cancel/', AdminPortalOrderCancelView.as_view(), name='admin_portal_order_cancel'),
    path('<int:pk>/delete/', AdminPortalOrderDeleteView.as_view(), name='admin_portal_order_delete'),
    path('<int:pk>/cancel-deletion/', AdminPortalOrderCancelDeletionView.as_view(), name='admin_portal_order_cancel_deletion'),
    path('<int:pk>/history/', AdminPortalOrderStatusHistoryView.as_view(), name='admin_portal_order_history'),
    path('<int:pk>/invoice/', AdminPortalOrderInvoiceView.as_view(), name='admin_portal_order_invoice'),
    path('<int:pk>/packing-slip/', AdminPortalOrderPackingSlipView.as_view(), name='admin_portal_order_packing_slip'),
    path('<int:pk>/returns/', AdminPortalReturnRequestListView.as_view(), name='admin_portal_order_returns_create'),
]
