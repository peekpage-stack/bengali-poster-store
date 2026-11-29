"""
Site Content Serializers
-----------------------
Handles validation and serialization for website content management.
"""

from rest_framework import serializers
from .models import SiteContent, SiteSetting, SocialMediaLink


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
        valid_platforms = ['facebook', 'instagram', 'twitter', 'youtube', 'linkedin', 'tiktok']
        if value.lower() not in valid_platforms:
            raise serializers.ValidationError(
                f"Invalid platform. Must be one of: {', '.join(valid_platforms)}"
            )
        return value.lower()