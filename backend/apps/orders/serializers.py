"""
Order Serializers
-----------------
Handles validation for customer checkout payloads from guest carts[cite: 1],
data shaping for order history[cite: 1], and nested serialization for order line items[cite: 1].
"""

from rest_framework import serializers
from .models import Order, OrderItem
from apps.products.serializers import PosterSerializer


class OrderItemSerializer(serializers.ModelSerializer):
    """
    Read-only serializer for order line items with nested poster product metadata[cite: 1].
    """
    poster_details = PosterSerializer(source='poster', read_only=True)

    class Meta:
        model = OrderItem
        fields = [
            'id',
            'poster',
            'poster_details',
            'size',
            'frame_type',
            'price',
            'quantity',
        ]
        read_only_fields = ['id', 'poster_details']


class OrderSerializer(serializers.ModelSerializer):
    """
    Primary order serializer for customer history and administrative lists[cite: 1].
    """
    items = OrderItemSerializer(many=True, read_only=True)
    status_display = serializers.CharField(source='get_status_display', read_only=True)

    class Meta:
        model = Order
        fields = [
            'id',
            'user',
            'full_name',
            'phone',
            'address',
            'city',
            'pincode',
            'total_amount',
            'status',
            'status_display',
            'courier_name',
            'tracking_number',
            'delivery_notes',
            'items',
            'created_at',
            'updated_at',
        ]
        read_only_fields = ['id', 'user', 'created_at', 'updated_at']


class CreateOrderItemInputSerializer(serializers.Serializer):
    """
    Validates individual item structures in the checkout payload sent from the React cart[cite: 1].
    """
    poster_id = serializers.IntegerField(
        required=True,
        help_text="Primary key of the Poster product in PostgreSQL[cite: 1]."
    )
    size = serializers.CharField(
        max_length=10,
        default='A4',
        help_text="Selected poster dimension[cite: 1]."
    )
    frame_type = serializers.CharField(
        max_length=50,
        default='None',
        help_text="Selected frame option[cite: 1]."
    )
    quantity = serializers.IntegerField(
        min_value=1,
        default=1,
        help_text="Number of units to purchase[cite: 1]."
    )
    price = serializers.DecimalField(
        max_digits=10,
        decimal_places=2,
        help_text="Calculated unit price sent by client[cite: 1]."
    )


class CreateOrderSerializer(serializers.Serializer):
    """
    Validates complete checkout payloads submitted by authenticated customers[cite: 1].
    Converts guest cart arrays stored in localStorage into persistent order instances[cite: 1].
    """
    full_name = serializers.CharField(max_length=200, required=True)
    phone = serializers.CharField(max_length=20, required=True)
    address = serializers.CharField(required=True)
    city = serializers.CharField(max_length=100, required=True)
    pincode = serializers.CharField(max_length=10, required=True)
    items = CreateOrderItemInputSerializer(many=True, allow_empty=False)

    def validate_items(self, value):
        if not value:
            raise serializers.ValidationError("Order must include at least one poster item.")
        return value