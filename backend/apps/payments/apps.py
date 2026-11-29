"""
Payments Management Application Configuration
---------------------------------------------
Handles payment transactions, refunds, and financial records.
"""

from django.apps import AppConfig


class PaymentsConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'apps.payments'
    verbose_name = 'Payment Management'


