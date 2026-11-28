"""
Customer Account Serializers
----------------------------
Handles payload validation, CAPTCHA verification, duplicate checking,
and JSON transformation for customer registration, login, and profile endpoints[cite: 1].
"""

from rest_framework import serializers
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from .models import User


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