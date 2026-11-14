"""
WSGI config for Bengali poster store project.
This file exposes the WSGI callable as a module-level variable named `application`.
It is used by synchronous web servers like Gunicorn to serve the Django app.
"""
import os
from django.core.wsgi import get_wsgi_application

# Point to the settings file
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')

application = get_wsgi_application()