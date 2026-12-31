"""
Public Site Content API Views
-----------------------------
Provides read-only access to published website content for the public storefront
and handles Contact Us submissions securely.
"""

import logging

from django.conf import settings
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.mail import send_mail
from django.core.validators import validate_email
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from rest_framework import generics, status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from django.db.models import Q
from django.utils import timezone
from .models import (
    Announcement,
    ContactInquiry,
    PromotionalBanner,
    SiteContent,
    SiteSetting,
    SocialMediaLink,
    StoreSettings,
)
from .serializers import (
    AnnouncementSerializer,
    PromotionalBannerSerializer,
    SiteContentSerializer,
    SocialMediaLinkSerializer,
)
from .shipping import (
    build_shipping_information,
    build_shipping_placeholders,
    get_shipping_config,
    replace_shipping_placeholders,
)
from utils.rate_limiting import TokenBucketThrottle, BotProtectionService
from utils.security_validation import sanitize_text

logger = logging.getLogger(__name__)


class PublicContactFormView(APIView):
    """
    POST /api/site-content/contact/ - Customer contact and feedback form submission.
    Persists inquiry in PostgreSQL and sends email notification when SMTP/email is configured.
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

        if not isinstance(request.data, dict):
            return Response({'error': 'Invalid request payload.'}, status=status.HTTP_400_BAD_REQUEST)

        raw_name = request.data.get('name', '')
        raw_email = request.data.get('email', '')
        raw_order_id = request.data.get('order_id', '')
        raw_subject = request.data.get('subject', '')
        raw_message = request.data.get('message', '')

        if not all(isinstance(v, str) for v in (raw_name, raw_email, raw_message)):
            return Response({'error': 'Name, email, and message must be strings.'}, status=status.HTTP_400_BAD_REQUEST)

        name = sanitize_text(raw_name, max_length=150)
        email = raw_email.strip().lower()
        order_id = sanitize_text(str(raw_order_id or ''), max_length=50)
        subject = sanitize_text(str(raw_subject or ''), max_length=200) or 'General Enquiry'
        message = sanitize_text(raw_message, max_length=4000)

        if not name or not email or not message:
            return Response({'error': 'Full name, email address, and message are required.'}, status=status.HTTP_400_BAD_REQUEST)
        try:
            validate_email(email)
        except DjangoValidationError:
            return Response({'error': 'Please enter a valid email address.'}, status=status.HTTP_400_BAD_REQUEST)

        # Persist in PostgreSQL so enquiries are never lost
        ip_addr = request.META.get('REMOTE_ADDR')
        inquiry = ContactInquiry.objects.create(
            full_name=name,
            email=email,
            order_id=order_id,
            subject=subject,
            message=message,
            ip_address=ip_addr if ip_addr else None,
        )

        # Best-effort email notification to official support address
        try:
            store_cfg = StoreSettings.get_solo()
            support_email = store_cfg.contact_email or 'peekpagewebsite@gmail.com'
            email_body = (
                f"New PeekPage Contact Enquiry #{inquiry.id}\n"
                f"Name: {name}\n"
                f"Email: {email}\n"
                f"Order ID: {order_id or 'N/A'}\n"
                f"Subject: {subject}\n\n"
                f"Message:\n{message}\n"
            )
            send_mail(
                subject=f"[PeekPage Support #{inquiry.id}] {subject}",
                message=email_body,
                from_email=getattr(settings, 'DEFAULT_FROM_EMAIL', 'noreply@peekpage.in'),
                recipient_list=[support_email],
                fail_silently=True,
            )
        except Exception:
            logger.warning('Contact inquiry #%s saved, email notification failed.', inquiry.id)

        return Response({
            'id': inquiry.id,
            'message': 'Thank you for reaching out to PeekPage. We have received your enquiry and our 24/7 support team will respond shortly.',
        }, status=status.HTTP_201_CREATED)


@method_decorator(never_cache, name='dispatch')
class PublicSiteContentView(generics.ListAPIView):
    """
    GET /api/site-content/ - Retrieve all PUBLISHED site content blocks.
    Draft (is_published=False) content is NEVER exposed publicly.
    """
    permission_classes = [AllowAny]

    def get(self, request, *args, **kwargs):
        shipping_cfg = get_shipping_config()
        site_content = SiteContent.objects.filter(is_published=True).order_by('key')
        content_dict = {}
        for item in site_content:
            content_dict[item.key] = {
                'title_en': replace_shipping_placeholders(item.title_en, cfg=shipping_cfg),
                'title_bn': replace_shipping_placeholders(item.title_bn, cfg=shipping_cfg),
                'content_en': replace_shipping_placeholders(item.content_en, cfg=shipping_cfg, escape_html=True),
                'content_bn': replace_shipping_placeholders(item.content_bn, cfg=shipping_cfg, escape_html=True),
                'effective_date': item.effective_date.isoformat() if item.effective_date else None,
                'updated_at': item.updated_at.isoformat() if item.updated_at else None,
            }
        return Response(content_dict)


@method_decorator(never_cache, name='dispatch')
class PublicSiteContentDetailView(generics.RetrieveAPIView):
    """
    GET /api/site-content/<key>/ - Retrieve a single PUBLISHED content block by key.
    """
    permission_classes = [AllowAny]

    def get(self, request, key, *args, **kwargs):
        content = SiteContent.objects.filter(key=key, is_published=True).first()
        if not content:
            return Response({'error': 'Content not found'}, status=404)
        shipping_cfg = get_shipping_config()
        data = SiteContentSerializer(content).data
        data['title_en'] = replace_shipping_placeholders(data.get('title_en'), cfg=shipping_cfg)
        data['title_bn'] = replace_shipping_placeholders(data.get('title_bn'), cfg=shipping_cfg)
        data['content_en'] = replace_shipping_placeholders(data.get('content_en'), cfg=shipping_cfg, escape_html=True)
        data['content_bn'] = replace_shipping_placeholders(data.get('content_bn'), cfg=shipping_cfg, escape_html=True)
        return Response(data)


@method_decorator(never_cache, name='dispatch')
class PublicSettingsView(generics.ListAPIView):
    """
    GET /api/site-content/settings/ - Retrieve non-secret public store & business info.
    """
    permission_classes = [AllowAny]

    def get(self, request, *args, **kwargs):
        settings_dict = dict(SiteSetting.objects.all().values_list('name', 'value'))
        try:
            store = StoreSettings.get_solo()
            settings_dict.update({
                'store_name': store.store_name,
                'store_tagline': store.store_tagline,
                'contact_email': store.contact_email,
                'contact_phone': store.contact_phone,
                'whatsapp_number': store.whatsapp_number,
                'store_address': store.store_address,
                'business_hours': store.business_hours,
                'currency_code': store.currency_code,
                'currency_symbol': store.currency_symbol,
                'gst_enabled': store.gst_enabled,
                'tax_inclusive': store.tax_inclusive,
                'default_shipping_charge': f'{store.default_shipping_charge:.2f}',
                'free_shipping_threshold': f'{store.free_shipping_threshold:.2f}',
                'free_shipping_enabled': bool(getattr(store, 'free_shipping_enabled', True)),
                'shipping_is_active': bool(getattr(store, 'shipping_is_active', True)),
                'estimated_delivery_days': store.estimated_delivery_days,
                'shipping_config_updated_at': store.updated_at.isoformat() if store.updated_at else None,
                'shipping_version': f'{store.updated_at.timestamp():.6f}' if store.updated_at else '1',
                'shipping_information': build_shipping_information(get_shipping_config(store_cfg=store)),
                'shipping_placeholders': build_shipping_placeholders(get_shipping_config(store_cfg=store)),
                'cod_enabled': store.cod_enabled,
                'cancellation_window_hours': store.cancellation_window_hours,
            })
        except Exception:
            pass
        return Response(settings_dict)


@method_decorator(never_cache, name='dispatch')
class PublicSocialMediaLinksView(generics.ListAPIView):
    """
    GET /api/site-content/social-links/ - Retrieve active social media links for footer.
    """
    permission_classes = [AllowAny]
    serializer_class = SocialMediaLinkSerializer

    def get_queryset(self):
        return SocialMediaLink.objects.filter(is_active=True).order_by('display_order')


@method_decorator(never_cache, name='dispatch')
class PublicAnnouncementsView(APIView):
    """
    GET /api/site-content/announcements/
    Returns all currently active, date-windowed Announcement records AND legacy
    SiteSetting snippets (so existing Admin Panel "Announcements & Snippets" records
    appear dynamically on the customer storefront).
    Optional query param: ?location=TOP_BAR|HOME_SECTION|MAINTENANCE_BANNER|ALL_PAGES
    """
    permission_classes = [AllowAny]

    def get(self, request):
        now = timezone.now()
        location = request.query_params.get('location', '').strip().upper()
        qs = (
            Announcement.objects.filter(is_active=True)
            .filter(Q(start_at__isnull=True) | Q(start_at__lte=now))
            .filter(Q(end_at__isnull=True) | Q(end_at__gte=now))
            .order_by('-priority', '-updated_at', '-id')
        )
        if location:
            qs = qs.filter(Q(display_location=location) | Q(display_location='ALL_PAGES'))

        shipping_cfg = get_shipping_config()
        structured = AnnouncementSerializer(qs, many=True, context={'request': request}).data
        for ann in structured:
            ann['title'] = replace_shipping_placeholders(ann.get('title'), cfg=shipping_cfg)
            ann['content'] = replace_shipping_placeholders(ann.get('content'), cfg=shipping_cfg, escape_html=True)

        # Also include existing legacy SiteSetting snippets ("Announcements & Snippets")
        # that contain non-empty display text and are not internal config keys.
        snippets = []
        if not location or location in ('TOP_BAR', 'ALL_PAGES', 'HOME_SECTION'):
            skip_keys = {'contact_email', 'contact_phone', 'store_address', 'gst_number'}
            for s in SiteSetting.objects.all().order_by('name'):
                if s.name.lower() in skip_keys:
                    continue
                val = str(s.value or '').strip()
                if not val:
                    continue
                low = f'{s.name} {val}'.lower()
                is_maint = 'maintenance' in low or 'downtime' in low
                snippets.append({
                    'id': f'snippet-{s.id}',
                    'source': 'snippet',
                    'name': s.name,
                    'title': s.name.replace('_', ' ').title(),
                    'content': replace_shipping_placeholders(val, cfg=shipping_cfg, escape_html=True),
                    'description': replace_shipping_placeholders(s.description or '', cfg=shipping_cfg),
                    'announcement_type': 'MAINTENANCE' if is_maint else 'GENERAL',
                    'display_location': 'MAINTENANCE_BANNER' if is_maint else 'TOP_BAR',
                    'is_active': True,
                    'is_dismissible': not is_maint,
                    'priority': 10 if is_maint else -1,
                })

        return Response({
            'announcements': structured,
            'snippets': snippets,
            'server_time': now.isoformat(),
        }, status=status.HTTP_200_OK)


@method_decorator(never_cache, name='dispatch')
class PublicPromotionalBannersView(APIView):
    """
    GET /api/site-content/promotional-banners/
    Returns currently active, non-expired promotional banners & offer ribbons
    sorted by priority. Includes authoritative server_time for accurate countdowns.
    """
    permission_classes = [AllowAny]

    def get(self, request):
        now = timezone.now()
        location = request.query_params.get('location', '').strip().upper()
        qs = (
            PromotionalBanner.objects.filter(is_active=True)
            .filter(Q(start_at__isnull=True) | Q(start_at__lte=now))
            .filter(Q(end_at__isnull=True) | Q(end_at__gte=now))
            .order_by('-priority', '-updated_at', '-id')
        )
        if location:
            qs = qs.filter(display_location=location)

        valid_banners = []
        for b in qs:
            if b.timer_enabled and b.expires_at and b.expires_at <= now and b.hide_when_expired:
                continue
            valid_banners.append(b)

        data = PromotionalBannerSerializer(valid_banners, many=True, context={'request': request}).data
        shipping_cfg = get_shipping_config()
        for banner in data:
            for field in ('title', 'subtitle', 'badge_text', 'cta_text'):
                if banner.get(field):
                    banner[field] = replace_shipping_placeholders(banner[field], cfg=shipping_cfg)
        return Response({
            'banners': data,
            'server_time': now.isoformat(),
        }, status=status.HTTP_200_OK)
