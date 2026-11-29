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
from django.utils.text import slugify
from .models import Poster, Category, Collection, CollectionItem


class CategorySerializer(serializers.ModelSerializer):
    """
    Serializer for Category model.
    Used in admin panel for category management and API responses.
    """

    product_count = serializers.SerializerMethodField()
    thumbnail_url = serializers.SerializerMethodField()

    class Meta:
        model = Category
        fields = [
            'id',
            'name_en',
            'name_bn',
            'slug',
            'description',
            'thumbnail',
            'thumbnail_url',
            'display_order',
            'is_active',
            'product_count',
            'created_at',
        ]
        read_only_fields = ['id', 'product_count', 'created_at']

    def get_product_count(self, obj):
        return obj.posters.filter(is_archived=False).count()

    def get_thumbnail_url(self, obj):
        if not obj.thumbnail:
            return None
        request = self.context.get('request')
        if request is not None:
            return request.build_absolute_uri(obj.thumbnail.url)
        return obj.thumbnail.url


class CategoryCreateUpdateSerializer(serializers.ModelSerializer):
    """
    Serializer for creating and updating categories.
    """

    slug = serializers.SlugField(required=False, allow_blank=True)

    class Meta:
        model = Category
        fields = [
            'name_en',
            'name_bn',
            'slug',
            'description',
            'thumbnail',
            'display_order',
            'is_active',
        ]

    def validate(self, attrs):
        if not attrs.get('slug'):
            base_slug = slugify(attrs.get('name_en', ''))
            attrs['slug'] = base_slug or 'category'
        return attrs


class CollectionItemDetailSerializer(serializers.ModelSerializer):
    poster_title = serializers.CharField(source='poster.title', read_only=True)
    poster_bengali_title = serializers.CharField(source='poster.bengali_title', read_only=True)
    image_url = serializers.SerializerMethodField()
    price = serializers.DecimalField(source='poster.base_price', max_digits=10, decimal_places=2, read_only=True)
    stock = serializers.IntegerField(source='poster.stock', read_only=True)

    class Meta:
        model = CollectionItem
        fields = [
            'id',
            'poster',
            'poster_title',
            'poster_bengali_title',
            'image_url',
            'price',
            'stock',
            'display_order',
        ]

    def get_image_url(self, obj):
        if not obj.poster.image:
            return None
        request = self.context.get('request')
        if request is not None:
            return request.build_absolute_uri(obj.poster.image.url)
        return obj.poster.image.url


class CollectionSerializer(serializers.ModelSerializer):
    """
    Serializer for Collection model.
    """

    items_count = serializers.SerializerMethodField()
    rule_type_display = serializers.CharField(source='get_rule_type_display', read_only=True)
    items = CollectionItemDetailSerializer(many=True, read_only=True)
    product_ids = serializers.SerializerMethodField()

    class Meta:
        model = Collection
        fields = [
            'id',
            'name_en',
            'name_bn',
            'slug',
            'rule_type',
            'rule_type_display',
            'rule_value',
            'display_order',
            'is_active',
            'description',
            'items_count',
            'items',
            'product_ids',
            'created_at',
        ]
        read_only_fields = ['id', 'items_count', 'created_at']

    def get_items_count(self, obj):
        return obj.items.count()

    def get_product_ids(self, obj):
        return list(obj.items.values_list('poster_id', flat=True))


class CollectionCreateUpdateSerializer(serializers.ModelSerializer):
    """
    Serializer for creating and updating collections.
    """

    slug = serializers.SlugField(required=False, allow_blank=True)
    product_ids = serializers.ListField(
        child=serializers.IntegerField(),
        required=False,
        allow_empty=True,
        write_only=True,
        help_text="List of product IDs to add to the collection."
    )

    class Meta:
        model = Collection
        fields = [
            'name_en',
            'name_bn',
            'slug',
            'rule_type',
            'rule_value',
            'display_order',
            'is_active',
            'description',
            'product_ids',
        ]

    def validate(self, attrs):
        if not attrs.get('slug'):
            base_slug = slugify(attrs.get('name_en', ''))
            attrs['slug'] = base_slug or 'collection'
        return attrs

    def create(self, validated_data):
        product_ids = validated_data.pop('product_ids', [])
        collection = Collection.objects.create(**validated_data)
        if product_ids:
            for idx, poster_id in enumerate(product_ids):
                CollectionItem.objects.create(
                    collection=collection,
                    poster_id=poster_id,
                    display_order=idx
                )
        return collection

    def update(self, instance, validated_data):
        product_ids = validated_data.pop('product_ids', None)
        if product_ids is not None:
            instance.items.all().delete()
            for idx, poster_id in enumerate(product_ids):
                CollectionItem.objects.create(
                    collection=instance,
                    poster_id=poster_id,
                    display_order=idx
                )
        return super().update(instance, validated_data)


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

    # Computed discount percentage (MRP vs selling price)
    discount_pct = serializers.SerializerMethodField()

    # Modern category relationship fields
    category_fk = serializers.PrimaryKeyRelatedField(
        queryset=Category.objects.all(),
        required=False,
        allow_null=True,
    )

    # Collection relationships
    collections = serializers.PrimaryKeyRelatedField(
        many=True,
        read_only=True,
        source='collection_items'
    )

    class Meta:
        model = Poster
        fields = [
            'id',
            'title',
            'bengali_title',
            'description',
            'description_bn',
            'sku',
            'tags',
            'category',
            'category_display',
            'category_fk',
            'image',
            'image_url',
            'image_alt',
            'base_price',
            'mrp',
            'cost_price',
            'discount_pct',
            'stock',
            'low_stock_threshold',
            'is_active',
            'is_archived',
            'is_featured',
            'is_new_arrival',
            'is_best_seller',
            'collections',
            'created_at',
            'updated_at',
        ]
        read_only_fields = ['id', 'created_at', 'updated_at', 'category_display', 'discount_pct']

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

    def get_discount_pct(self, obj):
        """
        Returns the discount percentage relative to MRP.
        If MRP is not set or equals base_price, returns None.
        """
        try:
            if obj.mrp is not None and obj.base_price is not None:
                mrp = float(obj.mrp)
                price = float(obj.base_price)
                if mrp > 0 and price < mrp:
                    return round((1 - price / mrp) * 100)
        except (ValueError, TypeError):
            pass
        return None

    def validate_base_price(self, value):
        """
        Ensures the base selling price is strictly greater than 0.
        """
        if value <= 0:
            raise serializers.ValidationError("Base price must be greater than zero.")
        return value

    def validate_mrp(self, value):
        if value is not None and value <= 0:
            raise serializers.ValidationError("MRP must be greater than zero.")
        return value

    def validate_cost_price(self, value):
        if value is not None and value <= 0:
            raise serializers.ValidationError("Cost price must be greater than zero.")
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


class CollectionItemSerializer(serializers.ModelSerializer):
    """
    Serializer for CollectionItem model (many-to-many through).
    """

    poster_title = serializers.CharField(source='poster.title', read_only=True)

    class Meta:
        model = CollectionItem
        fields = [
            'id',
            'collection',
            'poster',
            'poster_title',
            'display_order',
            'created_at',
        ]
        read_only_fields = ['id', 'poster_title', 'created_at']