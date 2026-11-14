"""
Accounts Application Configuration
----------------------------------
Registers customer profiles & auth in Django's app registry.
"""
from django.apps import AppConfig

class AccountsConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'apps.accounts'
    verbose_name = 'Customer Profiles & Auth'