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
from .models import (
    Poster,
    PosterSizePricing,
    PosterPricingTier,
    Category,
    Collection,
    CollectionItem,
    GlobalPricingProfile,
    ProductMaterial,
    ProductCustomPricingOption,
)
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
        if hasattr(obj, 'annotated_product_count'):
            return int(obj.annotated_product_count or 0)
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
    remove_thumbnail = serializers.BooleanField(write_only=True, required=False, default=False)

    class Meta:
        model = Category
        fields = [
            'id',
            'name_en',
            'name_bn',
            'slug',
            'description',
            'thumbnail',
            'remove_thumbnail',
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
        if not attrs.get('slug') and not getattr(self, 'instance', None):
            base_slug = slugify(attrs.get('name_en', ''))
            attrs['slug'] = base_slug or 'category'
        elif 'slug' in attrs and not attrs.get('slug'):
            source_name = attrs.get('name_en') or (self.instance.name_en if self.instance else 'category')
            attrs['slug'] = slugify(source_name) or 'category'
        return attrs

    def create(self, validated_data):
        validated_data.pop('remove_thumbnail', None)
        return super().create(validated_data)

    def update(self, instance, validated_data):
        remove_thumb = validated_data.pop('remove_thumbnail', False)
        if remove_thumb and 'thumbnail' not in validated_data:
            instance.thumbnail = None
        return super().update(instance, validated_data)


class CollectionItemDetailSerializer(serializers.ModelSerializer):
    poster_title = serializers.CharField(source='poster.title', read_only=True)
    poster_bengali_title = serializers.CharField(source='poster.bengali_title', read_only=True)
    image_url = serializers.SerializerMethodField()
    framed_image_url = serializers.SerializerMethodField()
    price = serializers.DecimalField(source='poster.base_price', max_digits=10, decimal_places=2, read_only=True)
    stock = serializers.IntegerField(source='poster.stock', read_only=True)
    is_active = serializers.BooleanField(source='poster.is_active', read_only=True)
    is_archived = serializers.BooleanField(source='poster.is_archived', read_only=True)
    custom_materials = serializers.PrimaryKeyRelatedField(many=True, read_only=True)
    custom_material_details = serializers.SerializerMethodField()

    class Meta:
        model = CollectionItem
        fields = [
            'id',
            'poster',
            'poster_title',
            'poster_bengali_title',
            'image_url',
            'framed_image_url',
            'price',
            'stock',
            'is_active',
            'is_archived',
            'display_order',
            'custom_price',
            'custom_unframed_price',
            'custom_framed_price',
            'custom_size_prices',
            'custom_options',
            'custom_description',
            'custom_materials',
            'custom_material_details',
            'discount_percent',
        ]

    def _abs(self, f):
        if not f:
            return None
        try:
            url = f.url
        except ValueError:
            return None
        request = self.context.get('request')
        return request.build_absolute_uri(url) if request is not None else url

    def get_image_url(self, obj):
        return self._abs(obj.poster.image)

    def get_framed_image_url(self, obj):
        return self._abs(getattr(obj.poster, 'framed_image', None))

    def get_custom_material_details(self, obj):
        return [
            {'id': m.id, 'name': m.name, 'description': m.description}
            for m in obj.custom_materials.all()
        ]


class CollectionSerializer(serializers.ModelSerializer):
    """
    Serializer for Collection model, including independent bundle metadata and collage previews.
    """

    items_count = serializers.SerializerMethodField()
    rule_type_display = serializers.CharField(source='get_rule_type_display', read_only=True)
    items = CollectionItemDetailSerializer(many=True, read_only=True)
    product_ids = serializers.SerializerMethodField()
    thumbnail_url = serializers.SerializerMethodField()
    banner_url = serializers.SerializerMethodField()
    preview_images = serializers.SerializerMethodField()
    bundle_materials = serializers.PrimaryKeyRelatedField(many=True, read_only=True)
    bundle_material_details = serializers.SerializerMethodField()
    original_total_price = serializers.SerializerMethodField()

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
            'is_featured',
            'show_on_home',
            'description',
            'bundle_description',
            'thumbnail',
            'thumbnail_url',
            'banner',
            'banner_url',
            'preview_images',
            'discount_percent',
            'is_bundle',
            'bundle_price',
            'bundle_size_prices',
            'allow_framed',
            'allow_unframed',
            'bundle_materials',
            'bundle_material_details',
            'original_total_price',
            'items_count',
            'items',
            'product_ids',
            'created_at',
            'updated_at',
        ]
        read_only_fields = ['id', 'items_count', 'created_at', 'updated_at']

    def get_items_count(self, obj):
        return obj.items.count()

    def get_product_ids(self, obj):
        return list(obj.items.order_by('display_order', 'id').values_list('poster_id', flat=True))

    def _build_url(self, file_field):
        if not file_field:
            return None
        try:
            url = file_field.url
        except ValueError:
            return None
        request = self.context.get('request')
        return request.build_absolute_uri(url) if request is not None else url

    def get_thumbnail_url(self, obj):
        return self._build_url(obj.thumbnail)

    def get_banner_url(self, obj):
        return self._build_url(obj.banner)

    def get_preview_images(self, obj):
        urls = []
        for ci in obj.items.select_related('poster').order_by('display_order', 'id')[:6]:
            u = self._build_url(ci.poster.image)
            if u:
                urls.append(u)
        return urls

    def get_bundle_material_details(self, obj):
        return [
            {'id': m.id, 'name': m.name, 'description': m.description}
            for m in obj.bundle_materials.all()
        ]

    def get_original_total_price(self, obj):
        from decimal import Decimal
        total = Decimal('0.00')
        for ci in obj.items.select_related('poster').all():
            total += ci.poster.base_price or Decimal('0.00')
        return f'{total:.2f}'


def _to_plain_mutable_dict(data):
    """
    Safely converts a DRF QueryDict (which may contain unpicklable
    TemporaryUploadedFile objects for uploads >2.5MB) into a plain mutable dict
    WITHOUT calling QueryDict.copy() / copy.deepcopy().
    """
    if hasattr(data, 'getlist'):
        result = {}
        for key in data.keys():
            values = data.getlist(key)
            result[key] = values[0] if len(values) == 1 else values
        return result
    if isinstance(data, dict):
        return dict(data)
    return data


def _clean_optional_decimal(val):
    if val in (None, ''):
        return None
    from decimal import Decimal, InvalidOperation
    try:
        dec = Decimal(str(val).strip())
    except (InvalidOperation, ValueError, TypeError):
        raise serializers.ValidationError(f'Invalid decimal price value: {val}')
    if dec < Decimal('0'):
        raise serializers.ValidationError('Price/discount cannot be negative.')
    return dec


class CollectionCreateUpdateSerializer(serializers.ModelSerializer):
    """
    Serializer for creating and updating collections with optional images
    and per-item custom pricing overrides.
    """

    slug = serializers.SlugField(required=False, allow_blank=True)
    remove_thumbnail = serializers.BooleanField(write_only=True, required=False, default=False)
    remove_banner = serializers.BooleanField(write_only=True, required=False, default=False)
    product_ids = serializers.ListField(
        child=serializers.IntegerField(),
        required=False,
        allow_empty=True,
        write_only=True,
        help_text="List of product IDs to add to the collection."
    )
    items_pricing = serializers.JSONField(
        required=False,
        write_only=True,
        help_text="Optional list of per-item pricing dicts including poster, display_order, custom_price, custom_unframed_price, custom_framed_price, custom_size_prices, custom_options, discount_percent."
    )
    bundle_materials = serializers.PrimaryKeyRelatedField(
        queryset=ProductMaterial.objects.all(),
        many=True,
        required=False,
    )

    class Meta:
        model = Collection
        fields = [
            'id',
            'name_en',
            'name_bn',
            'slug',
            'rule_type',
            'rule_value',
            'display_order',
            'is_active',
            'is_featured',
            'show_on_home',
            'description',
            'bundle_description',
            'thumbnail',
            'banner',
            'remove_thumbnail',
            'remove_banner',
            'discount_percent',
            'is_bundle',
            'bundle_price',
            'bundle_size_prices',
            'allow_framed',
            'allow_unframed',
            'bundle_materials',
            'product_ids',
            'items_pricing',
        ]
        read_only_fields = ['id']

    def validate_thumbnail(self, value):
        if value:
            validate_uploaded_image(
                value,
                max_bytes=settings.MAX_PRODUCT_IMAGE_BYTES,
                max_pixels=settings.MAX_PRODUCT_IMAGE_PIXELS,
            )
            value.name = sanitize_filename(value.name)
        return value

    def validate_banner(self, value):
        if value:
            validate_uploaded_image(
                value,
                max_bytes=settings.MAX_PRODUCT_IMAGE_BYTES,
                max_pixels=settings.MAX_PRODUCT_IMAGE_PIXELS,
            )
            value.name = sanitize_filename(value.name)
        return value

    def validate_discount_percent(self, value):
        if value is not None and (value < 0 or value > 100):
            raise serializers.ValidationError('Discount percent must be between 0 and 100.')
        return value

    def validate_bundle_price(self, value):
        if value is not None and value <= 0:
            raise serializers.ValidationError('Bundle price must be greater than zero.')
        return value

    def to_internal_value(self, data):
        mutable = _to_plain_mutable_dict(data)
        for json_key in ('items_pricing', 'product_ids', 'bundle_materials'):
            raw = mutable.get(json_key)
            if isinstance(raw, str):
                stripped = raw.strip()
                if not stripped:
                    mutable[json_key] = []
                else:
                    try:
                        mutable[json_key] = json.loads(stripped)
                    except ValueError:
                        raise serializers.ValidationError({json_key: f'{json_key} must be valid JSON.'})
        if isinstance(mutable.get('bundle_size_prices'), str):
            raw_bsp = mutable['bundle_size_prices'].strip()
            if not raw_bsp:
                mutable['bundle_size_prices'] = {}
            else:
                try:
                    mutable['bundle_size_prices'] = json.loads(raw_bsp)
                except ValueError:
                    raise serializers.ValidationError({'bundle_size_prices': 'bundle_size_prices must be valid JSON.'})
        for nullable_num in ('discount_percent', 'bundle_price'):
            if mutable.get(nullable_num) == '':
                mutable[nullable_num] = None
        return super().to_internal_value(mutable)

    def validate(self, attrs):
        if not attrs.get('slug') and not getattr(self, 'instance', None):
            base_slug = slugify(attrs.get('name_en', '')) or 'collection'
            candidate = base_slug
            counter = 2
            while Collection.objects.filter(slug=candidate).exists():
                candidate = f'{base_slug}-{counter}'
                counter += 1
            attrs['slug'] = candidate
        elif 'slug' in attrs and not attrs.get('slug'):
            source_name = attrs.get('name_en') or (self.instance.name_en if self.instance else 'collection')
            attrs['slug'] = slugify(source_name) or 'collection'
        return attrs

    def _sync_items(self, collection, product_ids=None, items_pricing=None):
        if items_pricing is not None:
            if not isinstance(items_pricing, list):
                raise serializers.ValidationError({'items_pricing': 'Must be a list.'})
            with transaction.atomic():
                collection.items.all().delete()
                for idx, entry in enumerate(items_pricing):
                    if not isinstance(entry, dict):
                        continue
                    pid = entry.get('poster') or entry.get('poster_id')
                    if not pid:
                        continue
                    disc = _clean_optional_decimal(entry.get('discount_percent'))
                    if disc is not None and disc > 100:
                        raise serializers.ValidationError({'items_pricing': 'Item discount percent must be between 0 and 100.'})
                    ci = CollectionItem.objects.create(
                        collection=collection,
                        poster_id=int(pid),
                        display_order=int(entry.get('display_order', idx) or idx),
                        custom_price=_clean_optional_decimal(entry.get('custom_price')),
                        custom_unframed_price=_clean_optional_decimal(entry.get('custom_unframed_price')),
                        custom_framed_price=_clean_optional_decimal(entry.get('custom_framed_price')),
                        custom_size_prices=entry.get('custom_size_prices') if isinstance(entry.get('custom_size_prices'), dict) else {},
                        custom_options=entry.get('custom_options') if isinstance(entry.get('custom_options'), list) else [],
                        custom_description=str(entry.get('custom_description') or '').strip(),
                        discount_percent=disc,
                    )
                    raw_mats = entry.get('custom_materials')
                    if isinstance(raw_mats, list):
                        clean_mat_ids = [int(m) for m in raw_mats if str(m).isdigit()]
                        if clean_mat_ids:
                            ci.custom_materials.set(clean_mat_ids)
        elif product_ids is not None:
            existing_map = {ci.poster_id: ci for ci in collection.items.all()}
            with transaction.atomic():
                keep_ids = set()
                for idx, poster_id in enumerate(product_ids):
                    keep_ids.add(poster_id)
                    if poster_id in existing_map:
                        ci = existing_map[poster_id]
                        if ci.display_order != idx:
                            ci.display_order = idx
                            ci.save(update_fields=['display_order'])
                    else:
                        CollectionItem.objects.create(
                            collection=collection,
                            poster_id=poster_id,
                            display_order=idx,
                        )
                collection.items.exclude(poster_id__in=keep_ids).delete()

    def create(self, validated_data):
        product_ids = validated_data.pop('product_ids', None)
        items_pricing = validated_data.pop('items_pricing', None)
        bundle_materials = validated_data.pop('bundle_materials', None)
        validated_data.pop('remove_thumbnail', None)
        validated_data.pop('remove_banner', None)
        collection = Collection.objects.create(**validated_data)
        if bundle_materials is not None:
            collection.bundle_materials.set(bundle_materials)
        self._sync_items(collection, product_ids=product_ids, items_pricing=items_pricing)
        return collection

    def update(self, instance, validated_data):
        product_ids = validated_data.pop('product_ids', None)
        items_pricing = validated_data.pop('items_pricing', None)
        bundle_materials = validated_data.pop('bundle_materials', None)
        remove_thumb = validated_data.pop('remove_thumbnail', False)
        remove_banner = validated_data.pop('remove_banner', False)
        if remove_thumb and 'thumbnail' not in validated_data:
            instance.thumbnail = None
        if remove_banner and 'banner' not in validated_data:
            instance.banner = None
        collection = super().update(instance, validated_data)
        if bundle_materials is not None:
            collection.bundle_materials.set(bundle_materials)
        self._sync_items(collection, product_ids=product_ids, items_pricing=items_pricing)
        return collection


class PosterSerializer(serializers.ModelSerializer):
    """
    Public and Admin Serializer for Poster records[cite: 1].
    Transforms PostgreSQL database fields into JSON and validates incoming payloads[cite: 1].
    """

    # Returns the category display label (supports dynamic categories without choices)
    category_display = serializers.SerializerMethodField()

    # Dynamic pricing profile & framing configuration
    pricing_profile = serializers.PrimaryKeyRelatedField(
        queryset=GlobalPricingProfile.objects.all(),
        required=False,
        allow_null=True,
    )
    pricing_profile_name = serializers.SerializerMethodField()

    # Dynamic materials relationship
    materials = serializers.PrimaryKeyRelatedField(
        queryset=ProductMaterial.objects.all(),
        many=True,
        required=False,
    )
    material_details = serializers.SerializerMethodField()

    # Custom pricing options & normalized storefront badges list
    custom_pricing_options = serializers.SerializerMethodField()
    badges = serializers.SerializerMethodField()

    # Absolute URLs for normal and optional framed poster images
    image_url = serializers.SerializerMethodField()
    framed_image_url = serializers.SerializerMethodField()
    remove_framed_image = serializers.BooleanField(write_only=True, required=False, default=False)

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
            'framed_image',
            'framed_image_url',
            'remove_framed_image',
            'image_alt',
            'base_price',
            'mrp',
            'cost_price',
            'discount_pct',
            'starting_price',
            'pricing_mode',
            'pricing_profile',
            'pricing_profile_name',
            'allow_framed',
            'allow_unframed',
            'frame_pricing_mode',
            'bulk_discount_enabled',
            'allow_individual_purchase',
            'allow_bulk_purchase',
            'size_pricings',
            'available_sizes',
            'custom_pricing_options',
            'pricing_config',
            'confirm_unusual_pricing',
            'materials',
            'material_details',
            'material_notes',
            'stock',
            'low_stock_threshold',
            'is_active',
            'is_archived',
            'is_featured',
            'is_new_arrival',
            'is_best_seller',
            'is_trending',
            'is_limited_edition',
            'is_on_sale',
            'custom_badges',
            'badges',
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
            'pricing_profile_name',
            'material_details',
            'custom_pricing_options',
            'badges',
            'discount_pct',
            'size_pricings',
            'available_sizes',
            'starting_price',
        ]

    def get_category_display(self, obj):
        if getattr(obj, 'category_fk_id', None) and obj.category_fk:
            return obj.category_fk.name_en
        return obj.category or ''

    def get_pricing_profile_name(self, obj):
        if getattr(obj, 'pricing_profile_id', None) and obj.pricing_profile:
            return obj.pricing_profile.name
        return None

    def get_material_details(self, obj):
        if not getattr(obj, 'pk', None):
            return []
        mats = obj.materials.all()
        if not self._is_admin_context():
            mats = [m for m in mats if m.is_active]
        return [
            {'id': m.id, 'name': m.name, 'description': m.description, 'is_active': m.is_active}
            for m in mats
        ]

    def get_custom_pricing_options(self, obj):
        if not getattr(obj, 'pk', None):
            return []
        opts = obj.custom_pricing_options.all()
        if not self._is_admin_context():
            opts = [o for o in opts if o.is_active]
        return [
            {
                'id': o.id,
                'name': o.name,
                'size': o.size,
                'dimensions': o.dimensions,
                'is_framed': o.is_framed,
                'frame_type': o.frame_type,
                'price': f'{o.price:.2f}',
                'is_active': o.is_active,
                'display_order': o.display_order,
            }
            for o in opts
        ]

    def get_badges(self, obj):
        labels = []
        if getattr(obj, 'is_featured', False):
            labels.append('Featured')
        if getattr(obj, 'is_new_arrival', False):
            labels.append('New Arrival')
        if getattr(obj, 'is_best_seller', False):
            labels.append('Best Seller')
        if getattr(obj, 'is_trending', False):
            labels.append('Trending')
        if getattr(obj, 'is_limited_edition', False):
            labels.append('Limited Edition')
        if getattr(obj, 'is_on_sale', False):
            labels.append('Sale')
        raw_custom = getattr(obj, 'custom_badges', None)
        if isinstance(raw_custom, list):
            for item in raw_custom:
                text = str(item).strip()
                if text and text not in labels:
                    labels.append(text)
        return labels

    def _is_admin_context(self):
        return bool(self.context.get('include_disabled_pricing', False))

    def to_representation(self, instance):
        data = super().to_representation(instance)
        # Never expose internal admin-only fields (e.g., cost_price) in public storefront APIs
        if not self._is_admin_context():
            data.pop('cost_price', None)
        return data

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
        cache_map = getattr(self, '_size_pricing_cache', None)
        if cache_map is None:
            cache_map = {}
            self._size_pricing_cache = cache_map
        if obj.pk in cache_map:
            return cache_map[obj.pk]
        try:
            computed = serialize_size_pricings(
                obj,
                include_disabled=self._is_admin_context(),
                global_grouped=self.context.get('global_grouped'),
                profile_cache=self.context.get('profile_cache'),
            )
        except Exception:
            computed = []
        cache_map[obj.pk] = computed
        return computed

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
        if not obj.image:
            return None
        request = self.context.get('request')
        if request is not None:
            return request.build_absolute_uri(obj.image.url)
        return obj.image.url

    def get_framed_image_url(self, obj):
        framed = getattr(obj, 'framed_image', None)
        if not framed:
            return None
        try:
            url = framed.url
        except ValueError:
            return None
        request = self.context.get('request')
        return request.build_absolute_uri(url) if request is not None else url

    def get_discount_pct(self, obj):
        """
        Returns the exact ROUND_HALF_UP discount percentage relative to MRP using Decimal.
        Returns None if MRP is missing, <= 0, equals selling price, or selling price > MRP.
        """
        from utils.discount import calculate_mrp_discount
        res = calculate_mrp_discount(
            getattr(obj, 'mrp', None),
            getattr(obj, 'base_price', None),
            allow_free=True,
            log_label=f"Poster#{getattr(obj, 'pk', None)}",
        )
        return res['discount_percentage'] if res['has_discount'] else None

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

    def validate_framed_image(self, value):
        if not value:
            return value
        return validate_uploaded_image(
            value,
            max_bytes=settings.MAX_PRODUCT_IMAGE_BYTES,
            max_pixels=settings.MAX_PRODUCT_IMAGE_PIXELS
        )

    def to_internal_value(self, data):
        # Convert QueryDict safely WITHOUT deepcopy so TemporaryUploadedFile (>2.5MB) never crashes with HTTP 500
        mutable = _to_plain_mutable_dict(data)
        if isinstance(mutable, dict):
            if 'size_pricings' in mutable and 'pricing_config' not in mutable:
                mutable['pricing_config'] = mutable.get('size_pricings')
            if isinstance(mutable.get('pricing_config'), str):
                raw_str = mutable['pricing_config'].strip()
                if raw_str:
                    try:
                        mutable['pricing_config'] = json.loads(raw_str)
                    except ValueError:
                        raise serializers.ValidationError({'size_pricings': 'Pricing configuration must be valid JSON.'})
            if 'categories' in mutable and isinstance(mutable.get('categories'), str):
                raw_cats = mutable['categories'].strip()
                if not raw_cats:
                    mutable['categories'] = []
                elif raw_cats.startswith('['):
                    try:
                        mutable['categories'] = json.loads(raw_cats)
                    except ValueError:
                        raise serializers.ValidationError({'categories': 'Categories must be a valid list of IDs.'})
                else:
                    parts = [p.strip() for p in raw_cats.split(',') if p.strip()]
                    if not all(p.isdigit() for p in parts):
                        raise serializers.ValidationError({'categories': 'Invalid category ID in list.'})
                    mutable['categories'] = [int(p) for p in parts]
            if 'materials' in mutable and isinstance(mutable.get('materials'), str):
                raw_mats = mutable['materials'].strip()
                if not raw_mats:
                    mutable['materials'] = []
                elif raw_mats.startswith('['):
                    try:
                        mutable['materials'] = json.loads(raw_mats)
                    except ValueError:
                        raise serializers.ValidationError({'materials': 'Materials must be a valid list of IDs.'})
                else:
                    parts = [p.strip() for p in raw_mats.split(',') if p.strip()]
                    if not all(p.isdigit() for p in parts):
                        raise serializers.ValidationError({'materials': 'Invalid material ID in list.'})
                    mutable['materials'] = [int(p) for p in parts]
            if 'custom_badges' in mutable and isinstance(mutable.get('custom_badges'), str):
                raw_badges = mutable['custom_badges'].strip()
                if not raw_badges:
                    mutable['custom_badges'] = []
                elif raw_badges.startswith('['):
                    try:
                        mutable['custom_badges'] = json.loads(raw_badges)
                    except ValueError:
                        raise serializers.ValidationError({'custom_badges': 'Custom badges must be valid JSON.'})
                else:
                    mutable['custom_badges'] = [b.strip() for b in raw_badges.split(',') if b.strip()]
            if mutable.get('pricing_profile') == '':
                mutable['pricing_profile'] = None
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
        assigned_materials = validated_data.pop('materials', None)
        validated_data.pop('remove_framed_image', None)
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
            if assigned_materials is not None:
                poster.materials.set(assigned_materials)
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
        assigned_materials = validated_data.pop('materials', None)
        remove_framed = validated_data.pop('remove_framed_image', False)
        if remove_framed and 'framed_image' not in validated_data:
            instance.framed_image = None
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
            if assigned_materials is not None:
                poster.materials.set(assigned_materials)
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