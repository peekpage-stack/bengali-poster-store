"""
Site Content URL Configuration
-----------------------------
Routes content management endpoints for admin panel and public access.
"""

from django.urls import path
from rest_framework import routers
from . import views
from .public_views import (
    PublicSiteContentView,
    PublicSiteContentDetailView,
    PublicSettingsView,
    PublicSocialMediaLinksView,
    PublicContactFormView,
    PublicAnnouncementsView,
    PublicPromotionalBannersView,
)

# Admin API endpoints
router = routers.DefaultRouter()

# Public API endpoints
urlpatterns = [
    # Public content endpoints
    path('', PublicSiteContentView.as_view(), name='public_site_content'),
    path('settings/', PublicSettingsView.as_view(), name='public_settings'),
    path('announcements/', PublicAnnouncementsView.as_view(), name='public_announcements'),
    path('promotional-banners/', PublicPromotionalBannersView.as_view(), name='public_promotional_banners'),
    path('social-links/', PublicSocialMediaLinksView.as_view(), name='public_social_links'),
    path('contact/', PublicContactFormView.as_view(), name='public_contact_form'),
    path('<str:key>/', PublicSiteContentDetailView.as_view(), name='public_site_content_detail'),
]

urlpatterns += router.urls