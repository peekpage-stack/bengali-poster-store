"""
Products App URL Routing
------------------------
Routes requests coming through /api/products/ to either public views or admin views[cite: 1].
"""

from django.urls import path
from .views import (
    PublicPosterListView,
    PublicPosterDetailView,
    AdminPosterListCreateView,
    AdminPosterDetailView,
)

urlpatterns = [
    # -------------------------------------------------------------
    # Customer Storefront Routes (Public)[cite: 1]
    # -------------------------------------------------------------
    path('', PublicPosterListView.as_view(), name='public_posters_list'),
    path('<int:pk>/', PublicPosterDetailView.as_view(), name='public_poster_detail'),

    # -------------------------------------------------------------
    # Local Admin Panel Management Routes (IsMongoDBAdminAuthenticated)[cite: 1]
    # -------------------------------------------------------------
    path('manage/', AdminPosterListCreateView.as_view(), name='admin_poster_manage_list_create'),
    path('manage/<int:pk>/', AdminPosterDetailView.as_view(), name='admin_poster_manage_detail'),
]