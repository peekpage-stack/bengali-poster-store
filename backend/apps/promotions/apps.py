"""
Promotions Application Configuration
------------------------------------
Handles coupons, discounts, and promotional offers.
"""

from django.apps import AppConfig


class PromotionsConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'apps.promotions'
    verbose_name = 'Promotions Management'