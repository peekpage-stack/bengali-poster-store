"""
Undo System Application Configuration
---------------------------------------
Handles the 5-second undo system for reversible actions.
"""

from django.apps import AppConfig


class UndoConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'apps.undo'
    verbose_name = 'Undo System'