"""
Poster Serializers
------------------
Handles validation and serialization for:
1. Public storefront listings and detail inspection[cite: 1].
2. Administrative multipart/form-data creation and updates (including single image uploads)[cite: 1].
"""

import warnings

from PIL import Image, UnidentifiedImageError
from rest_framework import serializers
from django.conf import settings
from .models import Poster


class PosterSerializer(serializers.ModelSerializer):
    """
    Public and Admin Serializer for Poster records[cite: 1].
    Transforms PostgreSQL database fields into JSON and validates incoming payloads[cite: 1].
    """

    # Returns the human-readable display label alongside the choice key
    category_display = serializers.CharField(
        source='get_category_display',
        read_only=True
    )

    # Absolute URL for the image so React clients can resolve it directly
    image_url = serializers.SerializerMethodField()

    class Meta:
        model = Poster
        fields = [
            'id',
            'title',
            'bengali_title',
            'description',
            'category',
            'category_display',
            'image',
            'image_url',
            'base_price',
            'stock',
            'is_active',
            'created_at',
            'updated_at',
        ]
        read_only_fields = ['id', 'created_at', 'updated_at']

    def get_image_url(self, obj):
        """
        Builds a fully-qualified image URL if a request context is available,
        otherwise falls back to the relative media URI.
        """
        if not obj.image:
            return None
        request = self.context.get('request')
        if request is not None:
            return request.build_absolute_uri(obj.image.url)
        return obj.image.url

    def validate_base_price(self, value):
        """
        Ensures the base selling price is strictly greater than 0.
        """
        if value <= 0:
            raise serializers.ValidationError("Base price must be greater than zero.")
        return value

    def validate_stock(self, value):
        """
        Ensures inventory count is non-negative.
        """
        if value < 0:
            raise serializers.ValidationError("Stock count cannot be negative.")
        return value

    def validate_image(self, value):
        if value.size > settings.MAX_PRODUCT_IMAGE_BYTES:
            raise serializers.ValidationError('The image exceeds the maximum upload size.')

        try:
            value.seek(0)
            with warnings.catch_warnings():
                warnings.simplefilter('error', Image.DecompressionBombWarning)
                with Image.open(value) as image:
                    if image.format not in {'JPEG', 'PNG', 'WEBP'}:
                        raise serializers.ValidationError(
                            'Only JPEG, PNG, and WebP images are supported.'
                        )
                    width, height = image.size
                    if width * height > settings.MAX_PRODUCT_IMAGE_PIXELS:
                        raise serializers.ValidationError(
                            'The image dimensions exceed the maximum pixel count.'
                        )
                    image.verify()
        except serializers.ValidationError:
            raise
        except (UnidentifiedImageError, OSError, Image.DecompressionBombError, Image.DecompressionBombWarning) as error:
            raise serializers.ValidationError(
                'Upload a valid JPEG, PNG, or WebP image.'
            ) from error
        finally:
            value.seek(0)
        return value