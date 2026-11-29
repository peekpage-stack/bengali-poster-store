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