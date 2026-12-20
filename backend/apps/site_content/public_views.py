"""
Public Site Content API Views
-----------------------------
Provides read-only access to website content for the public storefront.
"""

from rest_framework import generics, status
from rest_framework.response import Response
from rest_framework.permissions import AllowAny
from rest_framework.views import APIView

from .models import SiteContent, SiteSetting, SocialMediaLink
from .serializers import SiteContentSerializer, SiteSettingSerializer, SocialMediaLinkSerializer
from utils.rate_limiting import TokenBucketThrottle, BotProtectionService


class PublicContactFormView(APIView):
    """
    POST /api/site-content/contact/ - Customer contact and feedback form submission.
    Protected with TokenBucket rate limiting, honeypot detection, and duplicate submission guard.
    """
    permission_classes = [AllowAny]
    throttle_classes = [TokenBucketThrottle]
    token_bucket_scope = 'contact_form'

    def post(self, request, *args, **kwargs):
        # 1. Honeypot & bot inspection
        is_clean, bot_error = BotProtectionService.inspect_request(request, request.data)
        if not is_clean:
            return Response({'error': bot_error, 'code': 'bot_detected'}, status=status.HTTP_400_BAD_REQUEST)

        # 2. Duplicate submission protection (cooldown 10s)
        is_dup, dup_err = BotProtectionService.check_duplicate_submission(request, scope='contact', data=request.data, ttl_seconds=10)
        if is_dup:
            return Response({'error': dup_err, 'code': 'duplicate_submission'}, status=status.HTTP_429_TOO_MANY_REQUESTS)

        # 3. Strict validation & sanitization
        from django.core.exceptions import ValidationError as DjangoValidationError
        from django.core.validators import validate_email
        from utils.security_validation import sanitize_text

        if not isinstance(request.data, dict):
            return Response({'error': 'Invalid request payload.'}, status=status.HTTP_400_BAD_REQUEST)

        raw_name = request.data.get('name', '')
        raw_email = request.data.get('email', '')
        raw_message = request.data.get('message', '')
        if not all(isinstance(v, str) for v in (raw_name, raw_email, raw_message)):
            return Response({'error': 'Name, email, and message must be strings.'}, status=status.HTTP_400_BAD_REQUEST)

        name = sanitize_text(raw_name, max_length=150)
        email = raw_email.strip().lower()
        message = sanitize_text(raw_message, max_length=2000)
        if not name or not email or not message:
            return Response({'error': 'Name, email, and message are required.'}, status=status.HTTP_400_BAD_REQUEST)
        try:
            validate_email(email)
        except DjangoValidationError:
            return Response({'error': 'Please enter a valid email address.'}, status=status.HTTP_400_BAD_REQUEST)

        return Response({
            'error': 'Contact submissions are unavailable because no delivery or persistence service is configured.',
            'code': 'contact_unavailable',
        }, status=status.HTTP_503_SERVICE_UNAVAILABLE)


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