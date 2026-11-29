"""
Customer Account Serializers
----------------------------
Handles payload validation, duplicate checking,
and JSON transformation for customer registration, login, and profile endpoints[cite: 1].
"""

from rest_framework import serializers
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.utils import timezone

from .models import User, CustomerBanHistory


class PasswordResetRequestSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=254)

    def validate_email(self, value):
        return value.strip().lower()


class PasswordResetConfirmSerializer(serializers.Serializer):
    uid = serializers.CharField(max_length=128)
    token = serializers.CharField(max_length=256)
    new_password = serializers.CharField(write_only=True, trim_whitespace=False)
    confirm_password = serializers.CharField(write_only=True, trim_whitespace=False)

    def validate(self, attrs):
        if attrs['new_password'] != attrs['confirm_password']:
            raise serializers.ValidationError({
                'confirm_password': 'The passwords do not match.',
            })
        return attrs


class CustomerLogoutSerializer(serializers.Serializer):
    refresh = serializers.CharField(
        write_only=True,
        max_length=8192,
        trim_whitespace=False,
    )


class CustomerRegisterSerializer(serializers.ModelSerializer):
    """
    Validates new customer registration payloads from the React storefront[cite: 1].
    Expects: full_name, email (and/or phone), and password.
    """
    password = serializers.CharField(
        write_only=True,
        min_length=6,
        style={'input_type': 'password'},
        help_text="Password must be at least 6 characters long."
    )

    class Meta:
        model = User
        fields = ['id', 'full_name', 'email', 'phone', 'password']

    def validate_password(self, value):
        try:
            validate_password(value)
        except DjangoValidationError as error:
            raise serializers.ValidationError(error.messages) from error
        return value

    def validate(self, data):
        """
        Cross-field validation for dual email/phone requirements.
        """
        # Clean empty strings into None so unique constraints in Postgres don't collide on ''
        email = data.get('email')
        phone = data.get('phone')

        if email == '':
            data['email'] = None
            email = None
        elif email:
            data['email'] = email.strip().lower()
            email = data['email']
        if phone == '':
            data['phone'] = None
            phone = None

        # 1. Ensure at least one contact identifier is provided
        if not email and not phone:
            raise serializers.ValidationError(
                'You must provide either an Email ID or a Phone Number to register.'
            )

        # 2. Check uniqueness manually for clean error messages
        if email and User.objects.filter(email__iexact=email).exists():
            raise serializers.ValidationError({'email': 'A customer with this email already exists.'})

        if phone and User.objects.filter(phone=phone).exists():
            raise serializers.ValidationError({'phone': 'A customer with this phone number already exists.'})

        return data

    def create(self, validated_data):
        """
        Creates the customer record in PostgreSQL via UserManager.create_user()[cite: 1].
        """
        return User.objects.create_user(**validated_data)


class CustomerLoginSerializer(serializers.Serializer):
    """
    Validates customer login requests using Email OR Phone + Password[cite: 1].
    """
    identifier = serializers.CharField(
        required=True,
        help_text="Customer's registered Email ID or Phone Number."
    )
    password = serializers.CharField(
        write_only=True,
        required=True,
        trim_whitespace=False,
        style={'input_type': 'password'}
    )


class CustomerProfileSerializer(serializers.ModelSerializer):
    """
    Serializes safe, non-sensitive customer profile data to return to the React frontend[cite: 1].
    """
    class Meta:
        model = User
        fields = ['id', 'full_name', 'email', 'phone', 'created_at']
        read_only_fields = ['id', 'created_at']


class AdminCustomerListSerializer(serializers.ModelSerializer):
    """
    Serializes customer summary data for the admin management list.
    """
    total_orders = serializers.SerializerMethodField()
    total_spent = serializers.SerializerMethodField()
    last_order_date = serializers.SerializerMethodField()
    account_status = serializers.CharField(read_only=True)
    is_banned = serializers.BooleanField(read_only=True)
    active_ban = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            'id',
            'full_name',
            'email',
            'phone',
            'is_active',
            'is_deleted',
            'is_banned',
            'account_status',
            'active_ban',
            'total_orders',
            'total_spent',
            'last_order_date',
            'created_at',
            'updated_at',
        ]
        read_only_fields = fields

    def get_total_orders(self, obj):
        return obj.orders.count()

    def get_total_spent(self, obj):
        from django.db.models import Sum
        val = obj.orders.exclude(status='CANCELLED').aggregate(sum=Sum('total_amount'))['sum']
        return float(val) if val is not None else 0.0

    def get_last_order_date(self, obj):
        last_order = obj.orders.order_by('-created_at').first()
        return last_order.created_at if last_order else None

    def get_active_ban(self, obj):
        ban = obj.get_active_ban()
        if not ban:
            return None
        return {
            'id': ban.id,
            'ban_type': ban.ban_type,
            'reason': ban.reason,
            'banned_by': ban.banned_by,
            'banned_at': ban.banned_at,
            'expires_at': ban.expires_at,
        }


class AdminCustomerDetailSerializer(AdminCustomerListSerializer):
    """
    Serializes full customer details including address history, order history,
    internal admin notes, and ban history.
    """
    ban_history = serializers.SerializerMethodField()
    shipping_addresses = serializers.SerializerMethodField()
    recent_orders = serializers.SerializerMethodField()
    cancelled_orders_count = serializers.SerializerMethodField()
    delivered_orders_count = serializers.SerializerMethodField()

    class Meta(AdminCustomerListSerializer.Meta):
        fields = [
            *AdminCustomerListSerializer.Meta.fields,
            'admin_notes',
            'deleted_at',
            'cancelled_orders_count',
            'delivered_orders_count',
            'shipping_addresses',
            'recent_orders',
            'ban_history',
        ]
        read_only_fields = [f for f in fields if f not in ('full_name', 'email', 'phone', 'is_active', 'admin_notes')]

    def get_ban_history(self, obj):
        bans = obj.ban_history.all().order_by('-banned_at')
        return CustomerBanHistorySerializer(bans, many=True).data

    def get_shipping_addresses(self, obj):
        """Extracts unique delivery addresses used across customer's order history."""
        seen = set()
        addresses = []
        for order in obj.orders.order_by('-created_at'):
            key = (order.full_name, order.phone, order.address.strip().lower(), order.city.strip().lower(), order.pincode.strip())
            if key not in seen:
                seen.add(key)
                addresses.append({
                    'recipient_name': order.full_name,
                    'phone': order.phone,
                    'address': order.address,
                    'city': order.city,
                    'pincode': order.pincode,
                    'last_used_at': order.created_at,
                })
        return addresses

    def get_recent_orders(self, obj):
        orders = obj.orders.order_by('-created_at')[:10]
        return [
            {
                'id': o.id,
                'total_amount': float(o.total_amount),
                'status': o.status,
                'status_display': o.get_status_display(),
                'items_count': sum(item.quantity for item in o.items.all()),
                'created_at': o.created_at,
            }
            for o in orders
        ]

    def get_cancelled_orders_count(self, obj):
        return obj.orders.filter(status='CANCELLED').count()

    def get_delivered_orders_count(self, obj):
        return obj.orders.filter(status='DELIVERED').count()


class CustomerBanHistorySerializer(serializers.ModelSerializer):
    """
    Serializes customer ban history entries.
    """
    is_active = serializers.SerializerMethodField()
    ban_type_display = serializers.CharField(source='get_ban_type_display', read_only=True)

    class Meta:
        model = CustomerBanHistory
        fields = [
            'id',
            'user',
            'ban_type',
            'ban_type_display',
            'reason',
            'banned_by',
            'banned_at',
            'expires_at',
            'unbanned_at',
            'unbanned_by',
            'is_active',
            'created_at',
        ]
        read_only_fields = fields

    def get_is_active(self, obj):
        """Return True if ban is currently active."""
        if obj.unbanned_at:
            return False
        if obj.ban_type == 'TEMPORARY' and obj.expires_at and obj.expires_at <= timezone.now():
            return False
        return True


class CustomerBanSerializer(serializers.Serializer):
    """
    Serializer for banning customers with predefined or custom durations.
    """
    reason = serializers.CharField(required=True, max_length=1000)
    ban_type = serializers.ChoiceField(choices=['TEMPORARY', 'PERMANENT'])
    duration_hours = serializers.IntegerField(required=False, default=24, min_value=1)
    expires_at = serializers.DateTimeField(required=False, allow_null=True)
    email = serializers.EmailField(required=False, help_text="Customer email to ban")
    user_id = serializers.IntegerField(required=False, help_text="Customer user ID")

    def validate(self, attrs):
        if 'email' not in (attrs or {}) and 'user_id' not in (attrs or {}):
            raise serializers.ValidationError('Either email or user_id must be provided.')
        if not attrs.get('reason', '').strip():
            raise serializers.ValidationError({'reason': 'A ban reason is required.'})
        return attrs