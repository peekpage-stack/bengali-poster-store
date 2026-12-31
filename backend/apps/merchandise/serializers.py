"""
Merchandise Marketplace Serializers
-----------------------------------
Strictly separates public storefront representations (never exposing cost_price)
from admin management representations.
"""

import json
from decimal import Decimal

from django.conf import settings
from django.db import transaction
from django.utils.text import slugify
from rest_framework import serializers

from utils.security_validation import sanitize_filename, sanitize_text, validate_uploaded_image
from .models import (
    MerchandiseCategory,
    MerchandiseProduct,
    MerchandiseProductImage,
    MerchandiseProductVariant,
)


def _abs_url(file_field, context):
    if not file_field:
        return None
    try:
        url = file_field.url
    except ValueError:
        return None
    request = context.get('request') if context else None
    if request is not None and not url.startswith(('http://', 'https://')):
        return request.build_absolute_uri(url)
    return url


def _unique_slug(model_cls, base_text, exclude_id=None):
    base = slugify(base_text or '') or 'item'
    slug = base
    counter = 2
    qs = model_cls.objects.all()
    if exclude_id:
        qs = qs.exclude(pk=exclude_id)
    while qs.filter(slug=slug).exists():
        slug = f'{base}-{counter}'
        counter += 1
    return slug


LIST_FORM_KEYS = {'uploaded_images', 'images'}


def _to_plain_dict(data):
    if hasattr(data, 'getlist'):
        result = {}
        for key in data.keys():
            values = data.getlist(key)
            if key in LIST_FORM_KEYS:
                result[key] = values
            else:
                result[key] = values[0] if len(values) == 1 else values
        return result
    return dict(data) if isinstance(data, dict) else data


class MerchandiseCategorySerializer(serializers.ModelSerializer):
    image_url = serializers.SerializerMethodField()
    parent_name = serializers.CharField(source='parent.name', read_only=True, default=None)
    product_count = serializers.SerializerMethodField()
    children_count = serializers.SerializerMethodField()

    class Meta:
        model = MerchandiseCategory
        fields = [
            'id',
            'name',
            'slug',
            'parent',
            'parent_name',
            'description',
            'image',
            'image_url',
            'display_order',
            'is_active',
            'is_archived',
            'is_featured',
            'seo_title',
            'seo_description',
            'product_count',
            'children_count',
            'created_at',
            'updated_at',
        ]
        read_only_fields = ['id', 'product_count', 'children_count', 'created_at', 'updated_at']

    def get_image_url(self, obj):
        return _abs_url(obj.image, self.context)

    def get_product_count(self, obj):
        if hasattr(obj, 'annotated_product_count'):
            return int(obj.annotated_product_count or 0)
        public_only = bool(self.context.get('public_only', False))
        qs = MerchandiseProduct.objects.filter(
            is_archived=False,
        ).filter(
            models_q_cat(obj)
        )
        if public_only:
            qs = qs.filter(is_active=True)
        return qs.distinct().count()

    def get_children_count(self, obj):
        if hasattr(obj, 'annotated_children_count'):
            return int(obj.annotated_children_count or 0)
        qs = obj.children.filter(is_archived=False)
        if self.context.get('public_only', False):
            qs = qs.filter(is_active=True)
        return qs.count()


def models_q_cat(cat_obj):
    from django.db.models import Q
    return Q(category=cat_obj) | Q(categories=cat_obj)


class MerchandiseCategoryWriteSerializer(serializers.ModelSerializer):
    slug = serializers.SlugField(required=False, allow_blank=True)
    image = serializers.FileField(required=False, allow_null=True)
    remove_image = serializers.BooleanField(write_only=True, required=False, default=False)

    class Meta:
        model = MerchandiseCategory
        fields = [
            'id',
            'name',
            'slug',
            'parent',
            'description',
            'image',
            'remove_image',
            'display_order',
            'is_active',
            'is_featured',
            'seo_title',
            'seo_description',
        ]
        read_only_fields = ['id']

    def validate_name(self, value):
        cleaned = sanitize_text(value, max_length=120)
        if not cleaned:
            raise serializers.ValidationError('Category name is required.')
        return cleaned

    def validate_image(self, value):
        if value:
            validate_uploaded_image(
                value,
                max_bytes=settings.MAX_PRODUCT_IMAGE_BYTES,
                max_pixels=settings.MAX_PRODUCT_IMAGE_PIXELS,
            )
            value.name = sanitize_filename(value.name)
        return value

    def validate_parent(self, value):
        if value and getattr(self, 'instance', None) and value.pk == self.instance.pk:
            raise serializers.ValidationError('A category cannot be its own parent.')
        return value

    def validate(self, attrs):
        if not attrs.get('slug') and not getattr(self, 'instance', None):
            attrs['slug'] = _unique_slug(MerchandiseCategory, attrs.get('name', ''))
        elif 'slug' in attrs and not attrs.get('slug'):
            src = attrs.get('name') or (self.instance.name if self.instance else 'category')
            attrs['slug'] = _unique_slug(
                MerchandiseCategory, src, exclude_id=self.instance.pk if self.instance else None
            )
        return attrs

    def create(self, validated_data):
        validated_data.pop('remove_image', None)
        return super().create(validated_data)

    def update(self, instance, validated_data):
        remove_img = validated_data.pop('remove_image', False)
        if remove_img and 'image' not in validated_data:
            instance.image = None
        return super().update(instance, validated_data)


class MerchandiseProductImageSerializer(serializers.ModelSerializer):
    image_url = serializers.SerializerMethodField()

    class Meta:
        model = MerchandiseProductImage
        fields = ['id', 'image', 'image_url', 'alt_text', 'is_primary', 'display_order', 'created_at']
        read_only_fields = ['id', 'created_at']

    def get_image_url(self, obj):
        return _abs_url(obj.image, self.context)


class MerchandiseVariantPublicSerializer(serializers.ModelSerializer):
    """Public serializer — NEVER exposes cost_price."""
    image_url = serializers.SerializerMethodField()
    effective_price = serializers.SerializerMethodField()
    effective_original_price = serializers.SerializerMethodField()
    discount_pct = serializers.SerializerMethodField()
    in_stock = serializers.SerializerMethodField()
    label = serializers.SerializerMethodField()

    class Meta:
        model = MerchandiseProductVariant
        fields = [
            'id',
            'sku',
            'options',
            'label',
            'price',
            'original_price',
            'effective_price',
            'effective_original_price',
            'discount_pct',
            'stock_quantity',
            'in_stock',
            'is_active',
            'image_url',
        ]

    def get_image_url(self, obj):
        return _abs_url(obj.image, self.context)

    def get_effective_price(self, obj):
        return f"{obj.effective_price:.2f}"

    def get_effective_original_price(self, obj):
        orig = obj.effective_original_price
        if orig is not None and orig > obj.effective_price:
            return f"{orig:.2f}"
        return None

    def get_discount_pct(self, obj):
        from utils.discount import calculate_mrp_discount
        res = calculate_mrp_discount(
            obj.effective_original_price,
            obj.effective_price,
            allow_free=True,
            log_label=f"MerchVariant#{getattr(obj, 'pk', None)}",
        )
        return res['discount_percentage'] if res['has_discount'] else None

    def get_in_stock(self, obj):
        return bool(obj.is_active and obj.stock_quantity > 0)

    def get_label(self, obj):
        return obj.format_options_label()


class MerchandiseVariantAdminSerializer(MerchandiseVariantPublicSerializer):
    """Admin serializer — includes cost_price for internal margin tracking."""
    class Meta(MerchandiseVariantPublicSerializer.Meta):
        fields = [*MerchandiseVariantPublicSerializer.Meta.fields, 'cost_price', 'created_at', 'updated_at']


class MerchandiseProductPublicSerializer(serializers.ModelSerializer):
    """Public storefront representation — NEVER exposes cost_price."""
    product_type = serializers.SerializerMethodField()
    primary_image_url = serializers.SerializerMethodField()
    images = MerchandiseProductImageSerializer(many=True, read_only=True)
    variants = serializers.SerializerMethodField()
    category_details = serializers.SerializerMethodField()
    discount_pct = serializers.SerializerMethodField()
    effective_stock = serializers.SerializerMethodField()
    in_stock = serializers.SerializerMethodField()
    price_range = serializers.SerializerMethodField()

    class Meta:
        model = MerchandiseProduct
        fields = [
            'id',
            'product_type',
            'title',
            'slug',
            'description',
            'sku',
            'category',
            'categories',
            'category_details',
            'selling_price',
            'original_price',
            'discount_pct',
            'price_range',
            'stock_quantity',
            'effective_stock',
            'in_stock',
            'has_variants',
            'variant_options_schema',
            'variants',
            'primary_image_url',
            'images',
            'is_active',
            'is_featured',
            'is_new_arrival',
            'is_best_seller',
            'is_promotional',
            'display_order',
            'badges',
            'seo_title',
            'seo_description',
            'created_at',
            'updated_at',
        ]

    def get_product_type(self, _obj):
        return 'MERCHANDISE'

    def get_primary_image_url(self, obj):
        imgs = list(obj.images.all())
        if not imgs:
            return None
        primary = next((i for i in imgs if i.is_primary), imgs[0])
        return _abs_url(primary.image, self.context)

    def get_variants(self, obj):
        variants = [v for v in obj.variants.all() if v.is_active]
        return MerchandiseVariantPublicSerializer(variants, many=True, context=self.context).data

    def get_category_details(self, obj):
        cats = list(obj.categories.all())
        if not cats and obj.category_id and obj.category:
            cats = [obj.category]
        cats = [c for c in cats if c.is_active and not c.is_archived]
        return [{'id': c.id, 'name': c.name, 'slug': c.slug} for c in cats]

    def get_discount_pct(self, obj):
        from utils.discount import calculate_mrp_discount
        res = calculate_mrp_discount(
            getattr(obj, 'original_price', None),
            getattr(obj, 'selling_price', None),
            allow_free=True,
            log_label=f"MerchProduct#{getattr(obj, 'pk', None)}",
        )
        return res['discount_percentage'] if res['has_discount'] else None

    def get_effective_stock(self, obj):
        if obj.has_variants:
            return sum(v.stock_quantity for v in obj.variants.all() if v.is_active)
        return obj.stock_quantity

    def get_in_stock(self, obj):
        return self.get_effective_stock(obj) > 0

    def get_price_range(self, obj):
        base = Decimal(str(obj.selling_price))
        if not obj.has_variants:
            return {'min': f'{base:.2f}', 'max': f'{base:.2f}'}
        active_vars = [v for v in obj.variants.all() if v.is_active]
        if not active_vars:
            return {'min': f'{base:.2f}', 'max': f'{base:.2f}'}
        prices = [v.effective_price for v in active_vars]
        return {'min': f'{min(prices):.2f}', 'max': f'{max(prices):.2f}'}


class MerchandiseProductAdminSerializer(MerchandiseProductPublicSerializer):
    """Admin representation — includes cost_price, low_stock_threshold, is_archived, all variants."""
    is_low_stock = serializers.SerializerMethodField()

    class Meta(MerchandiseProductPublicSerializer.Meta):
        fields = [
            *MerchandiseProductPublicSerializer.Meta.fields,
            'cost_price',
            'low_stock_threshold',
            'is_low_stock',
            'is_archived',
        ]

    def get_variants(self, obj):
        return MerchandiseVariantAdminSerializer(obj.variants.all(), many=True, context=self.context).data

    def get_category_details(self, obj):
        cats = list(obj.categories.all())
        if not cats and obj.category_id and obj.category:
            cats = [obj.category]
        return [
            {'id': c.id, 'name': c.name, 'slug': c.slug, 'is_active': c.is_active, 'is_archived': c.is_archived}
            for c in cats
        ]

    def get_is_low_stock(self, obj):
        stock = self.get_effective_stock(obj)
        return stock <= obj.low_stock_threshold


class MerchandiseProductWriteSerializer(serializers.ModelSerializer):
    slug = serializers.SlugField(required=False, allow_blank=True)
    categories = serializers.PrimaryKeyRelatedField(
        queryset=MerchandiseCategory.objects.filter(is_archived=False),
        many=True,
        required=False,
    )
    uploaded_images = serializers.ListField(
        child=serializers.FileField(),
        required=False,
        write_only=True,
    )
    variants_data = serializers.JSONField(required=False, write_only=True)

    class Meta:
        model = MerchandiseProduct
        fields = [
            'id',
            'title',
            'slug',
            'description',
            'sku',
            'category',
            'categories',
            'selling_price',
            'original_price',
            'cost_price',
            'stock_quantity',
            'low_stock_threshold',
            'has_variants',
            'variant_options_schema',
            'is_active',
            'is_featured',
            'is_new_arrival',
            'is_best_seller',
            'is_promotional',
            'display_order',
            'badges',
            'seo_title',
            'seo_description',
            'uploaded_images',
            'variants_data',
        ]
        read_only_fields = ['id']

    def to_internal_value(self, data):
        mutable = _to_plain_dict(data)
        # Support multi-file or single-file upload field `images` or `uploaded_images`
        if 'uploaded_images' not in mutable and mutable.get('images'):
            raw_imgs = mutable.pop('images')
            mutable['uploaded_images'] = raw_imgs if isinstance(raw_imgs, list) else [raw_imgs]
        elif 'uploaded_images' in mutable and not isinstance(mutable['uploaded_images'], list):
            mutable['uploaded_images'] = [mutable['uploaded_images']] if mutable['uploaded_images'] else []
        for json_key in ('variant_options_schema', 'badges', 'variants_data', 'categories'):
            raw = mutable.get(json_key)
            if isinstance(raw, str):
                stripped = raw.strip()
                if not stripped:
                    mutable[json_key] = []
                elif stripped.startswith('[') or stripped.startswith('{'):
                    try:
                        mutable[json_key] = json.loads(stripped)
                    except ValueError:
                        raise serializers.ValidationError({json_key: f'{json_key} must be valid JSON.'})
                elif json_key == 'categories':
                    parts = [p.strip() for p in stripped.split(',') if p.strip()]
                    if not all(p.isdigit() for p in parts):
                        raise serializers.ValidationError({'categories': 'Invalid category ID.'})
                    mutable['categories'] = [int(p) for p in parts]
                elif json_key in ('badges', 'variant_options_schema'):
                    mutable[json_key] = [p.strip() for p in stripped.split(',') if p.strip()]
        for nullable_num in ('original_price', 'cost_price', 'category'):
            if mutable.get(nullable_num) == '':
                mutable[nullable_num] = None
        return super().to_internal_value(mutable)

    def validate_title(self, value):
        cleaned = sanitize_text(value, max_length=255)
        if not cleaned:
            raise serializers.ValidationError('Product title is required.')
        return cleaned

    def validate_sku(self, value):
        cleaned = str(value or '').strip().upper()
        if not cleaned:
            raise serializers.ValidationError('SKU is required.')
        return cleaned

    def validate_selling_price(self, value):
        if value <= Decimal('0'):
            raise serializers.ValidationError('Selling price must be greater than zero.')
        return value

    def validate_original_price(self, value):
        if value is not None and value <= Decimal('0'):
            raise serializers.ValidationError('Original price must be greater than zero.')
        return value

    def validate_cost_price(self, value):
        if value is not None and value < Decimal('0'):
            raise serializers.ValidationError('Cost price cannot be negative.')
        return value

    def validate_uploaded_images(self, images):
        errors = []
        for img in images or []:
            try:
                validate_uploaded_image(
                    img,
                    max_bytes=settings.MAX_PRODUCT_IMAGE_BYTES,
                    max_pixels=settings.MAX_PRODUCT_IMAGE_PIXELS,
                )
                img.name = sanitize_filename(img.name)
            except serializers.ValidationError as exc:
                detail = exc.detail
                if isinstance(detail, list):
                    errors.extend(str(item) for item in detail)
                else:
                    errors.append(str(detail))
        if errors:
            raise serializers.ValidationError(errors)
        return images

    def validate(self, attrs):
        if not attrs.get('slug') and not getattr(self, 'instance', None):
            attrs['slug'] = _unique_slug(MerchandiseProduct, attrs.get('title', ''))
        elif 'slug' in attrs and not attrs.get('slug'):
            src = attrs.get('title') or (self.instance.title if self.instance else 'merch')
            attrs['slug'] = _unique_slug(
                MerchandiseProduct, src, exclude_id=self.instance.pk if self.instance else None
            )
        return attrs

    def _sync_variants(self, product, variants_data):
        if variants_data is None:
            return
        if not isinstance(variants_data, list):
            raise serializers.ValidationError({'variants_data': 'Must be a list of variation objects.'})
        kept_ids = []
        for idx, raw in enumerate(variants_data):
            if not isinstance(raw, dict):
                continue
            vid = raw.get('id')
            sku = str(raw.get('sku') or '').strip().upper() or None
            if sku:
                clash_qs = MerchandiseProductVariant.objects.filter(sku=sku)
                if vid:
                    clash_qs = clash_qs.exclude(pk=int(vid))
                if clash_qs.exists():
                    raise serializers.ValidationError({'variants_data': f'Duplicate variant SKU "{sku}".'})
            options = raw.get('options') if isinstance(raw.get('options'), dict) else {}
            raw_price = raw.get('price')
            price_val = Decimal(str(raw_price)) if raw_price not in (None, '') else None
            if price_val is not None and price_val <= Decimal('0'):
                raise serializers.ValidationError({'variants_data': f'Variant #{idx + 1}: price must be > 0.'})
            raw_orig = raw.get('original_price')
            orig_val = Decimal(str(raw_orig)) if raw_orig not in (None, '') else None
            raw_cost = raw.get('cost_price')
            cost_val = Decimal(str(raw_cost)) if raw_cost not in (None, '') else None
            stock_val = max(0, int(raw.get('stock_quantity') or 0))
            is_act = bool(raw.get('is_active', True))
            if vid:
                var = MerchandiseProductVariant.objects.filter(pk=int(vid), product=product).first()
                if var:
                    var.sku = sku
                    var.options = options
                    var.price = price_val
                    var.original_price = orig_val
                    var.cost_price = cost_val
                    var.stock_quantity = stock_val
                    var.is_active = is_act
                    var.save()
                    kept_ids.append(var.id)
                    continue
            new_var = MerchandiseProductVariant.objects.create(
                product=product,
                sku=sku,
                options=options,
                price=price_val,
                original_price=orig_val,
                cost_price=cost_val,
                stock_quantity=stock_val,
                is_active=is_act,
            )
            kept_ids.append(new_var.id)
        product.variants.exclude(id__in=kept_ids).delete()

    @transaction.atomic
    def create(self, validated_data):
        cats = validated_data.pop('categories', None)
        imgs = validated_data.pop('uploaded_images', [])
        variants_data = validated_data.pop('variants_data', None)
        product = super().create(validated_data)
        if cats is not None:
            product.categories.set(cats)
            if cats and not product.category_id:
                product.category = cats[0]
                product.save(update_fields=['category'])
        elif product.category_id:
            product.categories.add(product.category_id)
        for idx, img in enumerate(imgs or []):
            MerchandiseProductImage.objects.create(
                product=product,
                image=img,
                alt_text=product.title,
                is_primary=(idx == 0),
                display_order=idx,
            )
        if variants_data is not None:
            self._sync_variants(product, variants_data)
        return product

    @transaction.atomic
    def update(self, instance, validated_data):
        cats = validated_data.pop('categories', None)
        imgs = validated_data.pop('uploaded_images', [])
        variants_data = validated_data.pop('variants_data', None)
        product = super().update(instance, validated_data)
        if cats is not None:
            product.categories.set(cats)
            product.category = cats[0] if cats else None
            product.save(update_fields=['category'])
        if imgs:
            existing_count = product.images.count()
            has_primary = product.images.filter(is_primary=True).exists()
            for idx, img in enumerate(imgs):
                MerchandiseProductImage.objects.create(
                    product=product,
                    image=img,
                    alt_text=product.title,
                    is_primary=(not has_primary and idx == 0),
                    display_order=existing_count + idx,
                )
        if variants_data is not None:
            self._sync_variants(product, variants_data)
        return product
