"""
Poster Serializers
------------------
Handles validation and serialization for:
1. Public storefront listings and detail inspection[cite: 1].
2. Administrative multipart/form-data creation and updates (including single image uploads)[cite: 1].
"""

import json
import warnings

from PIL import Image, UnidentifiedImageError
from rest_framework import serializers
from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.utils.text import slugify
from .models import Poster, PosterSizePricing, PosterPricingTier, Category, Collection, CollectionItem
from .pricing_service import (
    PricingValidationError,
    serialize_size_pricings,
    sync_poster_pricing,
    validate_size_pricings_payload,
)
from utils.security_validation import validate_uploaded_image, sanitize_text, sanitize_filename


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
            'updated_at',
        ]
        read_only_fields = ['id', 'product_count', 'created_at', 'updated_at']

    def get_product_count(self, obj):
        only_active = bool(self.context.get('public_only', False))
        qs = Poster.objects.filter(
            Q(categories=obj) | Q(category_fk=obj) | Q(category__iexact=obj.name_en),
            is_archived=False,
        )
        if only_active:
            qs = qs.filter(is_active=True)
        return qs.distinct().count()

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
            'id',
            'name_en',
            'name_bn',
            'slug',
            'description',
            'thumbnail',
            'display_order',
            'is_active',
            'created_at',
            'updated_at',
        ]
        read_only_fields = ['id', 'created_at', 'updated_at']

    def validate_thumbnail(self, value):
        if value:
            validate_uploaded_image(
                value,
                max_bytes=settings.MAX_PRODUCT_IMAGE_BYTES,
                max_pixels=settings.MAX_PRODUCT_IMAGE_PIXELS,
            )
            value.name = sanitize_filename(value.name)
        return value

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

    # Modern category relationship fields (primary FK + multi-category M2M)
    category_fk = serializers.PrimaryKeyRelatedField(
        queryset=Category.objects.all(),
        required=False,
        allow_null=True,
    )
    categories = serializers.PrimaryKeyRelatedField(
        queryset=Category.objects.all(),
        many=True,
        required=False,
    )
    category_details = serializers.SerializerMethodField()

    # Collection relationships
    collections = serializers.PrimaryKeyRelatedField(
        many=True,
        read_only=True,
        source='collection_items'
    )

    # Dynamic poster sizing & bulk pricing configuration
    size_pricings = serializers.SerializerMethodField()
    available_sizes = serializers.SerializerMethodField()
    starting_price = serializers.SerializerMethodField()
    pricing_config = serializers.JSONField(write_only=True, required=False)
    confirm_unusual_pricing = serializers.BooleanField(write_only=True, required=False, default=False)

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
            'categories',
            'category_details',
            'image',
            'image_url',
            'image_alt',
            'base_price',
            'mrp',
            'cost_price',
            'discount_pct',
            'starting_price',
            'pricing_mode',
            'bulk_discount_enabled',
            'allow_individual_purchase',
            'allow_bulk_purchase',
            'size_pricings',
            'available_sizes',
            'pricing_config',
            'confirm_unusual_pricing',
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
        read_only_fields = [
            'id',
            'created_at',
            'updated_at',
            'category_display',
            'category_details',
            'discount_pct',
            'size_pricings',
            'available_sizes',
            'starting_price',
        ]

    def _is_admin_context(self):
        return bool(self.context.get('include_disabled_pricing', False))

    def _has_size_pricings_attr(self, obj):
        return hasattr(obj, 'size_pricings') and hasattr(obj.size_pricings, 'all')

    def get_category_details(self, obj):
        if not getattr(obj, 'pk', None):
            return []
        public_only = not self._is_admin_context()
        cats = list(obj.categories.all())
        if not cats and obj.category_fk_id and obj.category_fk:
            cats = [obj.category_fk]
        if public_only:
            cats = [c for c in cats if c.is_active]
        return [
            {
                'id': c.id,
                'name_en': c.name_en,
                'name_bn': c.name_bn,
                'slug': c.slug,
                'is_active': c.is_active,
            }
            for c in cats
        ]

    def get_size_pricings(self, obj):
        if not getattr(obj, 'pk', None) or not self._has_size_pricings_attr(obj):
            return []
        try:
            return serialize_size_pricings(
                obj,
                include_disabled=self._is_admin_context(),
                global_grouped=self.context.get('global_grouped'),
            )
        except Exception:
            return []

    def get_available_sizes(self, obj):
        pricings = self.get_size_pricings(obj)
        enabled = [entry['size'] for entry in pricings if entry.get('is_enabled')]
        if enabled:
            return enabled
        return ['A4']

    def get_starting_price(self, obj):
        pricings = self.get_size_pricings(obj)
        enabled = [entry for entry in pricings if entry.get('is_enabled')]
        if enabled:
            from decimal import Decimal
            return f"{min(Decimal(entry['base_price']) for entry in enabled):.2f}"
        if obj.base_price is not None:
            return f"{obj.base_price}"
        return None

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

    def validate_title(self, value):
        return sanitize_text(value, max_length=255)

    def validate_bengali_title(self, value):
        return sanitize_text(value, max_length=255)

    def validate_description(self, value):
        return sanitize_text(value)

    def validate_image(self, value):
        return validate_uploaded_image(
            value,
            max_bytes=settings.MAX_PRODUCT_IMAGE_BYTES,
            max_pixels=settings.MAX_PRODUCT_IMAGE_PIXELS
        )

    def to_internal_value(self, data):
        # Support JSON-encoded `size_pricings` or `pricing_config` sent via multipart/form-data
        if hasattr(data, 'get') and 'size_pricings' in data and 'pricing_config' not in data:
            mutable = data.copy()
            mutable['pricing_config'] = data.get('size_pricings')
            data = mutable
        if hasattr(data, 'get') and isinstance(data.get('pricing_config'), str):
            raw_str = data.get('pricing_config').strip()
            if raw_str:
                try:
                    parsed = json.loads(raw_str)
                except ValueError:
                    raise serializers.ValidationError({'size_pricings': 'Pricing configuration must be valid JSON.'})
                mutable = data.copy()
                # QueryDict.setlist avoids character-splitting if assigned directly
                if hasattr(mutable, 'setlist'):
                    mutable = {k: (mutable.getlist(k)[0] if len(mutable.getlist(k)) == 1 else mutable.getlist(k)) for k in mutable.keys()}
                mutable['pricing_config'] = parsed
                data = mutable
        if hasattr(data, 'get') and 'categories' in data and isinstance(data.get('categories'), str):
            raw_cats = data.get('categories').strip()
            mutable = data.copy()
            if hasattr(mutable, 'setlist'):
                mutable = {k: (mutable.getlist(k)[0] if len(mutable.getlist(k)) == 1 else mutable.getlist(k)) for k in mutable.keys()}
            if not raw_cats:
                mutable['categories'] = []
            elif raw_cats.startswith('['):
                try:
                    parsed_cats = json.loads(raw_cats)
                except ValueError:
                    raise serializers.ValidationError({'categories': 'Categories must be a valid list of IDs.'})
                mutable['categories'] = parsed_cats
            else:
                parts = [p.strip() for p in raw_cats.split(',') if p.strip()]
                if not all(p.isdigit() for p in parts):
                    raise serializers.ValidationError({'categories': 'Invalid category ID in list.'})
                mutable['categories'] = [int(p) for p in parts]
            data = mutable
        return super().to_internal_value(data)

    def validate(self, attrs):
        pricing_config = attrs.get('pricing_config')
        confirm_unusual = bool(attrs.pop('confirm_unusual_pricing', False))
        self._confirm_unusual_pricing = confirm_unusual
        if pricing_config is not None:
            try:
                validate_size_pricings_payload(
                    pricing_config,
                    confirm_unusual_pricing=confirm_unusual,
                )
            except PricingValidationError as exc:
                payload = {'size_pricings': exc.detail, 'code': exc.code}
                if exc.warnings:
                    payload['warnings'] = exc.warnings
                raise serializers.ValidationError(payload)
        return attrs

    def create(self, validated_data):
        pricing_config = validated_data.pop('pricing_config', None)
        assigned_categories = validated_data.pop('categories', None)
        confirm_unusual = bool(validated_data.pop('confirm_unusual_pricing', getattr(self, '_confirm_unusual_pricing', False)))
        with transaction.atomic():
            poster = super().create(validated_data)
            if assigned_categories is not None:
                poster.categories.set(assigned_categories)
                if assigned_categories and not poster.category_fk_id:
                    first_cat = assigned_categories[0]
                    poster.category_fk = first_cat
                    poster.category = first_cat.name_en
                    poster.save(update_fields=['category_fk', 'category', 'updated_at'])
            elif poster.category_fk_id:
                poster.categories.add(poster.category_fk_id)
            if pricing_config is not None:
                sync_poster_pricing(
                    poster,
                    pricing_config,
                    pricing_mode=poster.pricing_mode,
                    bulk_discount_enabled=poster.bulk_discount_enabled,
                    allow_individual_purchase=poster.allow_individual_purchase,
                    allow_bulk_purchase=poster.allow_bulk_purchase,
                    confirm_unusual_pricing=confirm_unusual,
                )
            return poster

    def update(self, instance, validated_data):
        pricing_config = validated_data.pop('pricing_config', None)
        assigned_categories = validated_data.pop('categories', None)
        confirm_unusual = bool(validated_data.pop('confirm_unusual_pricing', getattr(self, '_confirm_unusual_pricing', False)))
        with transaction.atomic():
            poster = super().update(instance, validated_data)
            if assigned_categories is not None:
                poster.categories.set(assigned_categories)
                if assigned_categories:
                    primary = assigned_categories[0]
                    poster.category_fk = primary
                    poster.category = primary.name_en
                else:
                    poster.category_fk = None
                poster.save(update_fields=['category_fk', 'category', 'updated_at'])
            if pricing_config is not None:
                sync_poster_pricing(
                    poster,
                    pricing_config,
                    pricing_mode=poster.pricing_mode,
                    bulk_discount_enabled=poster.bulk_discount_enabled,
                    allow_individual_purchase=poster.allow_individual_purchase,
                    allow_bulk_purchase=poster.allow_bulk_purchase,
                    confirm_unusual_pricing=confirm_unusual,
                )
            return poster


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