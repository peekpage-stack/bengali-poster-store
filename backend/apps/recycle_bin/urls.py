from django.urls import path
from .views import (
    RecycleBinBulkPermanentDeleteView,
    RecycleBinBulkRestoreView,
    RecycleBinListView,
    RecycleBinPermanentDeleteView,
    RecycleBinRestoreView,
)

urlpatterns = [
    path('', RecycleBinListView.as_view(), name='recycle_bin_list'),
    path('<int:pk>/restore/', RecycleBinRestoreView.as_view(), name='recycle_bin_restore'),
    path('<int:pk>/permanent-delete/', RecycleBinPermanentDeleteView.as_view(), name='recycle_bin_permanent_delete'),
    path('<int:pk>/permanent/', RecycleBinPermanentDeleteView.as_view(), name='recycle_bin_permanent_delete_alias'),
    path('bulk-restore/', RecycleBinBulkRestoreView.as_view(), name='recycle_bin_bulk_restore'),
    path('bulk-permanent-delete/', RecycleBinBulkPermanentDeleteView.as_view(), name='recycle_bin_bulk_permanent_delete'),
]
