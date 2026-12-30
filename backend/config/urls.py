from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from django.http import JsonResponse
from . import health
from apps.site_content import seo_views
from apps.products.views import PublicCalculatePriceView
from apps.merchandise.views import UnifiedHomepageProductsView
from apps.merchandise.unified_views import UnifiedProductListView
from apps.orders.razorpay_views import (
    create_razorpay_order,
    verify_razorpay_payment,
    razorpay_webhook,
    admin_razorpay_refund,
    public_payment_configuration,
)
from apps.payments.views import PaymentSettingsAdminView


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

    # Unified Product Listing API (Posters + Merchandise normalized & paginated)
    path('api/products/unified/', UnifiedProductListView.as_view(), name='unified-products-list'),

    # Product Catalog endpoints (Public viewing and Admin management)
    path('api/products/', include('apps.products.urls')),

    # Unified Pricing Calculation endpoint (Single Source of Truth)
    path('api/pricing/calculate/', PublicCalculatePriceView.as_view(), name='unified-pricing-calculate'),

    # Unified Homepage Discovery endpoint (Posters, Merchandise & Collections)
    path('api/homepage/products/', UnifiedHomepageProductsView.as_view(), name='unified-homepage-products'),

    # Merchandise Marketplace endpoints (Public)
    path('api/merchandise/', include('apps.merchandise.urls')),

    # Admin Portal - Merchandise Marketplace Management & Homepage Config
    path('api/admin-portal/merchandise/', include('apps.merchandise.admin_urls')),

    # Order Fulfillment endpoints (Checkout, User history, Admin updates)
    path('api/orders/', include('apps.orders.urls')),

    # Razorpay Standard Checkout & payment configuration endpoints
    path('api/payments/configuration/', public_payment_configuration, name='payment-configuration'),
    path('api/payments/razorpay/create-order/', create_razorpay_order, name='razorpay-create-order'),
    path('api/payments/razorpay/verify/', verify_razorpay_payment, name='razorpay-verify'),
    path('api/payments/razorpay/webhook/', razorpay_webhook, name='razorpay-webhook'),

    # Admin Panel Authentication endpoints (MongoDB login and logs)
    path('api/admin-portal/', include('apps.admin_auth.urls')),

    # Admin Portal - Categories, Collections
    path('api/admin-portal/categories/', include('apps.products.category_urls')),
    path('api/admin-portal/collections/', include('apps.products.collection_urls')),

    # Admin Portal - Inventory Management
    path('api/admin-portal/inventory/', include('apps.inventory.urls')),

    # Admin Portal - Payments, Refunds and Payment Method Settings
    path('api/admin-portal/payment-settings/', PaymentSettingsAdminView.as_view(), name='admin-payment-settings'),
    path('api/admin-portal/payments/refund/', admin_razorpay_refund, name='admin-razorpay-refund'),
    path('api/admin-portal/payments/', include('apps.payments.urls')),
    path('api/admin-portal/refunds/', include('apps.payments.urls')),

    # Admin Portal - Promotions (Coupons)
    path('api/admin-portal/coupons/', include('apps.promotions.urls')),

    # Admin Portal - Notifications
    path('api/admin-portal/notifications/', include('apps.notifications.urls')),

    # Admin Portal - Undo Actions
    path('api/admin-portal/undo/', include('apps.undo.urls')),

    # Admin Portal - Customers
    path('api/admin-portal/customers/', include('apps.accounts.admin_urls')),

    # Admin Portal - Admin Users (MongoDB)
    path('api/admin-portal/admin-users/', include('apps.admin_auth.admin_user_urls')),

    # Admin Portal - Site Content
    path('api/admin-portal/site-content/', include('apps.site_content.admin_urls')),

    # Admin Portal - Store Settings
    path('api/admin-portal/settings/', __import__('apps.site_content.views', fromlist=['StoreSettingsAdminView']).StoreSettingsAdminView.as_view(), name='admin_portal_store_settings'),

    # Admin Portal - Orders Management
    path('api/admin-portal/orders/', include('apps.orders.admin_urls')),

    # Admin Portal - Reports & Analytics
    path('api/admin-portal/reports/', include('apps.orders.report_urls')),

    # Admin Portal - Backup & Disaster Recovery
    path('api/admin-portal/backups/', include('apps.backups.urls')),

    # Admin Portal - Centralized Recycle Bin
    path('api/admin-portal/recycle-bin/', include('apps.recycle_bin.urls')),

    # Admin Portal - Live Website Monitoring & Analytics
    path('api/admin-portal/monitoring/', include('apps.monitoring.urls')),

    # Public lightweight anonymous monitoring beacon
    path('api/monitoring/', include('apps.monitoring.public_urls')),

    # Public Site Content (no auth required)
    path('api/site-content/', include('apps.site_content.urls')),

    # Technical SEO, AEO & crawler-friendly HTML renderer (dynamic from PostgreSQL)
    path('sitemap.xml', seo_views.sitemap_xml, name='sitemap_xml'),
    path('robots.txt', seo_views.robots_txt, name='robots_txt'),
    path('llms.txt', seo_views.llms_txt, name='llms_txt'),
    path('seo/render/', seo_views.seo_prerender_view, name='seo_prerender'),
]

# When in DEBUG mode, allow Django to serve media files directly for local development
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)