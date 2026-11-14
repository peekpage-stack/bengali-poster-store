"""
ASGI config for Bengali poster store project.
This file exposes the ASGI callable as a module-level variable named `application`.
It is used for asynchronous server environments (e.g., Daphne, Uvicorn) if WebSockets are added later.
"""
import os
from django.core.asgi import get_asgi_application

# Point to the settings file
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')

application = get_asgi_application()