from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from django.http import JsonResponse
from . import health


def api_root(request):
    """Health-check / API index shown at http://127.0.0.1:8000/"""
    return JsonResponse({
        "status": "online",
        "project": "Bengali Poster Store API",
        "version": "1.0.0",
        "endpoints": {
            "auth":         "/api/auth/",
            "products":     "/api/products/",
            "orders":       "/api/orders/",
            "admin_portal": "/api/admin-portal/",
            "django_admin": "/django-admin/",
        }
    })


urlpatterns = [
    # API root / health-check
    path('', api_root, name='api-root'),
    path('health/live/', health.liveness, name='health-live'),
    path('health/ready/', health.readiness, name='health-ready'),

    # Default Django admin panel (mostly for debugging postgres data)
    path('django-admin/', admin.site.urls),

    # Customer Authentication endpoints (Register, Login, Profile)
    path('api/auth/', include('apps.accounts.urls')),

    # Product Catalog endpoints (Public viewing and Admin management)
    path('api/products/', include('apps.products.urls')),

    # Order Fulfillment endpoints (Checkout, User history, Admin updates)
    path('api/orders/', include('apps.orders.urls')),

    # Admin Panel Authentication endpoints (MongoDB login and logs)
    path('api/admin-portal/', include('apps.admin_auth.urls')),
]

# When in DEBUG mode, allow Django to serve media files directly for local development
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)