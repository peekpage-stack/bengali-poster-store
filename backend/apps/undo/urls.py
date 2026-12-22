"""
Undo App URL Configuration
--------------------------
Routes admin endpoints for listing pending undo actions and undoing recent actions.
"""

from django.urls import path
from . import views

urlpatterns = [
    path('pending/', views.PendingUndoActionsView.as_view(), name='undo-pending'),
    path('<str:action_id>/', views.UndoActionView.as_view(), name='undo-action'),
]
