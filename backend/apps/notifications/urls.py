"""
Notifications App URL Configuration
-----------------------------------
Routes admin endpoint for managing notifications and alerts.
"""

from django.urls import path
from . import views

urlpatterns = [
    path('', views.NotificationListView.as_view(), name='notification-list'),
    path('read-all/', views.NotificationReadAllView.as_view(), name='notification-read-all'),
    path('unread-count/', views.NotificationUnreadCountView.as_view(), name='notification-unread-count'),
    path('send-customer/', views.NotificationSendCustomerView.as_view(), name='notification-send-customer'),
    path('<int:pk>/', views.NotificationDetailView.as_view(), name='notification-detail'),
]
