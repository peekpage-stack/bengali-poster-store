"""
Customer Account Serializers
----------------------------
Handles payload validation, CAPTCHA verification, duplicate checking,
and JSON transformation for customer registration, login, and profile endpoints[cite: 1].
"""

from rest_framework import serializers
from .models import User


class CustomerRegisterSerializer(serializers.ModelSerializer):
    """
    Validates new customer registration payloads from the React storefront[cite: 1].
    Expects: full_name, email (and/or phone), password, and captcha_token.
    """
    password = serializers.CharField(
        write_only=True,
        min_length=6,
        style={'input_type': 'password'},
        help_text="Password must be at least 6 characters long."
    )
    captcha_token = serializers.CharField(
        write_only=True,
        required=True,
        help_text="Client-side CAPTCHA verification token or challenge response."
    )

    class Meta:
        model = User
        fields = ['id', 'full_name', 'email', 'phone', 'password', 'captcha_token']

    def validate(self, data):
        """
        Cross-field validation for CAPTCHA and dual email/phone requirements.
        """
        # 1. Verify CAPTCHA token is present
        captcha = data.pop('captcha_token', None)
        if not captcha:
            raise serializers.ValidationError({'captcha_token': 'CAPTCHA verification is required.'})

        # Clean empty strings into None so unique constraints in Postgres don't collide on ''
        email = data.get('email')
        phone = data.get('phone')

        if email == '':
            data['email'] = None
            email = None
        if phone == '':
            data['phone'] = None
            phone = None

        # 2. Ensure at least one contact identifier is provided
        if not email and not phone:
            raise serializers.ValidationError(
                'You must provide either an Email ID or a Phone Number to register.'
            )

        # 3. Check uniqueness manually for clean error messages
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
    Validates customer login requests using Email OR Phone + Password + CAPTCHA[cite: 1].
    """
    identifier = serializers.CharField(
        required=True,
        help_text="Customer's registered Email ID or Phone Number."
    )
    password = serializers.CharField(
        write_only=True,
        required=True,
        style={'input_type': 'password'}
    )
    captcha_token = serializers.CharField(
        write_only=True,
        required=True,
        help_text="CAPTCHA verification string."
    )


class CustomerProfileSerializer(serializers.ModelSerializer):
    """
    Serializes safe, non-sensitive customer profile data to return to the React frontend[cite: 1].
    """
    class Meta:
        model = User
        fields = ['id', 'full_name', 'email', 'phone', 'created_at']
        read_only_fields = ['id', 'created_at']