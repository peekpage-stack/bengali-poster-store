"""
Inventory App URL Configuration
-------------------------------
"""

from django.urls import path
from .views import (
    InventoryOverviewView,
    InventoryProductListView,
    StockMovementListView,
    InventoryCsvExportView,
    InventoryBulkAdjustView,
)

urlpatterns = [
    # Overview metrics, alerts, and quick restock items
    path('overview/', InventoryOverviewView.as_view(), name='inventory-overview'),

    # Product stock levels list
    path('products/', InventoryProductListView.as_view(), name='inventory-products'),

    # Stock adjustments & movements
    path('movements/', StockMovementListView.as_view(), name='stock-movements'),
    path('adjust/', StockMovementListView.as_view(), name='stock-adjust'),
    path('bulk-adjust/', InventoryBulkAdjustView.as_view(), name='inventory-bulk-adjust'),

    # CSV Export
    path('export.csv', InventoryCsvExportView.as_view(), name='inventory-export-csv'),

    # Default root endpoints (backwards compatible)
    path('', StockMovementListView.as_view(), name='stock-movement-list'),
]