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

from .models import User, CustomerBanHistory, CustomerGuardian
from .guardian_service import DPDP_CONSENT_VERSION
from utils.security_validation import sanitize_text

GUARDIAN_RELATIONSHIP_CHOICES = [
    ('FATHER', 'Father'),
    ('MOTHER', 'Mother'),
    ('LEGAL_GUARDIAN', 'Legal Guardian'),
    ('OTHER', 'Other'),
]


def _normalize_and_validate_phone(value, field_label='phone number'):
    import re
    cleaned = str(value or '').strip().replace(' ', '').replace('-', '')
    if not cleaned:
        return ''
    if not re.fullmatch(r'^\+?[0-9]{7,15}$', cleaned):
        raise serializers.ValidationError(f"Please enter a valid {field_label}.")
    return cleaned


def _get_guardian_object(user):
    try:
        return user.guardian
    except CustomerGuardian.DoesNotExist:
        return None
    except Exception:
        return None


def _get_client_ip_safe(request):
    if not request:
        return None
    from .security import CustomerLoginSecurityService
    try:
        return CustomerLoginSecurityService.get_client_ip(request)
    except Exception:
        return request.META.get('REMOTE_ADDR') or None


def _serialize_guardian_public(guardian):
    if not guardian:
        return None
    return {
        'guardian_name': guardian.guardian_name,
        'guardian_email': guardian.guardian_email,
        'guardian_phone': guardian.guardian_phone,
        'relationship': guardian.relationship,
        'relationship_display': guardian.get_relationship_display(),
        'consent_version': guardian.consent_version,
        'withdrawn_at': guardian.withdrawn_at,
        'withdrawal_reason': guardian.withdrawal_reason,
        'notify_order_placed': guardian.notify_order_placed,
        'notify_order_status': guardian.notify_order_status,
        'notify_payment': guardian.notify_payment,
        'created_at': guardian.created_at,
        'updated_at': guardian.updated_at,
    }


def _serialize_guardian_admin(guardian):
    if not guardian:
        return None
    return {
        'id': guardian.id,
        'guardian_name': guardian.guardian_name,
        'guardian_email': guardian.guardian_email,
        'guardian_phone': guardian.guardian_phone,
        'relationship': guardian.relationship,
        'relationship_display': guardian.get_relationship_display(),
        'consent_version': guardian.consent_version,
        'consent_ip_address': guardian.consent_ip_address,
        'consent_user_agent': guardian.consent_user_agent,
        'withdrawn_at': guardian.withdrawn_at,
        'withdrawal_reason': guardian.withdrawal_reason,
        'notify_order_placed': guardian.notify_order_placed,
        'notify_order_status': guardian.notify_order_status,
        'notify_payment': guardian.notify_payment,
        'created_at': guardian.created_at,
        'updated_at': guardian.updated_at,
    }


def _can_admin_view_guardian(request):
    """
    Checks RBAC strictly: only super_admin or admins with 'customers' permission
    may access sensitive guardian contact details.
    """
    if not request:
        return True
    admin_role = getattr(request, 'admin_role', None)
    if admin_role:
        role_id = admin_role.get('id', '')
        perms = admin_role.get('permissions', [])
        if role_id == 'super_admin' or 'customers' in perms:
            return True
        return False
    admin_user = getattr(request, 'admin_user', None)
    if admin_user:
        role = admin_user.get('role', '')
        perms = admin_user.get('permissions', [])
        if role in ('super_admin', 'superadmin') or 'customers' in perms:
            return True
        return False
    return True


def _extract_unique_shipping_addresses(user):
    """
    Extracts all unique delivery addresses from a customer's orders without merging
    or dropping any distinct address. Uses already-prefetched orders when available.
    """
    orders = sorted(user.orders.all(), key=lambda o: o.created_at, reverse=True)
    seen = set()
    addresses = []
    for order in orders:
        recipient = (order.full_name or '').strip()
        phone = (order.phone or '').strip()
        address = (order.address or '').strip()
        billing_address = (order.billing_address or '').strip()
        city = (order.city or '').strip()
        pincode = (order.pincode or '').strip()
        key = (
            recipient.lower(),
            phone,
            address.lower(),
            billing_address.lower(),
            city.lower(),
            pincode,
        )
        if key not in seen:
            seen.add(key)
            addresses.append({
                'order_id': order.id,
                'recipient_name': recipient,
                'phone': phone,
                'address': address,
                'billing_address': billing_address,
                'city': city,
                'pincode': pincode,
                'last_used_at': order.created_at,
            })
    return addresses


class CustomerGuardianUpdateSerializer(serializers.Serializer):
    """
    Validates parent / legal guardian details submitted via customer profile updates.
    Never accepts OTP verification fields or consent audit metadata from the client.
    """
    guardian_name = serializers.CharField(required=True, max_length=150)
    guardian_email = serializers.EmailField(required=True, max_length=254)
    guardian_phone = serializers.CharField(required=True, max_length=20)
    relationship = serializers.ChoiceField(choices=GUARDIAN_RELATIONSHIP_CHOICES, required=True)
    notify_order_placed = serializers.BooleanField(required=False)
    notify_order_status = serializers.BooleanField(required=False)
    notify_payment = serializers.BooleanField(required=False)

    def validate_guardian_name(self, value):
        cleaned = sanitize_text(value, max_length=150)
        if not cleaned:
            raise serializers.ValidationError("Parent or legal guardian full name is required.")
        return cleaned

    def validate_guardian_email(self, value):
        cleaned = str(value or '').strip().lower()
        if not cleaned:
            raise serializers.ValidationError("Parent or legal guardian email address is required.")
        return cleaned

    def validate_guardian_phone(self, value):
        cleaned = _normalize_and_validate_phone(value, 'guardian phone / WhatsApp number')
        if not cleaned:
            raise serializers.ValidationError("Parent or legal guardian phone / WhatsApp number is required.")
        return cleaned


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

    # Parent / legal guardian fields for under-18 customers (no OTP verification)
    guardian_name = serializers.CharField(required=False, allow_blank=True, max_length=150)
    guardian_email = serializers.EmailField(required=False, allow_blank=True, max_length=254)
    guardian_phone = serializers.CharField(required=False, allow_blank=True, max_length=20)
    guardian_relationship = serializers.ChoiceField(
        choices=GUARDIAN_RELATIONSHIP_CHOICES,
        required=False,
        allow_blank=True,
        default='',
    )
    guardian_notify_order_placed = serializers.BooleanField(required=False, default=True)
    guardian_notify_order_status = serializers.BooleanField(required=False, default=True)
    guardian_notify_payment = serializers.BooleanField(required=False, default=True)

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
            'guardian_notify_order_placed',
            'guardian_notify_order_status',
            'guardian_notify_payment',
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

    def validate_guardian_phone(self, value):
        if value:
            return _normalize_and_validate_phone(value, 'guardian phone / WhatsApp number')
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

        # 3. Server-side age check from validated date_of_birth (never trust frontend age flags).
        # If customer is under 18, parent/legal guardian details are mandatory (no OTP required).
        dob = data.get('date_of_birth')
        if dob:
            today = timezone.now().date()
            age = today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))
            if age < 18:
                errors = {}
                g_name = sanitize_text(data.get('guardian_name', ''), max_length=150)
                g_email = str(data.get('guardian_email') or '').strip().lower()
                raw_g_phone = str(data.get('guardian_phone') or '').strip()
                g_rel = str(data.get('guardian_relationship') or '').strip().upper()

                if not g_name:
                    errors['guardian_name'] = 'Parent or legal guardian full name is required for customers under 18.'
                else:
                    data['guardian_name'] = g_name

                if not g_email:
                    errors['guardian_email'] = 'Parent or legal guardian email address is required for customers under 18.'
                else:
                    data['guardian_email'] = g_email

                if not raw_g_phone:
                    errors['guardian_phone'] = 'Parent or legal guardian mobile/WhatsApp number is required for customers under 18.'
                else:
                    try:
                        data['guardian_phone'] = _normalize_and_validate_phone(
                            raw_g_phone, 'guardian phone / WhatsApp number'
                        )
                    except serializers.ValidationError as phone_err:
                        errors['guardian_phone'] = phone_err.detail[0] if isinstance(phone_err.detail, list) else str(phone_err.detail)

                valid_rels = {choice[0] for choice in GUARDIAN_RELATIONSHIP_CHOICES}
                if not g_rel or g_rel not in valid_rels:
                    errors['guardian_relationship'] = 'Please select a valid relationship with the customer.'
                else:
                    data['guardian_relationship'] = g_rel

                if errors:
                    raise serializers.ValidationError(errors)

        return data

    def create(self, validated_data):
        """
        Creates the customer record in PostgreSQL via UserManager.create_user().
        Logs initial communication consents and creates CustomerGuardian for under-18 customers
        without any OTP verification.
        """
        guardian_data = {
            'guardian_name': validated_data.pop('guardian_name', ''),
            'guardian_email': validated_data.pop('guardian_email', ''),
            'guardian_phone': validated_data.pop('guardian_phone', ''),
            'relationship': validated_data.pop('guardian_relationship', '') or 'LEGAL_GUARDIAN',
            'notify_order_placed': validated_data.pop('guardian_notify_order_placed', True),
            'notify_order_status': validated_data.pop('guardian_notify_order_status', True),
            'notify_payment': validated_data.pop('guardian_notify_payment', True),
        }
        validated_data.pop('same_as_phone', None)
        user = User.objects.create_user(**validated_data)

        # Audit communication consent records
        from .models import CustomerCommunicationConsent
        request = self.context.get('request')
        ip_addr = _get_client_ip_safe(request)
        ua = (request.META.get('HTTP_USER_AGENT', '') if request else '')[:500]

        # If user is under 18, save CustomerGuardian directly (no OTP verification)
        if user.is_under_18 and guardian_data.get('guardian_name'):
            CustomerGuardian.objects.create(
                user=user,
                guardian_name=guardian_data['guardian_name'],
                guardian_email=guardian_data['guardian_email'],
                guardian_phone=guardian_data['guardian_phone'],
                relationship=guardian_data['relationship'],
                consent_version=DPDP_CONSENT_VERSION,
                consent_ip_address=ip_addr,
                consent_user_agent=ua,
                notify_order_placed=bool(guardian_data['notify_order_placed']),
                notify_order_status=bool(guardian_data['notify_order_status']),
                notify_payment=bool(guardian_data['notify_payment']),
            )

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
    communication preferences, and parent/legal guardian details for under-18 customers.
    Allows under-18 customers to update their own guardian details via PATCH /api/auth/me/
    while preserving existing guardian records during unrelated profile edits.
    """
    age = serializers.IntegerField(read_only=True)
    is_under_18 = serializers.BooleanField(read_only=True)
    age_category = serializers.CharField(read_only=True)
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
            'gender',
            'whatsapp_number',
            'whatsapp_country_code',
            'consent_whatsapp_transactional',
            'consent_email_transactional',
            'consent_marketing',
            'guardian',
            'created_at',
        ]
        read_only_fields = ['id', 'email', 'age', 'is_under_18', 'age_category', 'created_at']

    def get_guardian(self, obj):
        guardian = _get_guardian_object(obj)
        if not obj.is_under_18 and not guardian:
            return None
        return _serialize_guardian_public(guardian)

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
        initial = getattr(self, 'initial_data', {}) or {}
        unknown_fields = set(initial.keys()) - set(self.Meta.fields)
        if unknown_fields:
            raise serializers.ValidationError({
                field: 'This field cannot be updated on your customer profile.'
                for field in sorted(unknown_fields)
            })

        # Validate nested guardian updates when provided
        if 'guardian' in initial:
            raw_guardian = initial.get('guardian')
            if raw_guardian is not None:
                if not isinstance(raw_guardian, dict):
                    raise serializers.ValidationError({'guardian': 'Guardian details must be an object.'})
                # Determine resulting DOB/age server-side
                effective_dob = attrs.get('date_of_birth', getattr(self.instance, 'date_of_birth', None))
                is_minor = False
                if effective_dob:
                    today = timezone.now().date()
                    age = today.year - effective_dob.year - ((today.month, today.day) < (effective_dob.month, effective_dob.day))
                    is_minor = age < 18
                existing_guardian = _get_guardian_object(self.instance) if self.instance else None
                if not is_minor and not existing_guardian:
                    raise serializers.ValidationError({
                        'guardian': 'Parent or legal guardian details are only applicable to customers under 18.'
                    })
                g_serializer = CustomerGuardianUpdateSerializer(data=raw_guardian)
                if not g_serializer.is_valid():
                    raise serializers.ValidationError({'guardian': g_serializer.errors})
                attrs['_validated_guardian'] = g_serializer.validated_data

        return super().validate(attrs)

    def update(self, instance, validated_data):
        from .models import CustomerCommunicationConsent
        guardian_payload = validated_data.pop('_validated_guardian', None)
        request = self.context.get('request')
        ip_addr = _get_client_ip_safe(request)
        ua = (request.META.get('HTTP_USER_AGENT', '') if request else '')[:500]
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

        user = super().update(instance, validated_data)

        # Create/update guardian strictly for request.user (One-to-One, never duplicates).
        # Unrelated profile updates leave the existing guardian untouched.
        if guardian_payload is not None:
            existing_guardian = _get_guardian_object(user)
            if existing_guardian:
                existing_guardian.guardian_name = guardian_payload['guardian_name']
                existing_guardian.guardian_email = guardian_payload['guardian_email']
                existing_guardian.guardian_phone = guardian_payload['guardian_phone']
                existing_guardian.relationship = guardian_payload['relationship']
                if 'notify_order_placed' in guardian_payload:
                    existing_guardian.notify_order_placed = guardian_payload['notify_order_placed']
                if 'notify_order_status' in guardian_payload:
                    existing_guardian.notify_order_status = guardian_payload['notify_order_status']
                if 'notify_payment' in guardian_payload:
                    existing_guardian.notify_payment = guardian_payload['notify_payment']
                existing_guardian.save()
            else:
                CustomerGuardian.objects.create(
                    user=user,
                    guardian_name=guardian_payload['guardian_name'],
                    guardian_email=guardian_payload['guardian_email'],
                    guardian_phone=guardian_payload['guardian_phone'],
                    relationship=guardian_payload['relationship'],
                    consent_version=DPDP_CONSENT_VERSION,
                    consent_ip_address=ip_addr,
                    consent_user_agent=ua,
                    notify_order_placed=guardian_payload.get('notify_order_placed', True),
                    notify_order_status=guardian_payload.get('notify_order_status', True),
                    notify_payment=guardian_payload.get('notify_payment', True),
                )

        return user


class AdminCustomerListSerializer(serializers.ModelSerializer):
    """
    Serializes complete customer summary data for the admin management table,
    including address summaries, guardian details (RBAC-checked), and consents.
    Uses prefetched relations to avoid N+1 queries.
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
    guardian = serializers.SerializerMethodField()
    shipping_addresses_count = serializers.SerializerMethodField()
    primary_address = serializers.SerializerMethodField()
    gender_display = serializers.CharField(source='get_gender_display', read_only=True)

    class Meta:
        model = User
        fields = [
            'id',
            'full_name',
            'email',
            'phone',
            'whatsapp_number',
            'whatsapp_country_code',
            'date_of_birth',
            'gender',
            'gender_display',
            'consent_whatsapp_transactional',
            'consent_email_transactional',
            'consent_marketing',
            'is_active',
            'is_deleted',
            'is_banned',
            'account_status',
            'age',
            'age_category',
            'is_under_18',
            'guardian_status',
            'guardian',
            'shipping_addresses_count',
            'primary_address',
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
        guardian = _get_guardian_object(obj)
        if not guardian:
            return 'MISSING' if obj.is_under_18 else 'NOT_APPLICABLE'
        if guardian.withdrawn_at is not None:
            return 'WITHDRAWN'
        return 'PROVIDED'

    def get_guardian(self, obj):
        guardian = _get_guardian_object(obj)
        if not guardian:
            return None
        if not _can_admin_view_guardian(self.context.get('request')):
            return None
        return _serialize_guardian_admin(guardian)

    def _get_cached_addresses(self, obj):
        cache_attr = '_cached_unique_addresses'
        if not hasattr(obj, cache_attr):
            setattr(obj, cache_attr, _extract_unique_shipping_addresses(obj))
        return getattr(obj, cache_attr)

    def get_shipping_addresses_count(self, obj):
        try:
            return len(self._get_cached_addresses(obj))
        except Exception:
            return 0

    def get_primary_address(self, obj):
        try:
            addrs = self._get_cached_addresses(obj)
            return addrs[0] if addrs else None
        except Exception:
            return None

    def get_total_orders(self, obj):
        try:
            return len(obj.orders.all())
        except Exception:
            return obj.orders.count()

    def get_total_spent(self, obj):
        try:
            return float(sum(float(o.total_amount) for o in obj.orders.all() if o.status != 'CANCELLED'))
        except Exception:
            from django.db.models import Sum
            val = obj.orders.exclude(status='CANCELLED').aggregate(sum=Sum('total_amount'))['sum']
            return float(val) if val is not None else 0.0

    def get_last_order_date(self, obj):
        try:
            orders = sorted(obj.orders.all(), key=lambda o: o.created_at, reverse=True)
            return orders[0].created_at if orders else None
        except Exception:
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
    saved_addresses = serializers.SerializerMethodField()
    shipping_addresses = serializers.SerializerMethodField()
    recent_orders = serializers.SerializerMethodField()
    cancelled_orders_count = serializers.SerializerMethodField()
    delivered_orders_count = serializers.SerializerMethodField()
    guardian = serializers.SerializerMethodField()
    communication_consents = serializers.SerializerMethodField()

    class Meta(AdminCustomerListSerializer.Meta):
        fields = [
            *AdminCustomerListSerializer.Meta.fields,
            'admin_notes',
            'deleted_at',
            'cancelled_orders_count',
            'delivered_orders_count',
            'saved_addresses',
            'shipping_addresses',
            'recent_orders',
            'ban_history',
            'guardian',
            'communication_consents',
        ]
        read_only_fields = [f for f in fields if f not in ('full_name', 'email', 'phone', 'is_active', 'admin_notes')]

    def get_communication_consents(self, obj):
        from .models import CustomerCommunicationConsent
        # Return latest audit entry per purpose (never invent consents!)
        latest_by_purpose = {}
        for row in CustomerCommunicationConsent.objects.filter(user=obj).order_by('-granted_at', '-id'):
            if row.purpose not in latest_by_purpose:
                latest_by_purpose[row.purpose] = {
                    'purpose': row.purpose,
                    'purpose_display': row.get_purpose_display(),
                    'status': row.status,
                    'enabled': row.status == 'GRANTED',
                    'source': row.source,
                    'recorded_at': row.granted_at,
                    'withdrawn_at': row.withdrawn_at,
                }
        return [
            {
                'purpose': 'TRANSACTIONAL_EMAIL',
                'label': 'Transactional Email Updates',
                'enabled': bool(obj.consent_email_transactional),
                'recorded_at': latest_by_purpose.get('TRANSACTIONAL_EMAIL', {}).get('recorded_at'),
                'withdrawn_at': latest_by_purpose.get('TRANSACTIONAL_EMAIL', {}).get('withdrawn_at'),
                'source': latest_by_purpose.get('TRANSACTIONAL_EMAIL', {}).get('source'),
            },
            {
                'purpose': 'TRANSACTIONAL_WHATSAPP',
                'label': 'Shopping WhatsApp Updates',
                'enabled': bool(obj.consent_whatsapp_transactional),
                'recorded_at': latest_by_purpose.get('TRANSACTIONAL_WHATSAPP', {}).get('recorded_at'),
                'withdrawn_at': latest_by_purpose.get('TRANSACTIONAL_WHATSAPP', {}).get('withdrawn_at'),
                'source': latest_by_purpose.get('TRANSACTIONAL_WHATSAPP', {}).get('source'),
            },
            {
                'purpose': 'MARKETING_EMAIL',
                'label': 'Marketing Email Consent',
                'enabled': bool(obj.consent_marketing),
                'recorded_at': latest_by_purpose.get('MARKETING_EMAIL', {}).get('recorded_at'),
                'withdrawn_at': latest_by_purpose.get('MARKETING_EMAIL', {}).get('withdrawn_at'),
                'source': latest_by_purpose.get('MARKETING_EMAIL', {}).get('source'),
            },
            {
                'purpose': 'MARKETING_WHATSAPP',
                'label': 'Marketing WhatsApp Consent',
                'enabled': bool(latest_by_purpose.get('MARKETING_WHATSAPP', {}).get('enabled', False)),
                'recorded_at': latest_by_purpose.get('MARKETING_WHATSAPP', {}).get('recorded_at'),
                'withdrawn_at': latest_by_purpose.get('MARKETING_WHATSAPP', {}).get('withdrawn_at'),
                'source': latest_by_purpose.get('MARKETING_WHATSAPP', {}).get('source'),
            },
        ]

    def get_guardian(self, obj):
        guardian = _get_guardian_object(obj)
        if not guardian:
            return None
        if not _can_admin_view_guardian(self.context.get('request')):
            return None
        return _serialize_guardian_admin(guardian)

    def get_ban_history(self, obj):
        bans = obj.ban_history.all().order_by('-banned_at')
        return CustomerBanHistorySerializer(bans, many=True).data

    def get_saved_addresses(self, obj):
        """
        Returns the customer's saved address book (CustomerAddress rows) with
        order-usage eligibility metadata. Orders never cascade-delete with addresses.
        """
        from .models import CustomerAddress

        ongoing_statuses = {
            'PENDING',
            'CONFIRMED',
            'PROCESSING',
            'PACKED',
            'SHIPPED',
            'OUT_FOR_DELIVERY',
            'FAILED_DELIVERY',
        }
        orders = list(obj.orders.all())
        results = []
        for addr in CustomerAddress.objects.filter(user=obj).order_by('-is_default', '-updated_at', '-id'):
            linked = [o for o in orders if o.source_address_id == addr.id]
            ongoing = [o for o in linked if o.status in ongoing_statuses]
            completed = [o for o in linked if o.status not in ongoing_statuses]
            results.append({
                'id': addr.id,
                'full_name': addr.full_name,
                'phone': addr.phone,
                'alternate_phone': addr.alternate_phone,
                'house_flat': addr.house_flat,
                'street_area': addr.street_area,
                'landmark': addr.landmark,
                'city': addr.city,
                'district': addr.district,
                'state': addr.state,
                'pincode': addr.pincode,
                'country': addr.country,
                'address_type': addr.address_type,
                'is_default': addr.is_default,
                'formatted_address': addr.format_full_address(),
                'ongoing_orders_count': len(ongoing),
                'ongoing_order_numbers': [o.order_number or f'#{o.id}' for o in ongoing[:5]],
                'completed_orders_count': len(completed),
                'can_delete': len(ongoing) == 0,
                'created_at': addr.created_at.isoformat() if addr.created_at else None,
                'updated_at': addr.updated_at.isoformat() if addr.updated_at else None,
            })
        return results

    def get_shipping_addresses(self, obj):
        """Extracts all unique delivery addresses used across customer's order history."""
        try:
            return self._get_cached_addresses(obj)
        except Exception:
            return []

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
