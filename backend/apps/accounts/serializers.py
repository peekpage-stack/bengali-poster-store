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
from utils.security_validation import sanitize_text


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
    Includes demographics (date_of_birth, gender), WhatsApp number, communication preferences,
    and verifiable parental guardian details for minors under India's DPDP Act, 2023.
    """
    password = serializers.CharField(
        write_only=True,
        min_length=6,
        style={'input_type': 'password'},
        help_text="Password must be at least 6 characters long."
    )
    same_as_phone = serializers.BooleanField(required=False, default=False, write_only=True)

    # Lawful guardian fields for minors (DPDP Act 2023 §9)
    guardian_name = serializers.CharField(required=False, allow_blank=True, max_length=150)
    guardian_email = serializers.EmailField(required=False, allow_blank=True)
    guardian_phone = serializers.CharField(required=False, allow_blank=True, max_length=20)
    guardian_relationship = serializers.ChoiceField(
        choices=[('FATHER', 'Father'), ('MOTHER', 'Mother'), ('LEGAL_GUARDIAN', 'Legal Guardian')],
        required=False,
        default='LEGAL_GUARDIAN'
    )

    class Meta:
        model = User
        fields = [
            'id',
            'full_name',
            'email',
            'phone',
            'password',
            'date_of_birth',
            'gender',
            'whatsapp_number',
            'whatsapp_country_code',
            'same_as_phone',
            'consent_whatsapp_transactional',
            'consent_email_transactional',
            'consent_marketing',
            'guardian_name',
            'guardian_email',
            'guardian_phone',
            'guardian_relationship',
        ]

    def validate_full_name(self, value):
        cleaned = sanitize_text(value, max_length=150)
        if not cleaned:
            raise serializers.ValidationError("Full name is required.")
        return cleaned

    def validate_password(self, value):
        try:
            validate_password(value)
        except DjangoValidationError as error:
            raise serializers.ValidationError(error.messages) from error
        return value

    def validate_date_of_birth(self, value):
        if value:
            from django.utils import timezone
            today = timezone.now().date()
            if value >= today:
                raise serializers.ValidationError("Date of birth must be in the past.")
            age = today.year - value.year - ((today.month, today.day) < (value.month, value.day))
            if age < 13:
                raise serializers.ValidationError("Customers must be at least 13 years of age.")
            if age > 125:
                raise serializers.ValidationError("Please provide a valid date of birth.")
        return value

    def validate_phone(self, value):
        if value:
            import re
            cleaned = value.strip().replace(' ', '').replace('-', '')
            if not re.fullmatch(r'^\+?[0-9]{7,15}$', cleaned):
                raise serializers.ValidationError("Please enter a valid phone number.")
            return cleaned
        return value

    def validate_whatsapp_number(self, value):
        if value:
            import re
            cleaned = value.strip().replace(' ', '').replace('-', '')
            if not re.fullmatch(r'^\+?[0-9]{7,15}$', cleaned):
                raise serializers.ValidationError("Please enter a valid WhatsApp number.")
            return cleaned
        return value

    def validate(self, data):
        """
        Cross-field validation for dual email/phone requirements and WhatsApp sync.
        """
        email = data.get('email')
        phone = data.get('phone')
        same_as_phone = data.get('same_as_phone', False)

        if email == '':
            data['email'] = None
            email = None
        elif email:
            data['email'] = email.strip().lower()
            email = data['email']
        if phone == '':
            data['phone'] = None
            phone = None

        if same_as_phone and phone:
            data['whatsapp_number'] = phone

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

        # 3. DPDP Act 2023 §9 check: if minor (age < 18), require lawful parent/guardian information
        dob = data.get('date_of_birth')
        if dob:
            from django.utils import timezone
            today = timezone.now().date()
            age = today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))
            if age < 18:
                errors = {}
                if not data.get('guardian_name'):
                    errors['guardian_name'] = 'Parent or legal guardian full name is required for customers under 18.'
                if not data.get('guardian_email'):
                    errors['guardian_email'] = 'Parent or legal guardian email is required for customers under 18.'
                if not data.get('guardian_phone'):
                    errors['guardian_phone'] = 'Parent or legal guardian mobile/WhatsApp number is required for customers under 18.'
                if errors:
                    raise serializers.ValidationError(errors)

        return data

    def create(self, validated_data):
        """
        Creates the customer record in PostgreSQL via UserManager.create_user().
        Also logs initial communication consents and handles guardian creation for minors.
        """
        guardian_data = {
            'guardian_name': validated_data.pop('guardian_name', ''),
            'guardian_email': validated_data.pop('guardian_email', ''),
            'guardian_phone': validated_data.pop('guardian_phone', ''),
            'relationship': validated_data.pop('guardian_relationship', 'LEGAL_GUARDIAN'),
        }
        validated_data.pop('same_as_phone', None)
        user = User.objects.create_user(**validated_data)

        # Audit communication consent records
        from .models import CustomerCommunicationConsent
        request = self.context.get('request')
        ip_addr = request.META.get('REMOTE_ADDR') if request else None
        ua = request.META.get('HTTP_USER_AGENT', '') if request else ''

        # If user is under 18, create CustomerGuardian and initiate verification token
        if user.is_under_18 and guardian_data.get('guardian_name'):
            from .models import CustomerGuardian
            from .guardian_service import GuardianVerificationService
            guardian = CustomerGuardian.objects.create(
                user=user,
                guardian_name=guardian_data['guardian_name'],
                guardian_email=guardian_data['guardian_email'],
                guardian_phone=guardian_data['guardian_phone'],
                relationship=guardian_data['relationship'],
                verification_status='PENDING',
            )
            GuardianVerificationService.create_verification_token(guardian, ip_address=ip_addr)

        if user.consent_whatsapp_transactional:
            CustomerCommunicationConsent.objects.create(
                user=user,
                purpose='TRANSACTIONAL_WHATSAPP',
                status='GRANTED',
                source='REGISTRATION_FORM',
                ip_address=ip_addr,
                user_agent=ua
            )
        if user.consent_email_transactional:
            CustomerCommunicationConsent.objects.create(
                user=user,
                purpose='TRANSACTIONAL_EMAIL',
                status='GRANTED',
                source='REGISTRATION_FORM',
                ip_address=ip_addr,
                user_agent=ua
            )
        if user.consent_marketing:
            CustomerCommunicationConsent.objects.create(
                user=user,
                purpose='MARKETING_EMAIL',
                status='GRANTED',
                source='REGISTRATION_FORM',
                ip_address=ip_addr,
                user_agent=ua
            )

        return user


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
    Serializes customer profile data including age, gender, WhatsApp details,
    communication preferences, and lawful guardian verification status for minors.
    """
    age = serializers.IntegerField(read_only=True)
    is_under_18 = serializers.BooleanField(read_only=True)
    age_category = serializers.CharField(read_only=True)
    is_guardian_verified = serializers.SerializerMethodField()
    guardian = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            'id',
            'full_name',
            'email',
            'phone',
            'date_of_birth',
            'age',
            'is_under_18',
            'age_category',
            'is_guardian_verified',
            'gender',
            'whatsapp_number',
            'whatsapp_country_code',
            'consent_whatsapp_transactional',
            'consent_email_transactional',
            'consent_marketing',
            'guardian',
            'created_at',
        ]
        read_only_fields = ['id', 'email', 'age', 'is_under_18', 'age_category', 'is_guardian_verified', 'guardian', 'created_at']

    def get_is_guardian_verified(self, obj):
        return obj.is_guardian_verified()

    def get_guardian(self, obj):
        if not obj.is_under_18:
            return None
        guardian = getattr(obj, 'guardian', None)
        if not guardian:
            return None
        return {
            'guardian_name': guardian.guardian_name,
            'guardian_email': guardian.guardian_email,
            'guardian_phone': guardian.guardian_phone,
            'relationship': guardian.relationship,
            'verification_status': guardian.verification_status,
            'verified_at': guardian.verified_at,
            'consent_version': guardian.consent_version,
            'withdrawn_at': guardian.withdrawn_at,
            'notify_order_placed': guardian.notify_order_placed,
            'notify_order_status': guardian.notify_order_status,
            'notify_payment': guardian.notify_payment,
        }

    def validate_full_name(self, value):
        cleaned = sanitize_text(value, max_length=150)
        if not cleaned:
            raise serializers.ValidationError("Full name is required.")
        return cleaned

    def validate_phone(self, value):
        if value:
            import re
            cleaned = value.strip().replace(' ', '').replace('-', '')
            if not re.fullmatch(r'^\+?[0-9]{7,15}$', cleaned):
                raise serializers.ValidationError("Please enter a valid phone number.")
            if self.instance and User.objects.filter(phone=cleaned).exclude(pk=self.instance.pk).exists():
                raise serializers.ValidationError("A customer with this phone number already exists.")
            return cleaned
        return value

    def validate_whatsapp_number(self, value):
        if value:
            import re
            cleaned = value.strip().replace(' ', '').replace('-', '')
            if not re.fullmatch(r'^\+?[0-9]{7,15}$', cleaned):
                raise serializers.ValidationError("Please enter a valid WhatsApp number.")
            return cleaned
        return value

    def validate_date_of_birth(self, value):
        if self.instance and self.instance.date_of_birth is not None and value != self.instance.date_of_birth:
            raise serializers.ValidationError(
                "Date of birth cannot be modified once set. Please contact support for corrections."
            )
        if value:
            from django.utils import timezone
            today = timezone.now().date()
            if value >= today:
                raise serializers.ValidationError("Date of birth must be in the past.")
            age = today.year - value.year - ((today.month, today.day) < (value.month, value.day))
            if age < 13:
                raise serializers.ValidationError("Customers must be at least 13 years of age.")
            if age > 125:
                raise serializers.ValidationError("Please provide a valid date of birth.")
        return value

    def validate(self, attrs):
        unknown_fields = set(getattr(self, 'initial_data', {}).keys()) - set(self.Meta.fields)
        if unknown_fields:
            raise serializers.ValidationError({
                field: 'This field cannot be updated on your customer profile.'
                for field in sorted(unknown_fields)
            })
        return super().validate(attrs)

    def update(self, instance, validated_data):
        from .models import CustomerCommunicationConsent
        from django.utils import timezone
        request = self.context.get('request')
        ip_addr = request.META.get('REMOTE_ADDR') if request else None
        ua = request.META.get('HTTP_USER_AGENT', '') if request else ''
        now = timezone.now()

        # Track changes in communication preferences
        for pref, purpose in [
            ('consent_whatsapp_transactional', 'TRANSACTIONAL_WHATSAPP'),
            ('consent_email_transactional', 'TRANSACTIONAL_EMAIL'),
            ('consent_marketing', 'MARKETING_EMAIL')
        ]:
            if pref in validated_data and validated_data[pref] != getattr(instance, pref):
                new_state = validated_data[pref]
                CustomerCommunicationConsent.objects.create(
                    user=instance,
                    purpose=purpose,
                    status='GRANTED' if new_state else 'WITHDRAWN',
                    source='PROFILE_SETTINGS',
                    ip_address=ip_addr,
                    user_agent=ua,
                    withdrawn_at=now if not new_state else None
                )

        return super().update(instance, validated_data)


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
    age = serializers.SerializerMethodField()
    age_category = serializers.CharField(read_only=True)
    is_under_18 = serializers.BooleanField(read_only=True)
    guardian_status = serializers.SerializerMethodField()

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
            'age',
            'age_category',
            'is_under_18',
            'guardian_status',
            'active_ban',
            'total_orders',
            'total_spent',
            'last_order_date',
            'created_at',
            'updated_at',
        ]
        read_only_fields = fields

    def get_age(self, obj):
        val = getattr(obj, 'age', None)
        return val if isinstance(val, int) else None

    def get_guardian_status(self, obj):
        if not obj.is_under_18:
            return 'NOT_APPLICABLE'
        guardian = getattr(obj, 'guardian', None)
        return guardian.verification_status if guardian else 'MISSING'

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
    guardian = serializers.SerializerMethodField()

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
            'guardian',
        ]
        read_only_fields = [f for f in fields if f not in ('full_name', 'email', 'phone', 'is_active', 'admin_notes')]

    def get_guardian(self, obj):
        if not obj.is_under_18:
            return None
        # Enforce strict RBAC: only admins with 'customers' permission or super_admin can view guardian data
        request = self.context.get('request')
        if request and hasattr(request, 'admin_user') and request.admin_user:
            admin_user = request.admin_user
            permissions = admin_user.get('permissions', [])
            role = admin_user.get('role', '')
            if role != 'super_admin' and 'customers' not in permissions:
                return None

        guardian = getattr(obj, 'guardian', None)
        if not guardian:
            return None
        return {
            'id': guardian.id,
            'guardian_name': guardian.guardian_name,
            'guardian_email': guardian.guardian_email,
            'guardian_phone': guardian.guardian_phone,
            'relationship': guardian.relationship,
            'verification_status': guardian.verification_status,
            'verification_method': guardian.verification_method,
            'verified_at': guardian.verified_at,
            'consent_version': guardian.consent_version,
            'consent_ip_address': guardian.consent_ip_address,
            'withdrawn_at': guardian.withdrawn_at,
            'withdrawal_reason': guardian.withdrawal_reason,
            'notify_order_placed': guardian.notify_order_placed,
            'notify_order_status': guardian.notify_order_status,
            'notify_payment': guardian.notify_payment,
        }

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


class GuardianVerificationSubmitSerializer(serializers.Serializer):
    """
    Validates parental consent submission via statutory verification portal.
    """
    token = serializers.CharField(required=True)
    otp_code = serializers.CharField(required=True, min_length=6, max_length=6)
    adulthood_declaration = serializers.BooleanField(required=True)
    consent_accepted = serializers.BooleanField(required=True)
    notify_order_placed = serializers.BooleanField(required=False, default=True)
    notify_order_status = serializers.BooleanField(required=False, default=True)
    notify_payment = serializers.BooleanField(required=False, default=True)


class GuardianWithdrawConsentSerializer(serializers.Serializer):
    """
    Validates parental consent withdrawal request.
    """
    token = serializers.CharField(required=False, allow_blank=True)
    reason = serializers.CharField(required=False, allow_blank=True, max_length=500)
