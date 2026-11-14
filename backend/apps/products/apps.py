"""
Products Application Configuration
----------------------------------
Registers the 'products' app within Django's application registry[cite: 1].
Configures metadata and default primary key field types for catalog models[cite: 1].
"""

from django.apps import AppConfig


class ProductsConfig(AppConfig):
    # Sets 64-bit BigAutoField as the default primary key type for product models
    default_auto_field = 'django.db.models.BigAutoField'

    # Full Python path to the application
    name = 'apps.products'

    # Human-readable label displayed inside Django's administration interface
    verbose_name = 'Bengali Posters Catalog'