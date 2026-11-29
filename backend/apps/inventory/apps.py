"""
Inventory Management Application Configuration
----------------------------------------------
Tracks stock movements, adjustments, and inventory history for products.
"""

from django.apps import AppConfig


class InventoryConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'apps.inventory'
    verbose_name = 'Inventory Management'