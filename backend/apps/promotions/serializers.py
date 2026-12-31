"""
Promotions Serializers
----------------------
Handles validation and serialization for coupons (posters & merchandise),
discounts, and redemption usage tracking.
"""

from decimal import Decimal
from rest_framework import serializers
from rest_framework.validators import qs_exists
from .models import Coupon, CouponUsage
from apps.products.models import Poster, Category
from apps.merchandise.models import MerchandiseCategory, MerchandiseProduct


class CouponProductItemSerializer(serializers.ModelSerializer):
    image_url = serializers.SerializerMethodField()

    class Meta:
        model = Poster
        fields = ['id', 'title', 'bengali_title', 'sku', 'base_price', 'image_url']

    def get_image_url(self, obj):
        if getattr(obj, 'image', None):
            request = self.context.get('request')
            if request:
                return request.build_absolute_uri(obj.image.url)
            return obj.image.url
        return None


class CouponCategoryItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ['id', 'name_en', 'name_bn', 'slug']


class CouponMerchItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = MerchandiseProduct
        fields = ['id', 'title', 'sku', 'selling_price']


class CouponMerchCategoryItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = MerchandiseCategory
        fields = ['id', 'name', 'slug']


class CouponSerializer(serializers.ModelSerializer):
    """Read serializer for Coupon model with detailed relation objects."""

    discount_type_display = serializers.CharField(source='get_discount_type_display', read_only=True)
    product_type_scope_display = serializers.CharField(source='get_product_type_scope_display', read_only=True)
    usage_count_current = serializers.IntegerField(source='usage_count', read_only=True)
    is_expired = serializers.BooleanField(read_only=True)
    is_usage_limit_reached = serializers.BooleanField(read_only=True)
    active_products_count = serializers.SerializerMethodField()
    active_categories_count = serializers.SerializerMethodField()
    active_merchandise_count = serializers.SerializerMethodField()
    active_merchandise_categories_count = serializers.SerializerMethodField()

    applicable_products_list = serializers.SerializerMethodField()
    applicable_categories_list = serializers.SerializerMethodField()
    applicable_merchandise_list = serializers.SerializerMethodField()
    applicable_merchandise_categories_list = serializers.SerializerMethodField()
    product_ids = serializers.SerializerMethodField()
    category_ids = serializers.SerializerMethodField()
    merchandise_ids = serializers.SerializerMethodField()
    merchandise_category_ids = serializers.SerializerMethodField()

    class Meta:
        model = Coupon
        fields = [
            'id',
            'code',
            'description',
            'discount_type',
            'discount_type_display',
            'discount_value',
            'min_order_amount',
            'min_quantity',
            'max_discount_amount',
            'first_order_only',
            'product_type_scope',
            'product_type_scope_display',
            'start_date',
            'expiry_date',
            'usage_limit',
            'per_customer_limit',
            'usage_count',
            'usage_count_current',
            'is_expired',
            'is_usage_limit_reached',
            'is_active',
            'active_products_count',
            'active_categories_count',
            'active_merchandise_count',
            'active_merchandise_categories_count',
            'applicable_products_list',
            'applicable_categories_list',
            'applicable_merchandise_list',
            'applicable_merchandise_categories_list',
            'product_ids',
            'category_ids',
            'merchandise_ids',
            'merchandise_category_ids',
            'created_at',
            'updated_at',
        ]

    def get_applicable_products_list(self, obj):
        try:
            mgr = getattr(obj, 'applicable_products', None)
            items = mgr.all() if hasattr(mgr, 'all') else mgr
            return CouponProductItemSerializer(items or [], many=True, context=self.context).data
        except Exception:
            return []

    def get_applicable_categories_list(self, obj):
        try:
            mgr = getattr(obj, 'applicable_categories', None)
            items = mgr.all() if hasattr(mgr, 'all') else mgr
            return CouponCategoryItemSerializer(items or [], many=True, context=self.context).data
        except Exception:
            return []

    def get_applicable_merchandise_list(self, obj):
        try:
            mgr = getattr(obj, 'applicable_merchandise', None)
            items = mgr.all() if hasattr(mgr, 'all') else mgr
            return CouponMerchItemSerializer(items or [], many=True, context=self.context).data
        except Exception:
            return []

    def get_applicable_merchandise_categories_list(self, obj):
        try:
            mgr = getattr(obj, 'applicable_merchandise_categories', None)
            items = mgr.all() if hasattr(mgr, 'all') else mgr
            return CouponMerchCategoryItemSerializer(items or [], many=True, context=self.context).data
        except Exception:
            return []

    def get_active_products_count(self, obj):
        try:
            return obj.applicable_products.count()
        except Exception:
            return 0

    def get_active_categories_count(self, obj):
        try:
            return obj.applicable_categories.count()
        except Exception:
            return 0

    def get_active_merchandise_count(self, obj):
        try:
            return obj.applicable_merchandise.count()
        except Exception:
            return 0

    def get_active_merchandise_categories_count(self, obj):
        try:
            return obj.applicable_merchandise_categories.count()
        except Exception:
            return 0

    def get_product_ids(self, obj):
        try:
            return list(obj.applicable_products.values_list('id', flat=True))
        except Exception:
            return []

    def get_category_ids(self, obj):
        try:
            return list(obj.applicable_categories.values_list('id', flat=True))
        except Exception:
            return []

    def get_merchandise_ids(self, obj):
        try:
            return list(obj.applicable_merchandise.values_list('id', flat=True))
        except Exception:
            return []

    def get_merchandise_category_ids(self, obj):
        try:
            return list(obj.applicable_merchandise_categories.values_list('id', flat=True))
        except Exception:
            return []


class CouponCreateUpdateSerializer(serializers.ModelSerializer):
    """Write serializer for creating and editing coupons."""

    product_ids = serializers.ListField(
        child=serializers.IntegerField(),
        required=False,
        allow_empty=True
    )
    category_ids = serializers.ListField(
        child=serializers.IntegerField(),
        required=False,
        allow_empty=True
    )
    merchandise_ids = serializers.ListField(
        child=serializers.IntegerField(),
        required=False,
        allow_empty=True
    )
    merchandise_category_ids = serializers.ListField(
        child=serializers.IntegerField(),
        required=False,
        allow_empty=True
    )
    code = serializers.CharField(max_length=32, required=True)

    class Meta:
        model = Coupon
        fields = [
            'id',
            'code',
            'description',
            'discount_type',
            'discount_value',
            'min_order_amount',
            'min_quantity',
            'max_discount_amount',
            'first_order_only',
            'product_type_scope',
            'start_date',
            'expiry_date',
            'usage_limit',
            'per_customer_limit',
            'is_active',
            'product_ids',
            'category_ids',
            'merchandise_ids',
            'merchandise_category_ids',
        ]

    def validate_code(self, value):
        code = value.strip().upper()
        if not code:
            raise serializers.ValidationError('Coupon code cannot be blank.')
        try:
            qs = Coupon.objects.filter(code__iexact=code)
            if self.instance:
                qs = qs.exclude(pk=self.instance.pk)
            if qs_exists(qs):
                raise serializers.ValidationError(f"Coupon code '{code}' already exists.")
        except serializers.ValidationError:
            raise
        except Exception:
            pass
        return code

    def validate(self, attrs):
        start_date = attrs.get('start_date', getattr(self.instance, 'start_date', None))
        expiry_date = attrs.get('expiry_date', getattr(self.instance, 'expiry_date', None))
        if start_date and expiry_date and start_date >= expiry_date:
            raise serializers.ValidationError({'expiry_date': 'Expiry date must be after start date.'})

        discount_type = attrs.get('discount_type', getattr(self.instance, 'discount_type', 'PERCENTAGE'))
        discount_value = attrs.get('discount_value', getattr(self.instance, 'discount_value', Decimal('0')))

        if discount_type == 'PERCENTAGE':
            if discount_value is None or discount_value <= 0 or discount_value > 100:
                raise serializers.ValidationError({'discount_value': 'Percentage discount must be between 1% and 100%.'})
        elif discount_type == 'FIXED':
            if discount_value is None or discount_value <= 0:
                raise serializers.ValidationError({'discount_value': 'Fixed discount must be greater than zero.'})
        elif discount_type == 'FREE_SHIPPING':
            attrs['discount_value'] = Decimal('0.00')

        min_order = attrs.get('min_order_amount', getattr(self.instance, 'min_order_amount', Decimal('0')))
        if min_order is not None and min_order < 0:
            raise serializers.ValidationError({'min_order_amount': 'Minimum order amount cannot be negative.'})

        min_qty = attrs.get('min_quantity', getattr(self.instance, 'min_quantity', 0))
        if min_qty is not None and min_qty < 0:
            raise serializers.ValidationError({'min_quantity': 'Minimum quantity cannot be negative.'})

        max_discount = attrs.get('max_discount_amount', getattr(self.instance, 'max_discount_amount', None))
        if max_discount is not None and max_discount <= 0:
            raise serializers.ValidationError({'max_discount_amount': 'Maximum discount amount must be greater than zero if set.'})

        per_customer = attrs.get('per_customer_limit', getattr(self.instance, 'per_customer_limit', 1))
        if per_customer is not None and per_customer < 1:
            raise serializers.ValidationError({'per_customer_limit': 'Per-customer limit must be at least 1.'})

        return attrs

    def create(self, validated_data):
        product_ids = validated_data.pop('product_ids', [])
        category_ids = validated_data.pop('category_ids', [])
        merchandise_ids = validated_data.pop('merchandise_ids', [])
        merchandise_category_ids = validated_data.pop('merchandise_category_ids', [])

        coupon = Coupon.objects.create(**validated_data)

        if product_ids:
            coupon.applicable_products.set(Poster.objects.filter(id__in=product_ids))
        if category_ids:
            coupon.applicable_categories.set(Category.objects.filter(id__in=category_ids))
        if merchandise_ids:
            coupon.applicable_merchandise.set(MerchandiseProduct.objects.filter(id__in=merchandise_ids))
        if merchandise_category_ids:
            coupon.applicable_merchandise_categories.set(MerchandiseCategory.objects.filter(id__in=merchandise_category_ids))

        return coupon

    def update(self, instance, validated_data):
        product_ids = validated_data.pop('product_ids', None)
        category_ids = validated_data.pop('category_ids', None)
        merchandise_ids = validated_data.pop('merchandise_ids', None)
        merchandise_category_ids = validated_data.pop('merchandise_category_ids', None)

        for attr, val in validated_data.items():
            setattr(instance, attr, val)
        instance.save()

        if product_ids is not None:
            instance.applicable_products.set(Poster.objects.filter(id__in=product_ids))
        if category_ids is not None:
            instance.applicable_categories.set(Category.objects.filter(id__in=category_ids))
        if merchandise_ids is not None:
            instance.applicable_merchandise.set(MerchandiseProduct.objects.filter(id__in=merchandise_ids))
        if merchandise_category_ids is not None:
            instance.applicable_merchandise_categories.set(MerchandiseCategory.objects.filter(id__in=merchandise_category_ids))

        return instance


class CouponUsageSerializer(serializers.ModelSerializer):
    """Detailed representation of coupon redemption in an order."""

    order_id = serializers.IntegerField(source='order.id', read_only=True)
    customer_name = serializers.CharField(source='order.full_name', read_only=True)
    customer_phone = serializers.CharField(source='order.phone', read_only=True)
    customer_email = serializers.CharField(source='order.user.email', read_only=True, default='')
    order_total = serializers.DecimalField(source='order.total_amount', max_digits=10, decimal_places=2, read_only=True)
    discount_amount = serializers.DecimalField(source='order.discount_amount', max_digits=10, decimal_places=2, read_only=True)
    order_status = serializers.CharField(source='order.status', read_only=True)

    class Meta:
        model = CouponUsage
        fields = [
            'id',
            'order_id',
            'customer_name',
            'customer_phone',
            'customer_email',
            'order_total',
            'discount_amount',
            'order_status',
            'used_at',
        ]
