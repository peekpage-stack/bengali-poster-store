"""
Undo App URL Configuration
--------------------------
Routes admin endpoint for undoing recent actions.
"""

from django.urls import path
from . import views

urlpatterns = [
    path('<str:action_id>/', views.UndoActionView.as_view(), name='undo-action'),
]