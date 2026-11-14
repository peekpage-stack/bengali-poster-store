"""
Orders Application Configuration
--------------------------------
Registers checkout and fulfillment in Django's app registry.
"""
from django.apps import AppConfig

class OrdersConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'apps.orders'
    verbose_name = 'Customer Orders & Shipments'