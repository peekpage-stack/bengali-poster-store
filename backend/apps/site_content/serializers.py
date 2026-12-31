"""
Site Content Serializers
-----------------------
Handles validation and serialization for website content management.
"""

from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from rest_framework import serializers
from .models import (
    Announcement,
    ContactInquiry,
    PromotionalBanner,
    SiteContent,
    SiteSetting,
    SocialMediaLink,
    StoreSettings,
)


class SiteContentSerializer(serializers.ModelSerializer):
    """
    Serializer for SiteContent model.
    """

    class Meta:
        model = SiteContent
        fields = [
            'id',
            'key',
            'title_en',
            'title_bn',
            'content_en',
            'content_bn',
            'is_published',
            'effective_date',
            'updated_at',
        ]
        read_only_fields = ['id', 'updated_at']


class SiteContentCreateUpdateSerializer(serializers.ModelSerializer):
    """
    Serializer for creating/updating site content.
    """

    class Meta:
        model = SiteContent
        fields = [
            'key',
            'title_en',
            'title_bn',
            'content_en',
            'content_bn',
            'is_published',
            'effective_date',
        ]

    def validate_key(self, value):
        """Ensure key is lowercase with underscores."""
        import re
        if not re.match(r'^[a-z][a-z0-9_]*$', value):
            raise serializers.ValidationError(
                "Key must start with lowercase letter and contain only lowercase letters, numbers, and underscores."
            )
        return value.lower()


class SiteSettingSerializer(serializers.ModelSerializer):
    """
    Serializer for SiteSetting model.
    """

    class Meta:
        model = SiteSetting
        fields = ['id', 'name', 'value', 'description']
        read_only_fields = ['id']


class SocialMediaLinkSerializer(serializers.ModelSerializer):
    """
    Serializer for SocialMediaLink model.
    """

    class Meta:
        model = SocialMediaLink
        fields = [
            'id',
            'platform',
            'url',
            'display_order',
            'is_active',
        ]
        read_only_fields = ['id']

    def validate_url(self, value):
        """Ensure URL uses https."""
        if not value.startswith('https://'):
            raise serializers.ValidationError("URL must use HTTPS.")
        return value

    def validate_platform(self, value):
        """Validate platform is known."""
        valid_platforms = ['facebook', 'instagram', 'twitter', 'youtube', 'linkedin', 'tiktok', 'whatsapp']
        if value.lower() not in valid_platforms:
            raise serializers.ValidationError(
                f"Invalid platform. Must be one of: {', '.join(valid_platforms)}"
            )
        return value.lower()


class ContactInquirySerializer(serializers.ModelSerializer):
    """
    Admin serializer for customer Contact Us submissions.
    """

    class Meta:
        model = ContactInquiry
        fields = [
            'id',
            'full_name',
            'email',
            'order_id',
            'subject',
            'message',
            'status',
            'created_at',
        ]
        read_only_fields = ['id', 'full_name', 'email', 'order_id', 'subject', 'message', 'created_at']


class StoreSettingsSerializer(serializers.ModelSerializer):
    """
    Serializer for singleton StoreSettings.
    Validates numeric ranges, timezone, logo URL, and GST rules.
    Never exposes any backend secrets or credentials.
    """

    class Meta:
        model = StoreSettings
        fields = [
            'store_name',
            'store_tagline',
            'store_description',
            'logo_url',
            'contact_email',
            'contact_phone',
            'whatsapp_number',
            'store_address',
            'business_hours',
            'currency_code',
            'currency_symbol',
            'timezone_name',
            'date_format',
            'gst_enabled',
            'gst_number',
            'tax_percentage',
            'tax_inclusive',
            'invoice_prefix',
            'invoice_footer_note',
            'default_shipping_charge',
            'free_shipping_threshold',
            'free_shipping_enabled',
            'shipping_is_active',
            'estimated_delivery_days',
            'order_id_prefix',
            'minimum_order_amount',
            'cod_enabled',
            'cod_max_order_amount',
            'cancellation_window_hours',
            'email_sender_name',
            'email_sender_address',
            'email_notifications_enabled',
            'updated_by',
            'updated_at',
        ]
        read_only_fields = ['updated_by', 'updated_at']

    def validate_store_name(self, value):
        cleaned = str(value or '').strip()
        if not cleaned:
            raise serializers.ValidationError('Store name cannot be empty.')
        return cleaned

    def validate_logo_url(self, value):
        cleaned = str(value or '').strip()
        if not cleaned:
            return ''
        if not (cleaned.startswith('https://') or cleaned.startswith('http://') or cleaned.startswith('/')):
            raise serializers.ValidationError('Logo URL must start with https://, http://, or /.')
        return cleaned

    def validate_timezone_name(self, value):
        cleaned = str(value or '').strip()
        try:
            ZoneInfo(cleaned)
        except (ZoneInfoNotFoundError, KeyError, ValueError):
            raise serializers.ValidationError('Enter a valid IANA timezone (e.g., Asia/Kolkata).')
        return cleaned

    def validate_tax_percentage(self, value):
        if value < 0 or value > 100:
            raise serializers.ValidationError('Tax percentage must be between 0 and 100.')
        return value

    def validate_default_shipping_charge(self, value):
        if value < 0:
            raise serializers.ValidationError('Shipping charge cannot be negative.')
        return value

    def validate_free_shipping_threshold(self, value):
        if value < 0:
            raise serializers.ValidationError('Free shipping threshold cannot be negative.')
        return value

    def validate_minimum_order_amount(self, value):
        if value < 0:
            raise serializers.ValidationError('Minimum order amount cannot be negative.')
        return value

    def validate_cod_max_order_amount(self, value):
        if value < 0:
            raise serializers.ValidationError('COD maximum order amount cannot be negative.')
        return value

    def validate_invoice_prefix(self, value):
        cleaned = str(value or '').strip()
        if not cleaned:
            raise serializers.ValidationError('Invoice prefix cannot be empty.')
        return cleaned

    def validate_order_id_prefix(self, value):
        cleaned = str(value or '').strip()
        if not cleaned:
            raise serializers.ValidationError('Order ID prefix cannot be empty.')
        return cleaned

    def validate(self, attrs):
        gst_enabled = attrs.get('gst_enabled', getattr(self.instance, 'gst_enabled', False))
        gst_number = str(attrs.get('gst_number', getattr(self.instance, 'gst_number', '')) or '').strip()
        if gst_enabled and not gst_number:
            raise serializers.ValidationError({'gst_number': 'GST number is required when GST is enabled.'})
        return attrs


def _validate_safe_link_url(value):
    cleaned = str(value or '').strip()
    if not cleaned:
        return ''
    if cleaned.startswith('/') or cleaned.startswith('https://') or cleaned.startswith('http://'):
        return cleaned
    raise serializers.ValidationError('Link URL must start with https://, http://, or /.')


class AnnouncementSerializer(serializers.ModelSerializer):
    image_url = serializers.SerializerMethodField()
    remove_image = serializers.BooleanField(write_only=True, required=False, default=False)
    type_display = serializers.CharField(source='get_announcement_type_display', read_only=True)
    location_display = serializers.CharField(source='get_display_location_display', read_only=True)

    class Meta:
        model = Announcement
        fields = [
            'id',
            'title',
            'content',
            'icon',
            'image',
            'image_url',
            'remove_image',
            'announcement_type',
            'type_display',
            'display_location',
            'location_display',
            'is_active',
            'start_at',
            'end_at',
            'scheduled_window_text',
            'priority',
            'link_url',
            'link_text',
            'is_dismissible',
            'created_at',
            'updated_at',
        ]
        read_only_fields = ['id', 'image_url', 'type_display', 'location_display', 'created_at', 'updated_at']

    def get_image_url(self, obj):
        if not obj.image:
            return None
        try:
            url = obj.image.url
        except ValueError:
            return None
        request = self.context.get('request')
        return request.build_absolute_uri(url) if request is not None else url

    def validate_link_url(self, value):
        return _validate_safe_link_url(value)

    def validate(self, attrs):
        start_at = attrs.get('start_at', getattr(self.instance, 'start_at', None))
        end_at = attrs.get('end_at', getattr(self.instance, 'end_at', None))
        if start_at and end_at and end_at <= start_at:
            raise serializers.ValidationError({'end_at': 'End date/time must be after start date/time.'})
        return attrs

    def create(self, validated_data):
        validated_data.pop('remove_image', None)
        return super().create(validated_data)

    def update(self, instance, validated_data):
        remove_img = validated_data.pop('remove_image', False)
        if remove_img and 'image' not in validated_data:
            instance.image = None
        return super().update(instance, validated_data)


class PromotionalBannerSerializer(serializers.ModelSerializer):
    location_display = serializers.CharField(source='get_display_location_display', read_only=True)
    style_display = serializers.CharField(source='get_bg_style_display', read_only=True)
    is_expired = serializers.SerializerMethodField()

    class Meta:
        model = PromotionalBanner
        fields = [
            'id',
            'title',
            'promo_text',
            'link_url',
            'link_text',
            'display_location',
            'location_display',
            'bg_style',
            'style_display',
            'is_active',
            'priority',
            'start_at',
            'end_at',
            'timer_enabled',
            'expires_at',
            'hide_when_expired',
            'is_expired',
            'created_at',
            'updated_at',
        ]
        read_only_fields = ['id', 'location_display', 'style_display', 'is_expired', 'created_at', 'updated_at']

    def get_is_expired(self, obj):
        from django.utils import timezone
        now = timezone.now()
        if obj.end_at and obj.end_at <= now:
            return True
        if obj.timer_enabled and obj.expires_at and obj.expires_at <= now:
            return True
        return False

    def validate_link_url(self, value):
        return _validate_safe_link_url(value)

    def validate(self, attrs):
        start_at = attrs.get('start_at', getattr(self.instance, 'start_at', None))
        end_at = attrs.get('end_at', getattr(self.instance, 'end_at', None))
        timer_enabled = attrs.get('timer_enabled', getattr(self.instance, 'timer_enabled', False))
        expires_at = attrs.get('expires_at', getattr(self.instance, 'expires_at', None))
        if start_at and end_at and end_at <= start_at:
            raise serializers.ValidationError({'end_at': 'End date/time must be after start date/time.'})
        if timer_enabled and not expires_at:
            raise serializers.ValidationError({'expires_at': 'Expiration date/time is required when countdown timer is enabled.'})
        return attrs
