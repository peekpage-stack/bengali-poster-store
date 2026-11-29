"""
Admin User Management URL Configuration
--------------------------------------
Maps admin user CRUD endpoints under /api/admin-portal/admin-users/
"""

from django.urls import path
from rest_framework import routers
from . import admin_user_views

router = routers.DefaultRouter()

urlpatterns = [
    # Admin user management - list and create
    path('', admin_user_views.AdminUserListCreateView.as_view(), name='admin_user_list_create'),
    path('<str:pk>/', admin_user_views.AdminUserDetailView.as_view(), name='admin_user_detail'),
    path('<str:pk>/password/', admin_user_views.AdminUserPasswordUpdateView.as_view(), name='admin_user_password_update'),
]