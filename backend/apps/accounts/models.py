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
        ]

    def __str__(self):
        return self.email or self.phone or f"Customer #{self.id}"