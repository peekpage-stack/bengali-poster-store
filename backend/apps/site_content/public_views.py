"""
Public Site Content API Views
-----------------------------
Provides read-only access to website content for the public storefront.
"""

from rest_framework import generics
from rest_framework.response import Response
from rest_framework.permissions import AllowAny

from .models import SiteContent, SiteSetting, SocialMediaLink
from .serializers import SiteContentSerializer, SiteSettingSerializer, SocialMediaLinkSerializer


class PublicSiteContentView(generics.ListAPIView):
    """
    GET /api/site-content/ - Retrieve all site content.
    Used by frontend to fetch editable content blocks.
    """
    permission_classes = [AllowAny]

    def get(self, request, *args, **kwargs):
        site_content = SiteContent.objects.all().order_by('key')
        content_dict = {}
        for item in site_content:
            content_dict[item.key] = {
                'title_en': item.title_en,
                'title_bn': item.title_bn,
                'content_en': item.content_en,
                'content_bn': item.content_bn,
            }
        return Response(content_dict)


class PublicSiteContentDetailView(generics.RetrieveAPIView):
    """
    GET /api/site-content/<key>/ - Retrieve specific content by key.
    """
    permission_classes = [AllowAny]

    def get(self, request, key, *args, **kwargs):
        try:
            content = SiteContent.objects.get(key=key)
            serializer = SiteContentSerializer(content)
            return Response(serializer.data)
        except SiteContent.DoesNotExist:
            return Response({'error': 'Content not found'}, status=404)


class PublicSettingsView(generics.ListAPIView):
    """
    GET /api/settings/ - Retrieve public settings.
    """
    permission_classes = [AllowAny]

    def get(self, request, *args, **kwargs):
        settings_dict = SiteSetting.objects.all().values_list('name', 'value')
        return Response(dict(settings_dict))


class PublicSocialMediaLinksView(generics.ListAPIView):
    """
    GET /api/social-links/ - Retrieve active social media links for footer.
    """
    permission_classes = [AllowAny]
    serializer_class = SocialMediaLinkSerializer

    def get_queryset(self):
        return SocialMediaLink.objects.filter(is_active=True).order_by('display_order')