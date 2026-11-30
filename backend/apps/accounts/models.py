"""
Customer Account Database Models (PostgreSQL)
---------------------------------------------
Defines the custom User model replacing Django's default User.
Allows customers to register and authenticate using either an Email ID,
a Phone Number, or both[cite: 1].
"""

from django.db import models
from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin


class UserManager(BaseUserManager):
    """
    Custom manager for the User model where either email or phone
    can serve as the unique identifier for registration and login[cite: 1].
    """

    def create_user(self, email=None, phone=None, password=None, **extra_fields):
        """
        Creates and saves a Customer User with the given email/phone and password.
        """
        if not email and not phone:
            raise ValueError('Customer must provide either an email address or a phone number.')

        # Normalize email (lowercases the domain part) if provided
        if email:
            email = self.normalize_email(email)

        user = self.model(email=email, phone=phone, **extra_fields)
        # Hashes the raw password using Django's PBKDF2 algorithm
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **extra_fields):
        """
        Creates and saves a Django superuser (used for the /django-admin/ debug interface).
        """
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)
        extra_fields.setdefault('is_active', True)

        if not email:
            raise ValueError('Superuser must have an email address.')

        return self.create_user(email=email, password=password, **extra_fields)


class User(AbstractBaseUser, PermissionsMixin):
    """
    Customer User table stored inside PostgreSQL (`accounts_user`)[cite: 1].
    Triggered when a guest customer clicks "Buy Now" and registers/logs in.
    """
    full_name = models.CharField(
        max_length=150,
        help_text="Customer's full name for shipping and invoicing."
    )
    email = models.EmailField(
        unique=True,
        null=True,
        blank=True,
        help_text="Optional if phone is provided, but must be unique."
    )
    phone = models.CharField(
        max_length=20,
        unique=True,
        null=True,
        blank=True,
        help_text="Optional if email is provided, but must be unique."
    )

    # Personal demographics (Phase 5)
    date_of_birth = models.DateField(
        null=True,
        blank=True,
        help_text="Customer's date of birth (used to calculate age server-side)."
    )
    GENDER_CHOICES = [
        ('MALE', 'Male'),
        ('FEMALE', 'Female'),
        ('NON_BINARY', 'Non-binary'),
        ('PREFER_NOT_TO_SAY', 'Prefer not to say'),
    ]
    gender = models.CharField(
        max_length=20,
        choices=GENDER_CHOICES,
        blank=True,
        default='',
        help_text="Optional customer gender."
    )

    # WhatsApp communication details
    whatsapp_number = models.CharField(
        max_length=20,
        blank=True,
        default='',
        help_text="Customer's WhatsApp contact number."
    )
    whatsapp_country_code = models.CharField(
        max_length=10,
        blank=True,
        default='+91',
        help_text="Country code for WhatsApp number."
    )

    # Direct communication preferences flags
    consent_whatsapp_transactional = models.BooleanField(
        default=True,
        help_text="Consent to receive transactional shopping & order updates via WhatsApp."
    )
    consent_email_transactional = models.BooleanField(
        default=True,
        help_text="Consent to receive transactional shopping & order updates via Email."
    )
    consent_marketing = models.BooleanField(
        default=False,
        help_text="Optional marketing updates and newsletter consent."
    )

    # Account status flags
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)
    is_deleted = models.BooleanField(
        default=False,
        help_text="Soft deletion flag; preserves historical orders and invoices."
    )
    deleted_at = models.DateTimeField(null=True, blank=True)
    admin_notes = models.TextField(
        blank=True,
        default='',
        help_text="Private internal administrator notes regarding this customer."
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    # Link custom manager
    objects = UserManager()

    # Default identifier field for Django internals
    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ['full_name']

    class Meta:
        db_table = 'accounts_user'
        verbose_name = 'Customer'
        verbose_name_plural = 'Customers'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['created_at'], name='customer_created_idx'),
            models.Index(fields=['is_deleted', 'is_active']),
        ]

    def __str__(self):
        return self.email or self.phone or f"Customer #{self.id}"

    @property
    def age(self):
        """
        Calculates age in years dynamically from date_of_birth.
        Returns None if date_of_birth is not set.
        """
        if not self.date_of_birth:
            return None
        from django.utils import timezone
        today = timezone.now().date()
        return today.year - self.date_of_birth.year - (
            (today.month, today.day) < (self.date_of_birth.month, self.date_of_birth.day)
        )

    @property
    def is_under_18(self):
        """
        Under Section 2(f) and Section 9 of India's Digital Personal Data
        Protection Act, 2023 (DPDP Act), a child is defined as an individual
        who has not completed eighteen years of age.
        """
        calculated_age = self.age
        return calculated_age is not None and calculated_age < 18

    @property
    def age_category(self):
        """
        Returns 'UNDER_18' if age < 18, else 'ADULT'.
        """
        return 'UNDER_18' if self.is_under_18 else 'ADULT'

    def is_guardian_verified(self):
        """
        Returns True if customer is an adult, or if under-18 customer's lawful
        guardian has completed verifiable parental consent under DPDP Act 2023.
        """
        if not self.is_under_18:
            return True
        try:
            return self.guardian.verification_status == 'VERIFIED'
        except Exception:
            return False

    def get_active_ban(self):
        """
        Returns the currently active CustomerBanHistory record if banned, or None.
        Automatically considers temporary bans past expires_at as expired.
        """
        from django.utils import timezone
        now = timezone.now()
        return self.ban_history.filter(
            unbanned_at__isnull=True
        ).filter(
            models.Q(ban_type='PERMANENT') | models.Q(ban_type='TEMPORARY', expires_at__gt=now)
        ).order_by('-banned_at').first()

    @property
    def is_banned(self):
        return self.get_active_ban() is not None

    @property
    def account_status(self):
        if self.is_deleted:
            return 'DELETED'
        ban = self.get_active_ban()
        if ban:
            return f"BANNED_{ban.ban_type}"
        if not self.is_active:
            return 'INACTIVE'
        return 'ACTIVE'


class CustomerBanHistory(models.Model):
    """
    Records temporary and permanent bans on customer accounts.
    """
    BAN_TYPES = [
        ('TEMPORARY', 'Temporary Ban'),
        ('PERMANENT', 'Permanent Ban'),
    ]

    user = models.ForeignKey(
        'accounts.User',
        on_delete=models.CASCADE,
        related_name='ban_history'
    )
    ban_type = models.CharField(max_length=10, choices=BAN_TYPES)
    reason = models.TextField()
    banned_by = models.CharField(max_length=255, help_text="Admin username who issued the ban")
    banned_at = models.DateTimeField()
    expires_at = models.DateTimeField(null=True, blank=True, help_text="For temporary bans")
    unbanned_at = models.DateTimeField(null=True, blank=True)
    unbanned_by = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'accounts_customerbanhistory'
        ordering = ['-banned_at']
        indexes = [
            models.Index(fields=['user', 'banned_at']),
            models.Index(fields=['ban_type', 'expires_at']),
        ]

    def __str__(self):
        return f"{self.get_ban_type_display()} - {self.user} by {self.banned_by}"


class CustomerSecurityEvent(models.Model):
    """
    Audit log of customer security and authentication events.
    Records failed logins, lockouts, password resets, and suspicious activity.
    NEVER logs sensitive data (passwords, OTPs, auth tokens).
    """
    EVENT_TYPES = [
        ('LOGIN_SUCCESS', 'Login Success'),
        ('LOGIN_FAILED', 'Login Failed'),
        ('LOCKOUT_TRIGGERED', 'Lockout Triggered'),
        ('LOCKOUT_EXPIRED', 'Lockout Expired'),
        ('LOCKOUT_RESET', 'Lockout Reset'),
        ('PASSWORD_RESET_REQUEST', 'Password Reset Request'),
        ('PASSWORD_RESET_SUCCESS', 'Password Reset Success'),
        ('SUSPICIOUS_ACTIVITY', 'Suspicious Activity'),
    ]

    event_type = models.CharField(max_length=32, choices=EVENT_TYPES)
    identifier = models.CharField(max_length=255, db_index=True, help_text="Normalized email or phone")
    user = models.ForeignKey(
        'accounts.User',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='security_events'
    )
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=500, blank=True)
    details = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        db_table = 'accounts_customersecurityevent'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['identifier', 'created_at']),
            models.Index(fields=['event_type', 'created_at']),
            models.Index(fields=['ip_address', 'created_at']),
        ]

    def __str__(self):
        return f"{self.event_type} - {self.identifier} ({self.created_at})"


class CustomerCommunicationConsent(models.Model):
    """
    Detailed audit log of customer communication and marketing consents.
    Records consent grants, purposes, channels, source, and withdrawals.
    """
    PURPOSE_CHOICES = [
        ('TRANSACTIONAL_WHATSAPP', 'Transactional WhatsApp updates'),
        ('TRANSACTIONAL_EMAIL', 'Transactional Email updates'),
        ('MARKETING_EMAIL', 'Marketing newsletters & promotions'),
        ('MARKETING_WHATSAPP', 'Marketing WhatsApp offers'),
    ]
    STATUS_CHOICES = [
        ('GRANTED', 'Consent Granted'),
        ('WITHDRAWN', 'Consent Withdrawn'),
    ]

    user = models.ForeignKey(
        'accounts.User',
        on_delete=models.CASCADE,
        related_name='consents'
    )
    purpose = models.CharField(max_length=50, choices=PURPOSE_CHOICES)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='GRANTED')
    source = models.CharField(
        max_length=100,
        default='REGISTRATION_FORM',
        help_text="Registration form, profile settings, checkout, etc."
    )
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=500, blank=True, default='')
    granted_at = models.DateTimeField(auto_now_add=True)
    withdrawn_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'accounts_customercommunicationconsent'
        ordering = ['-granted_at']
        indexes = [
            models.Index(fields=['user', 'purpose', 'status']),
            models.Index(fields=['granted_at']),
        ]

    def __str__(self):
        return f"{self.user} - {self.purpose}: {self.status}"


class CustomerGuardian(models.Model):
    """
    Lawful parent/guardian record for under-18 customers.
    Enforces compliance with Section 9 of the Digital Personal Data
    Protection Act, 2023 (DPDP Act) of India: processing personal data
    of children requires verifiable parental consent.
    """
    RELATIONSHIP_CHOICES = [
        ('FATHER', 'Father'),
        ('MOTHER', 'Mother'),
        ('LEGAL_GUARDIAN', 'Legal Guardian'),
    ]

    STATUS_CHOICES = [
        ('PENDING', 'Pending Verification'),
        ('VERIFIED', 'Verified'),
        ('WITHDRAWN', 'Consent Withdrawn'),
        ('REJECTED', 'Rejected'),
    ]

    user = models.OneToOneField(
        'accounts.User',
        on_delete=models.CASCADE,
        related_name='guardian',
        help_text="Customer under 18 associated with this lawful guardian."
    )
    guardian_name = models.CharField(
        max_length=150,
        help_text="Full legal name of parent or lawful guardian."
    )
    guardian_email = models.EmailField(
        help_text="Email address of parent or lawful guardian."
    )
    guardian_phone = models.CharField(
        max_length=20,
        help_text="Direct mobile / WhatsApp contact of parent or lawful guardian."
    )
    relationship = models.CharField(
        max_length=30,
        choices=RELATIONSHIP_CHOICES,
        default='LEGAL_GUARDIAN',
        help_text="Lawful relationship of the guardian to the minor."
    )
    verification_status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default='PENDING',
        db_index=True,
        help_text="Parental consent verification status under DPDP Act 2023."
    )
    verification_method = models.CharField(
        max_length=50,
        default='VERIFIABLE_PARENTAL_CONSENT',
        help_text="Statutory method used (e.g. SECURE_LINK_OTP_DECLARATION)."
    )
    verified_at = models.DateTimeField(
        null=True,
        blank=True,
        help_text="Timestamp when guardian verification was formally completed."
    )
    consent_version = models.CharField(
        max_length=30,
        default='DPDP-2023-V1',
        help_text="Version identifier of statutory consent notice accepted."
    )
    consent_ip_address = models.GenericIPAddressField(
        null=True,
        blank=True,
        help_text="IP address from which guardian verification was submitted."
    )
    consent_user_agent = models.CharField(
        max_length=500,
        blank=True,
        default='',
        help_text="Browser user-agent string during consent submission."
    )
    withdrawn_at = models.DateTimeField(
        null=True,
        blank=True,
        help_text="Timestamp when consent was revoked/withdrawn by guardian."
    )
    withdrawal_reason = models.TextField(
        blank=True,
        default='',
        help_text="Reason for consent withdrawal if stated."
    )

    # Statutory safety & transactional notification preferences for minor's transactions
    notify_order_placed = models.BooleanField(
        default=True,
        help_text="Send immediate order confirmation notification to guardian."
    )
    notify_order_status = models.BooleanField(
        default=True,
        help_text="Send shipping, dispatch, and delivery notifications to guardian."
    )
    notify_payment = models.BooleanField(
        default=True,
        help_text="Send payment receipt and invoice alerts to guardian."
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'accounts_customerguardian'
        verbose_name = 'Customer Guardian'
        verbose_name_plural = 'Customer Guardians'
        indexes = [
            models.Index(fields=['verification_status']),
            models.Index(fields=['guardian_email']),
            models.Index(fields=['guardian_phone']),
        ]

    def __str__(self):
        return f"{self.guardian_name} ({self.relationship}) -> User #{self.user_id}"


class GuardianVerificationToken(models.Model):
    """
    Cryptographically secure, single-use token and time-limited OTP
    for verifiable parental consent workflows.
    """
    guardian = models.ForeignKey(
        CustomerGuardian,
        on_delete=models.CASCADE,
        related_name='verification_tokens'
    )
    token = models.CharField(max_length=64, unique=True, db_index=True)
    otp_code = models.CharField(max_length=6)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField(
        help_text="Verification link expiration (default: 24 hours)."
    )
    otp_expires_at = models.DateTimeField(
        help_text="OTP code expiration (default: 15 minutes)."
    )
    attempt_count = models.PositiveIntegerField(
        default=0,
        help_text="Failed verification/OTP attempts (locks after 5)."
    )
    is_used = models.BooleanField(default=False)
    used_at = models.DateTimeField(null=True, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)

    class Meta:
        db_table = 'accounts_guardianverificationtoken'
        indexes = [
            models.Index(fields=['token']),
            models.Index(fields=['expires_at']),
        ]

    def is_valid(self):
        from django.utils import timezone
        now = timezone.now()
        return not self.is_used and self.expires_at > now and self.attempt_count < 5

    def is_otp_valid(self):
        from django.utils import timezone
        now = timezone.now()
        return self.is_valid() and self.otp_expires_at > now


