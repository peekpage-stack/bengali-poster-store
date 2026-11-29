"""
Admin Portal - Collections URL Routing
-------------------------------------
Mounted at /api/admin-portal/collections/
"""

from django.urls import path
from .views import (
    CollectionListCreateView,
    CollectionDetailView,
    CollectionSyncRuleView,
)

urlpatterns = [
    path('', CollectionListCreateView.as_view(), name='admin_portal_collection_list_create'),
    path('<int:pk>/', CollectionDetailView.as_view(), name='admin_portal_collection_detail'),
    path('<int:pk>/sync/', CollectionSyncRuleView.as_view(), name='admin_portal_collection_sync_rule'),
]
