"""
Site Content API Views
---------------------
Handles CRUD operations for website content, settings, and social media links.
"""

from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from rest_framework import generics, status
from rest_framework.response import Response
from rest_framework.pagination import PageNumberPagination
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
    ContactInquirySerializer,
    PromotionalBannerSerializer,
    SiteContentSerializer,
    SiteContentCreateUpdateSerializer,
    SiteSettingSerializer,
    SocialMediaLinkSerializer,
    StoreSettingsSerializer,
)
from apps.admin_auth.permissions import IsMongoDBAdminAuthenticated


# ============================================================================
# Pagination
# ============================================================================

class SiteContentPagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = 'page_size'
    max_page_size = 100


# ============================================================================
# Site Content Views
# ============================================================================

@method_decorator(never_cache, name='dispatch')
class SiteContentListCreateView(generics.ListCreateAPIView):
    """
    GET  /api/admin-portal/site-content/ - List all site content
    POST /api/admin-portal/site-content/ - Create new content block
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]
    serializer_class = SiteContentSerializer
    pagination_class = SiteContentPagination

    def get_queryset(self):
        search = self.request.query_params.get('search', '').strip()
        queryset = SiteContent.objects.all().order_by('key')
        if search:
            queryset = queryset.filter(
                key__icontains=search
            )
        return queryset

    def perform_create(self, serializer):
        content = serializer.save()
        try:
            from apps.admin_auth.mongo import get_admin_logs_collection
            get_admin_logs_collection().insert_one({
                'admin': self.request.admin_user['username'],
                'action': 'SITE_CONTENT_CREATED',
                'content_key': content.key,
                'timestamp': timezone.now(),
            })
        except Exception:
            pass


@method_decorator(never_cache, name='dispatch')
class SiteContentDetailView(generics.RetrieveUpdateDestroyAPIView):
    """
    GET    /api/admin-portal/site-content/<pk>/ - Get content details
    PATCH  /api/admin-portal/site-content/<pk>/ - Update content
    DELETE /api/admin-portal/site-content/<pk>/ - Delete content
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]
    serializer_class = SiteContentSerializer

    def get_queryset(self):
        return SiteContent.objects.all()

    def perform_update(self, serializer):
        content = serializer.save()
        try:
            from apps.admin_auth.mongo import get_admin_logs_collection
            get_admin_logs_collection().insert_one({
                'admin': self.request.admin_user['username'],
                'action': 'SITE_CONTENT_UPDATED',
                'content_key': content.key,
                'timestamp': timezone.now(),
            })
        except Exception:
            pass

    def destroy(self, request, *args, **kwargs):
        import uuid
        from apps.undo.models import UNDO_WINDOW_SECONDS, UndoAction

        instance = self.get_object()
        undo_action_id = str(uuid.uuid4())
        msg = f'Content block "{instance.key}" deleted successfully.'
        UndoAction.objects.create(
            action_id=undo_action_id,
            action_type='SITE_CONTENT_DELETE',
            admin_username=request.admin_user['username'],
            admin_id=str(request.admin_user.get('_id', '')),
            affected_record_id=str(instance.id),
            affected_record_type='SiteContent',
            description=msg,
            previous_state={
                'key': instance.key,
                'title_en': instance.title_en,
                'title_bn': instance.title_bn,
                'content_en': instance.content_en,
                'content_bn': instance.content_bn,
                'effective_date': instance.effective_date.isoformat() if instance.effective_date else None,
                'is_published': instance.is_published,
            },
            restoration_data={'deleted': True},
            expiry_at=timezone.now() + timezone.timedelta(seconds=UNDO_WINDOW_SECONDS),
        )
        try:
            from apps.admin_auth.mongo import get_admin_logs_collection
            get_admin_logs_collection().insert_one({
                'admin': request.admin_user['username'],
                'admin_id': str(request.admin_user.get('_id', '')),
                'action': 'SITE_CONTENT_DELETED',
                'content_key': instance.key,
                'record_type': 'SiteContent',
                'record_id': str(instance.id),
                'status': 'pending_undo',
                'timestamp': timezone.now(),
            })
        except Exception:
            pass
        instance.delete()
        return Response({
            'message': msg,
            'undo': {'action_id': undo_action_id, 'expires_in_seconds': UNDO_WINDOW_SECONDS},
        }, status=status.HTTP_200_OK)


# ============================================================================
# Site Settings Views
# ============================================================================

@method_decorator(never_cache, name='dispatch')
class SiteSettingListCreateView(generics.ListCreateAPIView):
    """
    GET  /api/admin-portal/settings/ - List all settings
    POST /api/admin-portal/settings/ - Create new setting
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]
    serializer_class = SiteSettingSerializer
    pagination_class = SiteContentPagination

    def get_queryset(self):
        search = self.request.query_params.get('search', '').strip()
        queryset = SiteSetting.objects.all().order_by('name')
        if search:
            queryset = queryset.filter(name__icontains=search)
        return queryset

    def perform_create(self, serializer):
        setting = serializer.save()
        try:
            from apps.admin_auth.mongo import get_admin_logs_collection
            get_admin_logs_collection().insert_one({
                'admin': self.request.admin_user['username'],
                'action': 'SITE_SETTING_CREATED',
                'setting_name': setting.name,
                'timestamp': timezone.now(),
            })
        except Exception:
            pass


@method_decorator(never_cache, name='dispatch')
class SiteSettingDetailView(generics.RetrieveUpdateDestroyAPIView):
    """
    GET    /api/admin-portal/settings/<pk>/ - Get setting details
    PATCH  /api/admin-portal/settings/<pk>/ - Update setting
    DELETE /api/admin-portal/settings/<pk>/ - Delete setting
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]
    serializer_class = SiteSettingSerializer

    def get_queryset(self):
        return SiteSetting.objects.all()

    def perform_update(self, serializer):
        setting = serializer.save()
        try:
            from apps.admin_auth.mongo import get_admin_logs_collection
            get_admin_logs_collection().insert_one({
                'admin': self.request.admin_user['username'],
                'action': 'SITE_SETTING_UPDATED',
                'setting_name': setting.name,
                'timestamp': timezone.now(),
            })
        except Exception:
            pass

    def destroy(self, request, *args, **kwargs):
        import uuid
        from apps.undo.models import UNDO_WINDOW_SECONDS, UndoAction

        instance = self.get_object()
        undo_action_id = str(uuid.uuid4())
        msg = f'Setting "{instance.name}" deleted successfully.'
        UndoAction.objects.create(
            action_id=undo_action_id,
            action_type='SITE_SETTING_DELETE',
            admin_username=request.admin_user['username'],
            admin_id=str(request.admin_user.get('_id', '')),
            affected_record_id=str(instance.id),
            affected_record_type='SiteSetting',
            description=msg,
            previous_state={
                'name': instance.name,
                'value': instance.value,
                'description': instance.description,
            },
            restoration_data={'deleted': True},
            expiry_at=timezone.now() + timezone.timedelta(seconds=UNDO_WINDOW_SECONDS),
        )
        try:
            from apps.admin_auth.mongo import get_admin_logs_collection
            get_admin_logs_collection().insert_one({
                'admin': request.admin_user['username'],
                'admin_id': str(request.admin_user.get('_id', '')),
                'action': 'SITE_SETTING_DELETED',
                'setting_name': instance.name,
                'record_type': 'SiteSetting',
                'record_id': str(instance.id),
                'status': 'pending_undo',
                'timestamp': timezone.now(),
            })
        except Exception:
            pass
        instance.delete()
        return Response({
            'message': msg,
            'undo': {'action_id': undo_action_id, 'expires_in_seconds': UNDO_WINDOW_SECONDS},
        }, status=status.HTTP_200_OK)


# ============================================================================
# Social Media Links Views
# ============================================================================

@method_decorator(never_cache, name='dispatch')
class SocialMediaLinkListCreateView(generics.ListCreateAPIView):
    """
    GET  /api/admin-portal/social-links/ - List social media links
    POST /api/admin-portal/social-links/ - Create new link
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]
    serializer_class = SocialMediaLinkSerializer
    pagination_class = SiteContentPagination

    def get_queryset(self):
        queryset = SocialMediaLink.objects.all().order_by('display_order')
        is_active = self.request.query_params.get('is_active')
        if is_active == 'true':
            queryset = queryset.filter(is_active=True)
        elif is_active == 'false':
            queryset = queryset.filter(is_active=False)
        return queryset

    def perform_create(self, serializer):
        link = serializer.save()
        try:
            from apps.admin_auth.mongo import get_admin_logs_collection
            get_admin_logs_collection().insert_one({
                'admin': self.request.admin_user['username'],
                'action': 'SOCIAL_MEDIA_LINK_CREATED',
                'platform': link.platform,
                'timestamp': timezone.now(),
            })
        except Exception:
            pass


@method_decorator(never_cache, name='dispatch')
class SocialMediaLinkDetailView(generics.RetrieveUpdateDestroyAPIView):
    """
    GET    /api/admin-portal/social-links/<pk>/ - Get link details
    PATCH  /api/admin-portal/social-links/<pk>/ - Update link
    DELETE /api/admin-portal/social-links/<pk>/ - Delete link
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]
    serializer_class = SocialMediaLinkSerializer

    def get_queryset(self):
        return SocialMediaLink.objects.all()

    def perform_update(self, serializer):
        link = serializer.save()
        try:
            from apps.admin_auth.mongo import get_admin_logs_collection
            get_admin_logs_collection().insert_one({
                'admin': self.request.admin_user['username'],
                'action': 'SOCIAL_MEDIA_LINK_UPDATED',
                'platform': link.platform,
                'timestamp': timezone.now(),
            })
        except Exception:
            pass

    def destroy(self, request, *args, **kwargs):
        import uuid
        from apps.undo.models import UNDO_WINDOW_SECONDS, UndoAction

        instance = self.get_object()
        undo_action_id = str(uuid.uuid4())
        msg = f'Social link "{instance.platform}" deleted successfully.'
        UndoAction.objects.create(
            action_id=undo_action_id,
            action_type='SOCIAL_LINK_DELETE',
            admin_username=request.admin_user['username'],
            admin_id=str(request.admin_user.get('_id', '')),
            affected_record_id=str(instance.id),
            affected_record_type='SocialMediaLink',
            description=msg,
            previous_state={
                'platform': instance.platform,
                'url': instance.url,
                'display_order': instance.display_order,
                'is_active': instance.is_active,
            },
            restoration_data={'deleted': True},
            expiry_at=timezone.now() + timezone.timedelta(seconds=UNDO_WINDOW_SECONDS),
        )
        try:
            from apps.admin_auth.mongo import get_admin_logs_collection
            get_admin_logs_collection().insert_one({
                'admin': request.admin_user['username'],
                'admin_id': str(request.admin_user.get('_id', '')),
                'action': 'SOCIAL_MEDIA_LINK_DELETED',
                'platform': instance.platform,
                'record_type': 'SocialMediaLink',
                'record_id': str(instance.id),
                'status': 'pending_undo',
                'timestamp': timezone.now(),
            })
        except Exception:
            pass
        instance.delete()
        return Response({
            'message': msg,
            'undo': {'action_id': undo_action_id, 'expires_in_seconds': UNDO_WINDOW_SECONDS},
        }, status=status.HTTP_200_OK)


@method_decorator(never_cache, name='dispatch')
class StoreSettingsAdminView(generics.RetrieveUpdateAPIView):
    """
    GET /api/admin-portal/settings/
    PUT/PATCH /api/admin-portal/settings/
    Database-backed singleton store settings endpoint (protected by RBAC admin_users permission).
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]
    serializer_class = StoreSettingsSerializer

    def get_object(self):
        return StoreSettings.get_solo()

    def update(self, request, *args, **kwargs):
        partial = kwargs.pop('partial', False)
        instance = self.get_object()
        prev_shipping = {
            'default_shipping_charge': f'{instance.default_shipping_charge:.2f}',
            'free_shipping_threshold': f'{instance.free_shipping_threshold:.2f}',
            'free_shipping_enabled': bool(getattr(instance, 'free_shipping_enabled', True)),
            'shipping_is_active': bool(getattr(instance, 'shipping_is_active', True)),
            'estimated_delivery_days': instance.estimated_delivery_days,
        }
        serializer = self.get_serializer(instance, data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)
        updated = serializer.save(updated_by=request.admin_user.get('username', 'admin'))

        from .shipping import build_shipping_information, get_shipping_config, invalidate_shipping_cache
        new_version = invalidate_shipping_cache(updated.updated_at)
        shipping_cfg = get_shipping_config(store_cfg=updated)
        new_shipping = {
            'default_shipping_charge': f'{updated.default_shipping_charge:.2f}',
            'free_shipping_threshold': f'{updated.free_shipping_threshold:.2f}',
            'free_shipping_enabled': bool(getattr(updated, 'free_shipping_enabled', True)),
            'shipping_is_active': bool(getattr(updated, 'shipping_is_active', True)),
            'estimated_delivery_days': updated.estimated_delivery_days,
        }
        shipping_changes = {
            k: {'previous': prev_shipping[k], 'new': new_shipping[k]}
            for k in new_shipping
            if prev_shipping[k] != new_shipping[k]
        }

        try:
            from apps.admin_auth.mongo import get_admin_logs_collection
            log_entry = {
                'admin': request.admin_user.get('username', 'admin'),
                'admin_id': str(request.admin_user.get('_id', '')),
                'action': 'STORE_SETTINGS_UPDATED',
                'updated_fields': sorted(list(serializer.validated_data.keys())),
                'timestamp': timezone.now(),
            }
            if shipping_changes:
                log_entry['shipping_changes'] = shipping_changes
            get_admin_logs_collection().insert_one(log_entry)
        except Exception:
            pass

        payload_settings = self.get_serializer(updated).data
        payload_settings['shipping_version'] = new_version
        payload_settings['shipping_information'] = build_shipping_information(shipping_cfg)
        return Response(
            {
                'message': 'Store settings saved successfully.',
                'settings': payload_settings,
            },
            status=status.HTTP_200_OK,
        )


@method_decorator(never_cache, name='dispatch')
class ContactInquiryListView(generics.ListAPIView):
    """
    GET /api/admin-portal/site-content/inquiries/ - List Contact Us submissions.
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]
    serializer_class = ContactInquirySerializer
    pagination_class = SiteContentPagination

    def get_queryset(self):
        queryset = ContactInquiry.objects.all().order_by('-created_at')
        inquiry_status = self.request.query_params.get('status', '').strip().upper()
        if inquiry_status in ('NEW', 'IN_PROGRESS', 'RESOLVED'):
            queryset = queryset.filter(status=inquiry_status)
        return queryset


@method_decorator(never_cache, name='dispatch')
class ContactInquiryDetailView(generics.RetrieveUpdateAPIView):
    """
    GET/PATCH /api/admin-portal/site-content/inquiries/<pk>/ - Update inquiry status.
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]
    serializer_class = ContactInquirySerializer
    queryset = ContactInquiry.objects.all()


# ============================================================================
# Announcements & Maintenance Notices (Admin CRUD)
# ============================================================================

@method_decorator(never_cache, name='dispatch')
class AnnouncementListCreateView(generics.ListCreateAPIView):
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]
    serializer_class = AnnouncementSerializer
    pagination_class = None

    def get_queryset(self):
        return Announcement.objects.all().order_by('-priority', '-updated_at', '-id')


@method_decorator(never_cache, name='dispatch')
class AnnouncementDetailView(generics.RetrieveUpdateDestroyAPIView):
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]
    serializer_class = AnnouncementSerializer
    queryset = Announcement.objects.all()

    def destroy(self, request, *args, **kwargs):
        from apps.recycle_bin.services import record_recycle_entry
        instance = self.get_object()
        entry = record_recycle_entry(
            item_type='ANNOUNCEMENT',
            original_id=instance.id,
            item_name=instance.title,
            original_section='Announcements',
            deleted_by=request.admin_user.get('username', 'admin'),
            metadata={
                'title': instance.title,
                'content': instance.content,
                'icon': instance.icon,
                'announcement_type': instance.announcement_type,
                'display_location': instance.display_location,
                'is_active': instance.is_active,
                'start_at': instance.start_at.isoformat() if instance.start_at else None,
                'end_at': instance.end_at.isoformat() if instance.end_at else None,
                'scheduled_window_text': instance.scheduled_window_text,
                'priority': instance.priority,
                'link_url': instance.link_url,
                'link_text': instance.link_text,
                'is_dismissible': instance.is_dismissible,
            },
        )
        title = instance.title
        instance.delete()
        return Response({
            'message': f'Announcement "{title}" moved to the Recycle Bin.',
            'recycle_bin_entry_id': entry.id,
        }, status=status.HTTP_200_OK)


# ============================================================================
# Promotional Banners & Offer Ribbons (Admin CRUD)
# ============================================================================

@method_decorator(never_cache, name='dispatch')
class PromotionalBannerListCreateView(generics.ListCreateAPIView):
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]
    serializer_class = PromotionalBannerSerializer
    pagination_class = None

    def get_queryset(self):
        return PromotionalBanner.objects.all().order_by('-priority', '-updated_at', '-id')


@method_decorator(never_cache, name='dispatch')
class PromotionalBannerDetailView(generics.RetrieveUpdateDestroyAPIView):
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]
    serializer_class = PromotionalBannerSerializer
    queryset = PromotionalBanner.objects.all()

    def destroy(self, request, *args, **kwargs):
        from apps.recycle_bin.services import record_recycle_entry
        instance = self.get_object()
        label = instance.title or instance.promo_text[:80]
        entry = record_recycle_entry(
            item_type='BANNER',
            original_id=instance.id,
            item_name=label,
            original_section='Promotional Banners',
            deleted_by=request.admin_user.get('username', 'admin'),
            metadata={
                'title': instance.title,
                'promo_text': instance.promo_text,
                'link_url': instance.link_url,
                'link_text': instance.link_text,
                'display_location': instance.display_location,
                'bg_style': instance.bg_style,
                'is_active': instance.is_active,
                'priority': instance.priority,
                'start_at': instance.start_at.isoformat() if instance.start_at else None,
                'end_at': instance.end_at.isoformat() if instance.end_at else None,
                'timer_enabled': instance.timer_enabled,
                'expires_at': instance.expires_at.isoformat() if instance.expires_at else None,
                'hide_when_expired': instance.hide_when_expired,
            },
        )
        instance.delete()
        return Response({
            'message': f'Banner "{label}" moved to the Recycle Bin.',
            'recycle_bin_entry_id': entry.id,
        }, status=status.HTTP_200_OK)