"""
Admin Auth Application Configuration
------------------------------------
Registers MongoDB admin authentication in Django's app registry.
"""
from django.apps import AppConfig

class AdminAuthConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'apps.admin_auth'
    verbose_name = 'MongoDB Admin Auth & Audit Logs'