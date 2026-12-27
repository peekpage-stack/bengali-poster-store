from django.urls import path
from .views import MonitoringTrackView

urlpatterns = [
    path('track/', MonitoringTrackView.as_view(), name='monitoring-track'),
]
