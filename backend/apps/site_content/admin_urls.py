"""
Site Content Admin URL Configuration
------------------------------------
Mounted at /api/admin-portal/site-content/ in config/urls.py.
Protected by IsMongoDBAdminAuthenticated with 'content' RBAC permission.
"""

from django.urls import path
from .views import (
    SiteContentListCreateView,
    SiteContentDetailView,
    SiteSettingListCreateView,
    SiteSettingDetailView,
    SocialMediaLinkListCreateView,
    SocialMediaLinkDetailView,
    ContactInquiryListView,
    ContactInquiryDetailView,
)

urlpatterns = [
    path('blocks/', SiteContentListCreateView.as_view(), name='admin_site_content_list'),
    path('blocks/<int:pk>/', SiteContentDetailView.as_view(), name='admin_site_content_detail'),
    path('settings/', SiteSettingListCreateView.as_view(), name='admin_site_setting_list'),
    path('settings/<int:pk>/', SiteSettingDetailView.as_view(), name='admin_site_setting_detail'),
    path('social-links/', SocialMediaLinkListCreateView.as_view(), name='admin_social_link_list'),
    path('social-links/<int:pk>/', SocialMediaLinkDetailView.as_view(), name='admin_social_link_detail'),
    path('inquiries/', ContactInquiryListView.as_view(), name='admin_contact_inquiry_list'),
    path('inquiries/<int:pk>/', ContactInquiryDetailView.as_view(), name='admin_contact_inquiry_detail'),
]
