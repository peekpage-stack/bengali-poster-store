"""
Admin Portal - Categories URL Routing
------------------------------------
Mounted at /api/admin-portal/categories/
"""

from django.urls import path
from .views import CategoryListCreateView, CategoryDetailView

urlpatterns = [
    path('', CategoryListCreateView.as_view(), name='admin_portal_category_list_create'),
    path('<int:pk>/', CategoryDetailView.as_view(), name='admin_portal_category_detail'),
]
