from django.urls import path
from .views import MonitoringHealthView, MonitoringLiveVisitorsView, MonitoringOverviewView

urlpatterns = [
    path('overview/', MonitoringOverviewView.as_view(), name='monitoring-overview'),
    path('live-visitors/', MonitoringLiveVisitorsView.as_view(), name='monitoring-live-visitors'),
    path('health/', MonitoringHealthView.as_view(), name='monitoring-health'),
]
