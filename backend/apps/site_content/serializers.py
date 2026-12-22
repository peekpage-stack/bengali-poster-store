"""
Site Content Serializers
-----------------------
Handles validation and serialization for website content management.
"""

from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from rest_framework import serializers
from .models import ContactInquiry, SiteContent, SiteSetting, SocialMediaLink, StoreSettings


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
