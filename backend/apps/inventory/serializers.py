"""
Inventory Serializers
---------------------
Handles validation and serialization for stock movement records and inventory views.
"""

from rest_framework import serializers
from .models import StockMovement
from apps.products.models import Poster


class StockMovementSerializer(serializers.ModelSerializer):
    """Serializer for StockMovement model."""

    poster_title = serializers.CharField(source='poster.title', read_only=True)
    poster_bengali_title = serializers.CharField(source='poster.bengali_title', read_only=True)
    poster_sku = serializers.CharField(source='poster.sku', read_only=True)
    poster_image = serializers.SerializerMethodField()
    order_id = serializers.IntegerField(source='order.id', read_only=True, allow_null=True)
    running_balance_display = serializers.IntegerField(source='running_balance', read_only=True)
    movement_type_display = serializers.CharField(source='get_movement_type_display', read_only=True)

    class Meta:
        model = StockMovement
        fields = [
            'id',
            'poster',
            'poster_title',
            'poster_bengali_title',
            'poster_sku',
            'poster_image',
            'movement_type',
            'movement_type_display',
            'quantity_change',
            'running_balance',
            'running_balance_display',
            'reason',
            'admin',
            'note',
            'order',
            'order_id',
            'created_at',
        ]
        read_only_fields = [
            'id',
            'poster_title',
            'poster_bengali_title',
            'poster_sku',
            'poster_image',
            'movement_type_display',
            'running_balance_display',
            'order_id',
            'created_at',
        ]

    def get_poster_image(self, obj):
        if obj.poster and getattr(obj.poster, 'image', None):
            request = self.context.get('request')
            try:
                if request and hasattr(obj.poster.image, 'url'):
                    return request.build_absolute_uri(obj.poster.image.url)
                if hasattr(obj.poster.image, 'url'):
                    return obj.poster.image.url
                return str(obj.poster.image)
            except Exception:
                return getattr(obj.poster.image, 'url', None) or str(obj.poster.image)
        return None


class StockMovementCreateSerializer(serializers.ModelSerializer):
    """Serializer for creating stock movements."""

    class Meta:
        model = StockMovement
        fields = [
            'poster',
            'movement_type',
            'quantity_change',
            'reason',
            'note',
            'order',
        ]

    def validate_quantity_change(self, value):
        if value == 0:
            raise serializers.ValidationError('Quantity change must be non-zero.')
        return value

    def validate(self, attrs):
        movement_type = attrs.get('movement_type')
        quantity_change = attrs.get('quantity_change')

        # Auto-correct sign if user provided positive for DAMAGED or SALE
        if movement_type in ('DAMAGED', 'SALE') and quantity_change > 0:
            attrs['quantity_change'] = -quantity_change
        # Auto-correct sign if user provided negative for PURCHASE or RETURN
        elif movement_type in ('PURCHASE', 'RETURN') and quantity_change < 0:
            attrs['quantity_change'] = abs(quantity_change)

        if not attrs.get('reason'):
            default_reasons = {
                'PURCHASE': 'Restock / Purchase receipt',
                'RETURN': 'Customer return',
                'DAMAGED': 'Damaged stock write-off',
                'ADJUSTMENT': 'Manual stock adjustment',
                'CORRECTION': 'Inventory audit correction',
                'SALE': 'Order fulfillment deduction',
            }
            attrs['reason'] = default_reasons.get(movement_type, 'Stock movement')

        return attrs


class InventoryProductSerializer(serializers.ModelSerializer):
    """Serializer for product stock overview."""

    image_url = serializers.SerializerMethodField()
    stock_status = serializers.SerializerMethodField()
    stock_value = serializers.SerializerMethodField()
    category_fk_name = serializers.CharField(
        source='category_fk.name_en',
        read_only=True,
        allow_null=True,
    )

    class Meta:
        model = Poster
        fields = [
            'id',
            'title',
            'bengali_title',
            'sku',
            'category',
            'category_fk_name',
            'stock',
            'low_stock_threshold',
            'stock_status',
            'cost_price',
            'base_price',
            'stock_value',
            'image_url',
            'is_active',
            'is_archived',
            'updated_at',
        ]

    def get_image_url(self, obj):
        if getattr(obj, 'image', None):
            request = self.context.get('request')
            try:
                if request and hasattr(obj.image, 'url'):
                    return request.build_absolute_uri(obj.image.url)
                if hasattr(obj.image, 'url'):
                    return obj.image.url
                return str(obj.image)
            except Exception:
                return getattr(obj.image, 'url', None) or str(obj.image)
        return None

    def get_stock_status(self, obj):
        thresh = obj.low_stock_threshold or 5
        if obj.stock <= 0:
            return 'OUT_OF_STOCK'
        if obj.stock <= thresh:
            return 'LOW_STOCK'
        return 'IN_STOCK'

    def get_stock_value(self, obj):
        unit_val = obj.cost_price if obj.cost_price is not None else obj.base_price
        if unit_val is not None:
            return round(float(unit_val) * obj.stock, 2)
        return 0.0
